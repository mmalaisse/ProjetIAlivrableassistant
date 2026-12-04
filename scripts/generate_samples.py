"""Generate FICTIONAL sample deliverables for the demo and the tests.

samples/references/ : two "validated" deliverables used to seed the knowledge base.
samples/a_relire/   : three deliverables with deliberate mistakes (spelling,
                      contradictions, unsourced figures, off-charter fonts...).

All companies, figures and people are invented.

Usage: python -m scripts.generate_samples
"""

from __future__ import annotations

from pathlib import Path

import docx
import pymupdf as fitz
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor as PRGB
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches
from pptx.util import Pt as PPt

ROOT = Path(__file__).resolve().parent.parent
REF = ROOT / "samples" / "references"
TODO = ROOT / "samples" / "a_relire"
NAVY = PRGB(0x08, 0x00, 0xA9)  # bleu IJC


def _logo_png() -> bytes:
    """A tiny placeholder 'logo' (navy square) generated without extra dependencies."""
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 120, 60), False)
    pix.set_rect(pix.irect, (31, 56, 100))
    return pix.tobytes("png")


def _logo_file() -> Path:
    path = ROOT / "samples" / "_logo_placeholder.png"
    path.write_bytes(_logo_png())
    return path


# --------------------------------------------------------------------------- #
# PowerPoint helpers
# --------------------------------------------------------------------------- #

LOGO: Path | None = None  # small logo added top-right on content slides


def _small_logo(slide, prs):
    if LOGO:
        slide.shapes.add_picture(str(LOGO), prs.slide_width - Inches(0.9), Inches(0.2),
                                 height=Inches(0.4))


def _slide(prs, title, bullets, font="Raleway", size=16, color=None, source=None,
           logo=True):
    s = prs.slides.add_slide(prs.slide_layouts[1])
    if logo:
        _small_logo(s, prs)
    s.shapes.title.text = title
    for r in s.shapes.title.text_frame.paragraphs[0].runs:
        r.font.name = "Raleway"
        r.font.color.rgb = NAVY
    body = s.placeholders[1].text_frame
    body.clear()
    for i, b in enumerate(bullets):
        p = body.paragraphs[0] if i == 0 else body.add_paragraph()
        run = p.add_run()
        run.text = b
        run.font.name = font
        run.font.size = PPt(size)
        if color:
            run.font.color.rgb = color
    if source:
        tb = s.shapes.add_textbox(Inches(0.5), Inches(6.9), Inches(9), Inches(0.4))
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = source
        r.font.name = "Raleway"
        r.font.size = PPt(12)
    return s


def _cover(prs, title, subtitle, logo: Path | None):
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = title
    s.placeholders[1].text = subtitle
    for shape in (s.shapes.title, s.placeholders[1]):
        for p in shape.text_frame.paragraphs:
            for r in p.runs:
                r.font.name = "Raleway"
    if logo:
        s.shapes.add_picture(str(logo), Inches(0.4), Inches(0.3), height=Inches(0.8))


def _chart_slide(prs, title, cats, values, source=None, logo=True):
    s = prs.slides.add_slide(prs.slide_layouts[5])
    if logo:
        _small_logo(s, prs)
    s.shapes.title.text = title
    for r in s.shapes.title.text_frame.paragraphs[0].runs:
        r.font.name = "Raleway"
    data = CategoryChartData()
    data.categories = cats
    data.add_series("Valeur", values)
    s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1.6), Inches(8),
                       Inches(4.8), data)
    if source:
        tb = s.shapes.add_textbox(Inches(0.5), Inches(6.6), Inches(9), Inches(0.4))
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = source
        r.font.name = "Raleway"
        r.font.size = PPt(12)


def _add_slide_numbers(prs):
    """Simple text slide numbers (python-pptx can't toggle the footer placeholder)."""
    for i, s in enumerate(prs.slides):
        if i == 0:
            continue
        tb = s.shapes.add_textbox(Inches(9.2), Inches(7.0), Inches(0.6), Inches(0.4))
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = str(i + 1)
        r.font.name = "Raleway"
        r.font.size = PPt(12)


# --------------------------------------------------------------------------- #
# Reference deliverables (good examples)
# --------------------------------------------------------------------------- #

def _widescreen(prs):
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    return prs


def reference_pptx(logo: Path):
    prs = _widescreen(Presentation())
    _cover(prs, "Étude de marché — Cosmétiques solides en France",
           "Client fictif : Savonnerie Lumen · Mission 2025 · Livrable final", logo)
    _slide(prs, "Synthèse : un marché de niche en croissance de 12 % par an, porté par les "
                "18-35 ans",
           ["Marché estimé à 85 M€ en 2024 (Source : panel distributeurs, 2024)",
            "Croissance annuelle moyenne de 12 % sur 2021-2024",
            "Trois leviers prioritaires pour Lumen : e-commerce, réseau bio, offre coffrets",
            "Objectif recommandé : 2 % de part de marché d'ici 2027"],
           source="Source : analyse IJC d'après panel distributeurs (2024) et 15 entretiens")
    _slide(prs, "Contexte et objectifs de la mission",
           ["Lumen souhaite doubler son chiffre d'affaires d'ici 2027",
            "Questions clés : taille du marché, segments porteurs, canaux à privilégier",
            "Méthodologie : 15 entretiens, questionnaire (n = 412), benchmark de 8 acteurs"])
    _chart_slide(prs, "Le marché a progressé de 60 à 85 M€ entre 2021 et 2024",
                 ["2021", "2022", "2023", "2024"], (60, 67, 76, 85),
                 source="Source : panel distributeurs (2024), retraitement IJC")
    _slide(prs, "Les 18-35 ans représentent 54 % des acheteurs, motivés par le zéro déchet",
           ["54 % des acheteurs ont entre 18 et 35 ans (questionnaire IJC, n = 412)",
            "Premier critère d'achat : la réduction des emballages (61 % des répondants)",
            "Limite : échantillon recruté en ligne, surreprésentation urbaine"],
           source="Source : questionnaire IJC, mars 2025, n = 412")
    _slide(prs, "Recommandations : trois chantiers priorisés sur 18 mois",
           ["1. Refondre le site e-commerce (T3 2025) — responsable : équipe marketing",
            "2. Référencer la gamme dans 40 magasins bio (T4 2025) — responsable : commercial",
            "3. Lancer deux coffrets saisonniers (T1 2026) — budget estimé : 25 k€",
            "KPI de suivi : CA mensuel en ligne, nombre de points de vente, panier moyen"])
    _slide(prs, "Prochaines étapes",
           ["Valider la feuille de route avec la direction de Lumen (comité du 15/06)",
            "Lancer l'appel d'offres pour le site e-commerce",
            "Point d'étape IJC à 3 mois"])
    _add_slide_numbers(prs)
    prs.save(REF / "reference_etude_marche_cosmetiques.pptx")


def _docx_page_numbers(document):
    footer = document.sections[0].footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "1"
    r.append(t)
    fld.append(r)
    footer._p.append(fld)


def _docx_style(document, font="Calibri"):
    style = document.styles["Normal"]
    style.font.name = font
    style.font.size = Pt(11)
    for name in ("Heading 1", "Heading 2", "Title"):
        st = document.styles[name]
        st.font.name = "Raleway"
        st.font.color.rgb = RGBColor(0x08, 0x00, 0xA9)


def reference_docx(logo: Path):
    d = docx.Document()
    _docx_style(d)
    d.add_picture(str(logo))
    d.add_heading("Stratégie digitale — Association Les Jardins Partagés", 0)
    d.add_paragraph("Client fictif · Mission 2024 · Rapport final validé par la Qualité")
    d.add_heading("Résumé exécutif", 1)
    d.add_paragraph(
        "L'association touche aujourd'hui 1 200 adhérents, dont 70 % ont plus de 50 ans. "
        "Pour rajeunir sa base, nous recommandons de concentrer les efforts sur Instagram et "
        "sur des partenariats avec trois universités, pour un budget annuel de 8 k€. "
        "Objectif : 300 adhérents de moins de 30 ans d'ici fin 2025.")
    d.add_heading("1. Contexte et objectifs", 1)
    d.add_paragraph(
        "L'association souhaite rajeunir sa base d'adhérents et accroître sa visibilité "
        "locale. La mission visait à (1) diagnostiquer la présence en ligne actuelle, "
        "(2) identifier les canaux adaptés aux 18-30 ans et (3) proposer un plan d'action "
        "chiffré.")
    d.add_heading("2. Diagnostic", 1)
    d.add_paragraph(
        "Le site web reçoit environ 900 visites par mois (Source : Google Analytics de "
        "l'association, moyenne janv.-juin 2024). La page Facebook compte 2 100 abonnés, "
        "mais seulement 4 % ont moins de 30 ans (Source : statistiques Meta, juin 2024).")
    t = d.add_table(rows=3, cols=3)
    for i, row in enumerate([("Canal", "Audience", "Part des < 30 ans"),
                             ("Facebook", "2 100", "4 %"), ("Site web", "900 / mois", "n.d.")]):
        for j, v in enumerate(row):
            t.cell(i, j).text = v
    d.add_paragraph("Source : statistiques Meta et Google Analytics, juin 2024.")
    d.add_heading("3. Recommandations", 1)
    d.add_paragraph(
        "Recommandation 1 — Ouvrir un compte Instagram animé par deux bénévoles (2 posts par "
        "semaine). Justification : 71 % des 18-29 ans utilisent Instagram (Source : "
        "baromètre du numérique, 2023). Coût : 0 €, 4 h de bénévolat par semaine.")
    d.add_paragraph(
        "Recommandation 2 — Nouer des partenariats avec trois universités (journées "
        "découverte). Budget : 8 k€ par an. Responsable : bureau de l'association. "
        "Échéance : rentrée 2024.")
    d.add_heading("4. Prochaines étapes", 1)
    d.add_paragraph("Valider le plan en assemblée générale, recruter les bénévoles "
                    "community managers, faire un bilan à 6 mois.")
    _docx_page_numbers(d)
    d.save(REF / "reference_strategie_digitale.docx")


# --------------------------------------------------------------------------- #
# Deliverables to review (with deliberate mistakes)
# --------------------------------------------------------------------------- #

def todo_pptx():
    prs = _widescreen(Presentation())
    _cover(prs, "Étude de marché — Vélos cargo à Lyon",
           "Client fictif : CargoLyon · Livrable intermédiaire", logo=None)  # no logo
    _slide(prs, "Synthèse",
           ["Le marché des vélos cargo à Lyon représente 120 M€ en 2024",
            "La demande est porté par les familles et les artisans",  # grammar
            "CargoLyon doit ouvrir trois nouveaux magasins dès 2025"])
    _slide(prs, "Contexte", logo=False, bullets=
           ["CargoLyon est une entreprise de 12 salariés créée en 2019",
            "La mission vise à évaluer le potentiel du marché lyonais",  # spelling
            "Nous avons réalisé 5 entretiens"])
    _chart_slide(prs, "Évolution des ventes", ["2021", "2022", "2023", "2024"],
                 (1800, 2500, 3100, 2900))  # no source
    _slide(prs, "Analyse du marché",
           ["Le marché lyonnais atteint 210 M€ en 2024, soit le premier marché de France",
            "Tout les lyonnais vont passer au vélo cargo d'ici 2030",  # spelling + overclaim
            "Les ventes ont augmenté chaque année depuis 2021",  # contradicts chart (2024 drop)
            "Les artisans représentent 45 % des acheteurs et les familles 70 %"],  # > 100 %
           font="Comic Sans MS", color=PRGB(0xFF, 0x00, 0x00))  # off-charter
    _slide(prs, "Recommandations",
           ["Ouvrir trois magasins", "Faire de la publicité",
            "Améliorer l'expérience client"], size=10)  # too small, vague
    _add_slide_numbers(prs)
    prs.save(TODO / "exemple_etude_marche_velos_cargo.pptx")


def todo_docx():
    d = docx.Document()
    _docx_style(d)
    d.add_heading("Note de recommandation — Restaurant universitaire Le Campus", 0)
    d.add_paragraph("Client fictif · Livrable à relire")
    d.add_heading("Introduction", 1)
    d.add_paragraph(
        "Le restaurant accueil environ 800 étudiants par jours. Les étudiants se plaignent "
        "du temps d'attente, qui dépasse souvent 25 minutes.")  # grammar x2
    d.add_heading("Analyse", 1)
    d.add_paragraph(
        "Selon notre questionnaire, 92 % des étudiants sont satisfaits du service. "
        "Le temps d'attente moyen est de 8 minutes.")  # contradicts intro
    p = d.add_paragraph()
    r = p.add_run("Le prix moyen d'un repas est de 3,30 €, ce qui est trop cher pour les "
                  "étudiants. Il faut donc baisser les prix.")  # weak reasoning
    r.font.name = "Times New Roman"  # off-charter
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text = "Fréquentation"
    t.cell(0, 1).text = "Repas / jour"
    t.cell(1, 0).text = "2024"
    t.cell(1, 1).text = "650"  # inconsistent with 800, no source
    d.add_heading("Recomandations", 1)  # spelling
    d.add_paragraph("Nous recommandons d'embaucher du personnel et de rénover la salle.")
    d.save(TODO / "exemple_note_restaurant_universitaire.docx")


def todo_pdf():
    pdf = fitz.open()
    pages = [
        ("Audit organisationnel — BDE fictif", [
            "Livrable à relire - Mission 2025"]),
        ("1. Diagnostic", [
            "Le BDE compte 35 membres actifs répartis en 6 pôles.",
            "Le budget annuel est de 45 000 euros, dont 60 % pour les événements",
            "et 50 % pour la communication.",  # > 100 %
            "Les membres sont très motivé mais la passation est inexistante.",  # grammar
        ]),
        ("2. Recommandations", [
            "Mettre en place un guide de passation avant juin.",
            "Réduire le nombre de pôles de 6 à 4, ce qui doublera l'engagement.",  # causality
            "Créer un outil de suivi budgétaire partagé.",
        ]),
    ]
    for i, (title, lines) in enumerate(pages):
        page = pdf.new_page()
        page.insert_text((72, 80), title, fontsize=20, fontname="helv")
        y = 130
        for line in lines:
            page.insert_text((72, y), line, fontsize=11, fontname="helv")
            y += 22
        if i > 0:
            page.insert_text((540, 810), str(i + 1), fontsize=10, fontname="helv")
    pdf.save(TODO / "exemple_audit_bde.pdf")


def main():
    REF.mkdir(parents=True, exist_ok=True)
    TODO.mkdir(parents=True, exist_ok=True)
    global LOGO
    logo = _logo_file()
    LOGO = logo
    reference_pptx(logo)
    reference_docx(logo)
    todo_pptx()
    todo_docx()
    todo_pdf()
    print("Exemples générés dans", ROOT / "samples")


if __name__ == "__main__":
    main()
