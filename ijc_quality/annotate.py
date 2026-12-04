"""Produce an annotated copy of the deliverable, like a human proofreader would.

- Word (.docx): real Word comments in the margin, anchored on the quoted text.
- PowerPoint (.pptx): a summary slide at the start, yellow "post-it" notes next to each
  slide (outside the visible area: they never show in slideshow mode) and the remarks
  copied into the speaker notes.
- PDF: highlights with pop-up comments on the quoted text, or sticky notes.
"""

from __future__ import annotations

import io
import re
from collections import defaultdict

from .models import CATEGORY_LABELS, SEVERITY_ORDER, Issue, ReviewReport

AUTHOR = "AI Quality Assistant"
INITIALS = "IA"


def annotate(file_type: str, data: bytes, report: ReviewReport) -> bytes:
    if file_type == "docx":
        return annotate_docx(data, report)
    if file_type == "pptx":
        return annotate_pptx(data, report)
    if file_type == "pdf":
        return annotate_pdf(data, report)
    raise ValueError(file_type)


def _comment_text(issue: Issue) -> str:
    label = CATEGORY_LABELS[issue.category]
    txt = f"[{label} · {issue.severity.value}] {issue.problem}"
    if issue.suggestion:
        txt += f"\n→ {issue.suggestion}"
    return txt


def _summary_text(report: ReviewReport) -> str:
    status = "✅ Prêt pour relecture alumni" if report.ready_for_review else "⚠️ À retravailler"
    lines = [
        f"Relecture automatique — score qualité {report.global_score:.0f}/100 — {status}",
        report.readiness_reason,
        "",
        report.summary,
        "",
        "Rappel : cette pré-relecture ne remplace ni le PM, ni la Qualité, ni les alumni.",
    ]
    return "\n".join(lines).strip()


def _sorted(issues: list[Issue]) -> list[Issue]:
    return sorted(issues, key=lambda i: SEVERITY_ORDER[i.severity])


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


# --------------------------------------------------------------------------- #
# Word
# --------------------------------------------------------------------------- #

def _docx_blocks(document) -> list[list]:
    """Paragraphs grouped exactly like parsers._parse_docx groups them into B1, B2..."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    from .parsers import _is_heading

    blocks, cur, cur_has = [], [], False
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, document)
            text = p.text.strip()
            if _is_heading(p) and text:
                if cur_has:
                    blocks.append(cur)
                cur, cur_has = [p], True
            else:
                cur.append(p)
                cur_has = cur_has or bool(text)
        elif tag == "tbl":
            for row in Table(child, document).rows:
                for cell in row.cells:
                    for p in cell.paragraphs:
                        cur.append(p)
                        cur_has = cur_has or bool(p.text.strip())
    if cur_has:
        blocks.append(cur)
    return blocks


def _runs_for_quote(paragraph, quote: str):
    """Runs of the paragraph overlapping the quote (whole runs: python-docx can't split)."""
    runs = [r for r in paragraph.runs]
    if not runs:
        return []
    full = "".join(r.text for r in runs)
    start = full.lower().find(quote.lower())
    if start < 0:
        return []
    end, pos, out = start + len(quote), 0, []
    for r in runs:
        r_end = pos + len(r.text)
        if r_end > start and pos < end:
            out.append(r)
        pos = r_end
    return out


def annotate_docx(data: bytes, report: ReviewReport) -> bytes:
    import docx

    document = docx.Document(io.BytesIO(data))
    blocks = _docx_blocks(document)
    all_paragraphs = [p for b in blocks for p in b]
    first = next((p for p in all_paragraphs if p.runs and p.text.strip()), None)
    if first is None:
        return data

    def anchor(issue: Issue):
        candidates = all_paragraphs
        if issue.section_id.startswith("B"):
            try:
                candidates = blocks[int(issue.section_id[1:]) - 1] + all_paragraphs
            except (ValueError, IndexError):
                pass
        if issue.quote:
            q = _norm(issue.quote)
            for p in candidates:
                if q and q in _norm(p.text):
                    runs = _runs_for_quote(p, issue.quote)
                    if runs:
                        return runs
                    if p.runs:
                        return p.runs
            # partial match on the first words of a long quote
            head = " ".join(issue.quote.split()[:6])
            for p in candidates:
                if len(head) > 15 and _norm(head) in _norm(p.text) and p.runs:
                    return p.runs
        for p in candidates:  # first non-empty paragraph of the section
            if p.runs and p.text.strip():
                return p.runs[:1]
        return first.runs[:1]

    document.add_comment(first.runs[:1], text=_summary_text(report), author=AUTHOR,
                         initials=INITIALS)
    for issue in _sorted(report.issues):
        document.add_comment(anchor(issue), text=_comment_text(issue), author=AUTHOR,
                             initials=INITIALS)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


# --------------------------------------------------------------------------- #
# PowerPoint
# --------------------------------------------------------------------------- #

def annotate_pptx(data: bytes, report: ReviewReport) -> bytes:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Emu, Pt

    IJC_BLUE, IJC_RED = RGBColor(0x08, 0x00, 0xA9), RGBColor(0xF8, 0x2C, 0x3F)
    prs = Presentation(io.BytesIO(data))
    slides = list(prs.slides)
    by_slide: dict[int, list[Issue]] = defaultdict(list)
    for issue in report.issues:
        idx = 0
        if issue.section_id.startswith("S"):
            try:
                idx = int(issue.section_id[1:]) - 1
            except ValueError:
                idx = 0
        if 0 <= idx < len(slides):
            by_slide[idx].append(issue)

    note_w = Emu(int(prs.slide_width * 0.45))
    for idx, issues in by_slide.items():
        slide = slides[idx]
        issues = _sorted(issues)
        text = "\n\n".join(
            (f"« {i.quote[:80]} »\n" if i.quote else "") + _comment_text(i) for i in issues)
        # Post-it outside the slide (visible while editing, hidden in slideshow)
        box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, prs.slide_width + Emu(150000), 0,
                                     note_w, prs.slide_height)
        box.name = "Relecture IA"
        box.fill.solid()
        box.fill.fore_color.rgb = RGBColor(0xFF, 0xF2, 0x9E)
        box.line.color.rgb = RGBColor(0xE0, 0xB0, 0x00)
        tf = box.text_frame
        tf.word_wrap = True
        tf.text = f"🔎 Relecture IA — {len(issues)} remarque(s)\n\n{text}"
        for para in tf.paragraphs:
            for run in para.runs:
                run.font.size = Pt(9)
                run.font.color.rgb = RGBColor(0x20, 0x20, 0x20)
        # Speaker notes
        notes = slide.notes_slide.notes_text_frame
        prefix = (notes.text + "\n\n") if notes.text.strip() else ""
        notes.text = prefix + "=== Relecture IA ===\n" + text

    # Summary slide, moved to the first position
    layout = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[-1]
    summary = prs.slides.add_slide(layout)
    tb = summary.shapes.add_textbox(Emu(int(prs.slide_width * 0.05)),
                                    Emu(int(prs.slide_height * 0.05)),
                                    Emu(int(prs.slide_width * 0.9)),
                                    Emu(int(prs.slide_height * 0.9)))
    tf = tb.text_frame
    tf.word_wrap = True
    counts = defaultdict(int)
    for i in report.issues:
        counts[i.category] += 1
    status = ("✅ Prêt pour relecture alumni" if report.ready_for_review
              else "⚠️ À retravailler")
    paragraphs = [
        ("Pré-relecture IA", 28, IJC_BLUE, True),
        (f"Score qualité {report.global_score:.0f}/100 — {status}", 18, IJC_RED, True),
        (report.readiness_reason, 14, IJC_BLUE, False),
        (report.summary, 14, None, False),
        ("Remarques par catégorie : " + ", ".join(
            f"{CATEGORY_LABELS[c]} : {n}" for c, n in counts.items()), 14, None, False),
        ("Slide à supprimer avant envoi. Les remarques sont dans les post-its jaunes à "
         "droite de chaque slide (hors zone visible) et dans les notes. Cette pré-relecture "
         "ne remplace ni le PM, ni la Qualité, ni les alumni.", 11, None, False),
    ]
    for idx, (text, size, color, bold) in enumerate(paragraphs):
        para = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        para.space_after = Pt(10)
        run = para.add_run()
        run.text = text
        run.font.name = "Raleway"
        run.font.size = Pt(size)
        run.font.bold = bold
        if color:
            run.font.color.rgb = color
    sld_ids = prs.slides._sldIdLst
    new = list(sld_ids)[-1]
    sld_ids.remove(new)
    sld_ids.insert(0, new)

    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #

def annotate_pdf(data: bytes, report: ReviewReport) -> bytes:
    import pymupdf as fitz

    pdf = fitz.open(stream=data, filetype="pdf")
    if pdf.page_count == 0:
        return data
    sticky_y: dict[int, float] = defaultdict(lambda: 20.0)

    def sticky(page, text):
        y = sticky_y[page.number]
        annot = page.add_text_annot(fitz.Point(page.rect.width - 30, y), text, icon="Comment")
        annot.set_info(title=AUTHOR, content=text)
        annot.update()
        sticky_y[page.number] = min(page.rect.height - 30, y + 24)

    sticky(pdf[0], _summary_text(report))
    for issue in _sorted(report.issues):
        page_idx = 0
        if issue.section_id.startswith("P"):
            try:
                page_idx = int(issue.section_id[1:]) - 1
            except ValueError:
                page_idx = 0
        page = pdf[min(max(page_idx, 0), pdf.page_count - 1)]
        text = _comment_text(issue)
        rects = []
        if issue.quote:
            rects = page.search_for(issue.quote)
            if not rects and len(issue.quote) > 40:
                rects = page.search_for(issue.quote[:40])
        if rects:
            annot = page.add_highlight_annot(rects[:6])
            annot.set_info(title=AUTHOR, content=text)
            annot.update()
        else:
            sticky(page, text)
    out = pdf.tobytes(garbage=3, deflate=True)
    pdf.close()
    return out
