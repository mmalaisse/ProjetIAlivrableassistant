"""AI Quality Assistant — Streamlit web app.

Run locally:  streamlit run app.py
"""

from __future__ import annotations

import hmac
import logging
from pathlib import Path

import pandas as pd
import streamlit as st

from ijc_quality.annotate import annotate
from ijc_quality.models import CATEGORY_LABELS, Category, ReviewReport, Severity
from ijc_quality.parsers import parse_document
from ijc_quality.pipeline import run_review
from ijc_quality.report_export import SEVERITY_ICON, to_markdown
from ijc_quality.settings import Settings, quality_grid

logging.basicConfig(level=logging.INFO)

st.set_page_config(page_title="AI Quality Assistant · IJC", page_icon="🔎", layout="wide")

SETTINGS = Settings.load(st.secrets)  # falls back to environment variables

MIME = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "pdf": "application/pdf",
}


# --------------------------------------------------------------------------- #
# Cached resources
# --------------------------------------------------------------------------- #

@st.cache_resource(show_spinner="Chargement de la base de livrables IJC…")
def get_knowledge_base():
    from ijc_quality.rag import KnowledgeBase

    return KnowledgeBase(SETTINGS)


@st.cache_resource
def get_reviewer():
    from ijc_quality.llm_review import ClaudeReviewer

    return ClaudeReviewer(SETTINGS) if SETTINGS.claude_enabled else None


@st.cache_resource
def get_spell_checker():
    from ijc_quality.spelling import LanguageToolChecker

    return LanguageToolChecker(SETTINGS)


def try_knowledge_base():
    try:
        return get_knowledge_base(), None
    except Exception as exc:  # Qdrant unreachable, model download failed...
        logging.exception("Knowledge base unavailable")
        return None, str(exc)


# --------------------------------------------------------------------------- #
# Authentication (shared passwords)
# --------------------------------------------------------------------------- #

def _check(password: str, expected: str) -> bool:
    return bool(expected) and hmac.compare_digest(password.encode(), expected.encode())


def require_login() -> bool:
    if not SETTINGS.app_password:
        st.sidebar.warning("Aucun mot de passe configuré (APP_PASSWORD) : accès libre. "
                           "À configurer avant toute mise en ligne.")
        return True
    if st.session_state.get("auth_ok"):
        return True
    st.title("🔎 AI Quality Assistant")
    st.caption("Outil interne IJC — accès réservé aux membres.")
    with st.form("login"):
        pwd = st.text_input("Mot de passe IJC", type="password")
        if st.form_submit_button("Se connecter"):
            if _check(pwd, SETTINGS.app_password) or _check(pwd, SETTINGS.admin_password):
                st.session_state.auth_ok = True
                st.rerun()
            st.error("Mot de passe incorrect.")
    return False


def require_admin() -> bool:
    if st.session_state.get("admin_ok"):
        return True
    if not SETTINGS.admin_password:
        st.info("Définissez ADMIN_PASSWORD dans les secrets pour activer cette page.")
        return False
    with st.form("admin_login"):
        pwd = st.text_input("Mot de passe administrateur (PM / Qualité)", type="password")
        if st.form_submit_button("Accéder"):
            if _check(pwd, SETTINGS.admin_password):
                st.session_state.admin_ok = True
                st.rerun()
            st.error("Mot de passe incorrect.")
    return False


# --------------------------------------------------------------------------- #
# Page: analyse
# --------------------------------------------------------------------------- #

def page_analyse():
    st.title("🔎 Pré-relecture d'un livrable")
    st.markdown(
        "Déposez votre livrable pour obtenir une **première relecture** avant validation : "
        "orthographe, structure, contradictions, raisonnements fragiles, chiffres à vérifier "
        "et respect de la charte IJC.  \n"
        "_Cet outil ne remplace ni le PM, ni le département Qualité, ni les alumni._")

    col1, col2 = st.columns([2, 1])
    with col1:
        upload = st.file_uploader("Livrable (.pptx, .docx ou .pdf)",
                                  type=["pptx", "docx", "pdf"])
    with col2:
        st.markdown("**Analyses**")
        use_spell = st.checkbox("Orthographe & grammaire", value=True)
        use_claude = st.checkbox("Analyse de fond (Claude)", value=SETTINGS.claude_enabled,
                                 disabled=not SETTINGS.claude_enabled,
                                 help=None if SETTINGS.claude_enabled
                                 else "ANTHROPIC_API_KEY non configurée.")
        use_rag = st.checkbox("Comparer aux anciens livrables IJC", value=True,
                              disabled=not use_claude)
    st.caption("🔒 Le fichier est analysé en mémoire puis oublié : il n'est ni stocké, "
               "ni ajouté à la base. Le texte est envoyé à l'API Anthropic (qui ne "
               "l'utilise pas pour entraîner ses modèles) et à LanguageTool.")

    if upload and st.button("Lancer la relecture", type="primary", use_container_width=True):
        data = upload.getvalue()
        try:
            doc = parse_document(upload.name, data)
        except Exception as exc:
            st.error(f"Impossible de lire le fichier : {exc}")
            return
        kb = None
        if use_claude and use_rag:
            kb, err = try_knowledge_base()
            if err:
                st.warning(f"Base de livrables indisponible, analyse sans références : {err}")
        bar = st.progress(0.0, text="Démarrage…")
        report = run_review(
            doc, SETTINGS,
            spell_checker=get_spell_checker() if use_spell else None,
            knowledge_base=kb,
            reviewer=get_reviewer() if use_claude else None,
            progress=lambda p, msg: bar.progress(min(p, 1.0), text=msg),
        )
        if not use_spell:
            report.warnings = [w for w in report.warnings if "désactivé" not in w]
        try:
            annotated = annotate(doc.file_type, data, report)
        except Exception as exc:
            logging.exception("Annotation failed")
            annotated = None
            report.warnings.append(f"Fichier annoté non généré : {exc}")
        st.session_state.result = {"report": report, "annotated": annotated,
                                   "file_type": doc.file_type, "name": upload.name}
        bar.empty()

    result = st.session_state.get("result")
    # Only show the report of the file currently uploaded (never a previous one)
    if result and upload is not None and result["name"] == upload.name:
        show_report(result["report"], result["annotated"], result["file_type"], result["name"])


def show_report(report: ReviewReport, annotated: bytes | None, file_type: str, name: str):
    st.divider()
    for w in report.warnings:
        st.warning(w)

    c1, c2, c3 = st.columns([1, 1, 2])
    c1.metric("Score qualité", f"{report.global_score:.0f}/100")
    n_crit = sum(1 for i in report.issues if i.severity == Severity.CRITIQUE)
    c2.metric("Points critiques", n_crit)
    with c3:
        if report.ready_for_review:
            st.success(f"✅ **Prêt pour la relecture alumni** — {report.readiness_reason}")
        else:
            st.error(f"⚠️ **À retravailler** — {report.readiness_reason}")

    # Downloads
    d1, d2, d3 = st.columns(3)
    stem = Path(name).stem
    if annotated:
        d1.download_button(f"⬇️ Livrable annoté (.{file_type})", annotated,
                           file_name=f"{stem}_relu_IA.{file_type}", mime=MIME[file_type],
                           use_container_width=True)
    d2.download_button("⬇️ Rapport (Markdown)", to_markdown(report),
                       file_name=f"{stem}_rapport_IA.md", mime="text/markdown",
                       use_container_width=True)
    d3.download_button("⬇️ Rapport (JSON)", report.model_dump_json(indent=2),
                       file_name=f"{stem}_rapport_IA.json", mime="application/json",
                       use_container_width=True)

    st.subheader("Synthèse")
    if report.document_type:
        st.caption(f"Type de livrable détecté : {report.document_type} · "
                   f"langue : {report.language.upper()}")
    st.write(report.summary)
    if report.strengths:
        with st.expander("👍 Points forts", expanded=False):
            for s in report.strengths:
                st.markdown(f"- {s}")
    if report.reference_comparison:
        with st.expander("📚 Comparaison avec les livrables de référence IJC"):
            st.write(report.reference_comparison)
            if report.references_used:
                st.caption("Références consultées : " + ", ".join(report.references_used))

    st.subheader("Grille Qualité")
    for c in report.criteria:
        a, b = st.columns([3, 1])
        a.markdown(f"**{c.label}**{' · _auto_' if c.automatic else ''}  \n"
                   f"<span style='color:grey'>{c.justification}</span>",
                   unsafe_allow_html=True)
        b.progress(c.score / 5, text=f"{c.score:.1f} / 5")

    st.subheader("Remarques détaillées")
    sev_filter = st.multiselect(
        "Sévérité", [s.value for s in Severity], default=[s.value for s in Severity],
        format_func=lambda v: f"{SEVERITY_ICON[v]} {v}")
    by_cat = report.issues_by_category()
    cats = [c for c in Category if by_cat[c]]
    if not cats:
        st.info("Aucune remarque. 🎉")
        return
    tabs = st.tabs([f"{CATEGORY_LABELS[c]} ({len(by_cat[c])})" for c in cats])
    for tab, cat in zip(tabs, cats):
        with tab:
            issues = [i for i in by_cat[cat] if i.severity.value in sev_filter]
            if cat == Category.ORTHOGRAPHE and issues:
                st.dataframe(pd.DataFrame([{
                    "Emplacement": i.location, "Mot / passage": i.quote,
                    "Problème": i.problem, "Correction": i.suggestion} for i in issues]),
                    use_container_width=True, hide_index=True)
                continue
            for i in issues:
                with st.container(border=True):
                    st.markdown(f"{SEVERITY_ICON[i.severity.value]} **{i.location or 'Document'}**"
                                f" · _{i.severity.value}_")
                    if i.quote:
                        st.markdown(f"> {i.quote}")
                    st.markdown(i.problem)
                    if i.suggestion:
                        st.markdown(f"💡 {i.suggestion}")


# --------------------------------------------------------------------------- #
# Page: knowledge base admin
# --------------------------------------------------------------------------- #

def page_admin():
    st.title("📚 Base des anciens livrables IJC")
    st.markdown(
        "Les livrables **validés** ajoutés ici servent de références à l'IA : elle les "
        "consulte pour juger la structure, la profondeur et le sourcing attendus chez IJC "
        "(RAG). Réservé aux PM et au département Qualité.")
    if not require_admin():
        return
    kb, err = try_knowledge_base()
    if err:
        st.error(f"Base indisponible : {err}")
        return
    st.caption("Stockage : " + ("Qdrant Cloud (persistant)" if kb.is_remote else
                               "base locale data/qdrant (⚠️ effacée à chaque redémarrage "
                               "sur Streamlit Cloud : configurez QDRANT_URL)"))

    with st.form("ingest", clear_on_submit=True):
        files = st.file_uploader("Livrables validés", type=["pptx", "docx", "pdf"],
                                 accept_multiple_files=True)
        c1, c2, c3 = st.columns(3)
        doc_type = c1.text_input("Type de livrable", placeholder="Étude de marché")
        mission = c2.text_input("Mission / secteur", placeholder="Retail, association…")
        year = c3.text_input("Année", placeholder="2025")
        notes = st.text_input("Remarques (facultatif)",
                              placeholder="Ex. : livrable jugé exemplaire par la Qualité")
        if st.form_submit_button("Ajouter à la base", type="primary") and files:
            for f in files:
                try:
                    data = f.getvalue()
                    doc = parse_document(f.name, data)
                    n = kb.add_document(doc, data, doc_type=doc_type, mission=mission,
                                        year=year, notes=notes)
                    st.success(f"{f.name} : {n} passages indexés.")
                except Exception as exc:
                    st.error(f"{f.name} : {exc}")

    docs = kb.list_documents()
    st.subheader(f"{len(docs)} livrable(s) dans la base")
    for d in docs:
        c1, c2 = st.columns([5, 1])
        c1.markdown(f"**{d.get('filename')}** · {d.get('doc_type') or '—'} · "
                    f"{d.get('mission') or '—'} · {d.get('year') or '—'}  \n"
                    f"<span style='color:grey'>ajouté le {d.get('added_at', '')[:10]} · "
                    f"{d.get('section_count', '?')} sections</span>", unsafe_allow_html=True)
        if c2.button("Supprimer", key=f"del_{d['doc_id']}"):
            kb.delete_document(d["doc_id"])
            st.rerun()


# --------------------------------------------------------------------------- #
# Page: about
# --------------------------------------------------------------------------- #

def page_about():
    st.title("ℹ️ Comment ça marche ?")
    st.markdown("""
**Pourquoi ?** Les PM essaient de finir les livrables une semaine à l'avance pour les faire
relire par les alumni, qui ne sont pas toujours disponibles. Les erreurs de forme et les
incohérences repérées tard font perdre du temps. L'assistant apporte une **première couche
de contrôle**, pour que la relecture humaine se concentre sur le fond.

**Ce que fait l'outil**

| Contrôle | Outil | Détail |
|---|---|---|
| Orthographe, grammaire | LanguageTool | Correcteur open source, FR et EN, dictionnaire IJC personnalisable |
| Charte visuelle IJC | Règles | Polices, couleurs, tailles, logo, numéros de page, sources sous les graphiques, densité des slides |
| Structure, cohérence, raisonnement, chiffres, suggestions | Claude (Anthropic) | Analyse guidée par la grille Qualité et comparée aux anciens livrables validés (RAG) |
| Score & statut | Grille Qualité | Note /100 et statut « prêt pour relecture alumni » |

**RAG, c'est quoi ?** L'IA n'est pas « entraînée » sur les livrables : au moment de la
relecture, l'outil **retrouve** dans la base les anciens livrables IJC les plus proches
(plan et passages) et les **donne à lire** à Claude comme exemples de ce qui est attendu.
Ajouter un livrable à la base l'utilise immédiatement, sans réentraînement.

**Confidentialité.** Le livrable soumis n'est pas stocké. Seuls les livrables ajoutés
volontairement par un administrateur sont conservés dans la base de références.

**Limites.** L'IA peut se tromper ou passer à côté d'un problème, et ne peut pas vérifier
les faits externes : les « chiffres à vérifier » doivent être contrôlés par un humain.
**L'outil ne remplace ni le PM, ni la Qualité, ni les alumni.**
""")
    grid = quality_grid()
    st.subheader("Grille Qualité actuelle")
    st.dataframe(pd.DataFrame([{"Critère": c["label"], "Poids": c.get("weight", 1),
                                "Mode": "automatique" if c.get("automatic") else "IA"}
                               for c in grid.get("criteria", [])]),
                 hide_index=True, use_container_width=True)
    r = grid.get("readiness", {})
    st.caption(f"Prêt pour relecture : score ≥ {r.get('min_global_score', 70)}/100 et au plus "
               f"{r.get('max_critical_issues', 0)} point critique. Grille modifiable dans "
               "config/quality_grid.yaml.")


# --------------------------------------------------------------------------- #

if require_login():
    st.sidebar.title("AI Quality Assistant")
    st.sidebar.caption("Pré-relecture des livrables IJC")
    page = st.sidebar.radio("Navigation", ["📄 Relire un livrable", "📚 Base de livrables",
                                           "ℹ️ Méthode & limites"], label_visibility="collapsed")
    st.sidebar.divider()
    st.sidebar.caption(f"Modèle : {SETTINGS.claude_model if SETTINGS.claude_enabled else '— (clé API absente)'}")
    if page.startswith("📄"):
        page_analyse()
    elif page.startswith("📚"):
        page_admin()
    else:
        page_about()
