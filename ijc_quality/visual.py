"""Rule-based checks against the IJC visual standards (config/charte_ijc.yaml)."""

from __future__ import annotations

from collections import defaultdict

from .models import Category, Issue, ParsedDocument, Severity
from .settings import charte as load_charte

_PENALTY = {Severity.CRITIQUE: 2.0, Severity.MAJEUR: 1.0, Severity.MINEUR: 0.5}


def _rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.strip().lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _is_neutral(hex_str: str) -> bool:
    r, g, b = _rgb(hex_str)
    return max(r, g, b) - min(r, g, b) <= 12  # black, white and greys


def _color_ok(hex_str: str, palette: list[str], tolerance: int) -> bool:
    if _is_neutral(hex_str):
        return True
    r, g, b = _rgb(hex_str)
    for p in palette:
        pr, pg, pb = _rgb(p)
        if ((r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2) ** 0.5 <= tolerance:
            return True
    return False


def _font_ok(font: str, allowed: list[str]) -> bool:
    f = font.lower().replace(" ", "").replace("-", "")
    return any(f.startswith(a.lower().replace(" ", "")) for a in allowed)


def _fmt_locations(locs: list[str], limit: int = 5) -> str:
    uniq = list(dict.fromkeys(locs))
    more = f" (+{len(uniq) - limit} autres)" if len(uniq) > limit else ""
    return ", ".join(uniq[:limit]) + more


def check_visual(doc: ParsedDocument, rules: dict | None = None) -> tuple[list[Issue], float]:
    """Return the charter issues and a 0-5 score."""
    rules = rules if rules is not None else load_charte()
    issues: list[Issue] = []

    def add(severity: Severity, problem: str, suggestion: str, location: str = "Document",
            section_id: str = ""):
        issues.append(Issue(category=Category.CHARTE, severity=severity, location=location,
                            section_id=section_id, problem=problem, suggestion=suggestion,
                            source="charte"))

    # ---- fonts ------------------------------------------------------------ #
    cfg = rules.get("fonts", {})
    allowed = (cfg.get("allowed_by_type") or {}).get(doc.file_type) or cfg.get("allowed")
    if cfg.get("enabled", True) and allowed:
        bad: dict[str, list[str]] = defaultdict(list)
        for s in doc.sections:
            for r in s.runs:
                if r.font and not _font_ok(r.font, allowed):
                    bad[r.font].append(s.location)
        for font, locs in bad.items():
            add(Severity.MINEUR,
                f"Police hors charte « {font} » utilisée : {_fmt_locations(locs)}.",
                f"Utiliser une police de la charte : {', '.join(allowed)}.",
                location=locs[0])

    # ---- colors ----------------------------------------------------------- #
    cfg = rules.get("colors", {})
    if cfg.get("enabled", True) and cfg.get("palette"):
        bad = defaultdict(list)
        for s in doc.sections:
            for r in s.runs:
                if r.color_hex and len(r.color_hex) == 6 and not _color_ok(
                        r.color_hex, cfg["palette"], int(cfg.get("tolerance", 30))):
                    bad[r.color_hex].append(s.location)
        for color, locs in bad.items():
            add(Severity.MINEUR,
                f"Couleur de texte hors charte #{color} : {_fmt_locations(locs)}.",
                "Utiliser les couleurs de la palette IJC.", location=locs[0])

    # ---- font size -------------------------------------------------------- #
    cfg = rules.get("font_size", {})
    if cfg.get("enabled", True):
        min_pt = cfg.get("min_pptx_pt" if doc.file_type == "pptx" else "min_body_pt", 10)
        small = [s.location for s in doc.sections
                 if any(r.size_pt and r.size_pt < min_pt - 0.1 for r in s.runs)]
        if small:
            add(Severity.MINEUR,
                f"Texte de taille inférieure à {min_pt} pt : {_fmt_locations(small)}.",
                f"Augmenter la taille à {min_pt} pt minimum (lisibilité).",
                location=small[0])

    # ---- logo on cover ---------------------------------------------------- #
    cfg = rules.get("logo", {})
    if cfg.get("enabled", True) and cfg.get("on_cover", True) and doc.sections:
        cover = doc.sections[0]
        if not cover.has_picture:
            add(Severity.MAJEUR,
                "Aucun logo / visuel détecté sur la page de couverture.",
                "Ajouter le logo IJC (et celui du client si prévu) sur la couverture.",
                location=cover.location, section_id=cover.id)

    # ---- slide format ----------------------------------------------------- #
    cfg = rules.get("slide_format", {})
    ratio = doc.metadata.get("slide_ratio")
    if cfg.get("enabled", True) and doc.file_type == "pptx" and ratio:
        expected = float(cfg.get("ratio", 1.78))
        if abs(ratio - expected) > 0.05:
            add(Severity.MAJEUR,
                f"Format de slide non conforme (ratio {ratio}, attendu {expected} soit 16:9).",
                "Repartir du template IJC en 16:9.")

    # ---- logo on each content slide --------------------------------------- #
    cfg = rules.get("logo", {})
    if (cfg.get("enabled", True) and cfg.get("on_each_slide") and doc.file_type == "pptx"
            and len(doc.sections) > 3):
        missing = [s.location for s in doc.sections[1:-1]
                   if not s.is_divider and not s.has_picture]
        if missing:
            add(Severity.MINEUR,
                f"Logo IJC absent sur {len(missing)} slide(s) de contenu : "
                f"{_fmt_locations(missing)}.",
                "Ajouter le petit logo IJC en haut à droite (ou repartir du template).",
                location=missing[0])

    # ---- content outside the slide ---------------------------------------- #
    cfg = rules.get("off_slide", {})
    if cfg.get("enabled", True) and doc.file_type == "pptx":
        for s in doc.sections:
            if s.off_slide:
                names = ", ".join(f"« {n} »" for n in s.off_slide[:4])
                add(Severity.MAJEUR,
                    f"{len(s.off_slide)} élément(s) dépassent du cadre de la slide ({names}) : "
                    "ils seront coupés ou invisibles en présentation et à l'export PDF.",
                    "Repositionner ces éléments dans la slide ou les supprimer.",
                    location=s.location, section_id=s.id)

    # ---- empty content slides --------------------------------------------- #
    cfg = rules.get("empty_slides", {})
    if cfg.get("enabled", True) and doc.file_type == "pptx" and len(doc.sections) > 2:
        empty = []
        for s in doc.sections[1:-1]:
            body = s.text.replace(s.title, "", 1) if s.title else s.text
            if (not s.is_divider and not s.has_chart and not s.has_table
                    and len(body.split()) <= 5):
                empty.append(s)
        if empty:
            sev = Severity.MAJEUR if len(empty) >= 3 else Severity.MINEUR
            add(sev,
                f"{len(empty)} slide(s) sans contenu (titre seul) : "
                f"{_fmt_locations([s.location for s in empty], 8)}.",
                "Compléter ces slides (graphique + message clé) ou les retirer avant envoi.",
                location=empty[0].location, section_id=empty[0].id)

    # ---- page numbers ----------------------------------------------------- #
    cfg = rules.get("page_numbers", {})
    if cfg.get("enabled", True) and len(doc.sections) > 2:
        if doc.file_type == "docx":
            missing = not doc.metadata.get("has_page_number", False)
        else:
            body = doc.sections[1:]
            numbered = sum(1 for s in body if s.has_page_number)
            missing = numbered < len(body) / 2
        if missing:
            add(Severity.MINEUR,
                "Numérotation des pages / slides absente ou incomplète.",
                "Activer les numéros de page (pied de page) sur tout le document.")

    # ---- sources under charts / tables ------------------------------------ #
    cfg = rules.get("sources_under_charts", {})
    if cfg.get("enabled", True):
        keywords = [k.lower() for k in cfg.get("keywords", ["source"])]
        for s in doc.sections:
            visual = s.has_chart or s.has_table or (
                doc.file_type == "pdf" and s.has_picture and s.index > 0)
            if visual and not any(k in s.text.lower() for k in keywords):
                what = "graphique" if s.has_chart else ("tableau" if s.has_table else "visuel")
                add(Severity.MAJEUR,
                    f"{what.capitalize()} sans source indiquée.",
                    "Ajouter « Source : … (année) » sous le graphique ou le tableau.",
                    location=s.location, section_id=s.id)

    # ---- slide density ---------------------------------------------------- #
    cfg = rules.get("slide_density", {})
    if cfg.get("enabled", True) and doc.file_type == "pptx":
        limit = int(cfg.get("max_words_per_slide", 120))
        for s in doc.sections:
            words = len(s.text.split())
            if words > limit:
                add(Severity.MINEUR,
                    f"Slide trop chargée ({words} mots, limite {limit}).",
                    "Alléger : garder le message clé, passer le détail en annexe.",
                    location=s.location, section_id=s.id)

    score = max(0.0, 5.0 - sum(_PENALTY[i.severity] for i in issues))
    return issues, round(score, 2)
