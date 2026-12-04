"""Extract text, structure and formatting from .docx, .pptx and .pdf deliverables."""

from __future__ import annotations

import io
import re
from pathlib import Path

from langdetect import DetectorFactory, LangDetectException, detect

from .models import ParsedDocument, Section, TextRun

DetectorFactory.seed = 0

SUPPORTED_EXTENSIONS = {".docx", ".pptx", ".pdf"}

_HEADING_STYLES = ("heading", "titre", "title")


def detect_language(text: str) -> str:
    sample = text[:5000].strip()
    if len(sample) < 20:
        return "fr"
    try:
        lang = detect(sample)
    except LangDetectException:
        return "fr"
    return "en" if lang == "en" else "fr"


def parse_document(filename: str, data: bytes) -> ParsedDocument:
    ext = Path(filename).suffix.lower()
    if ext == ".docx":
        doc = _parse_docx(filename, data)
    elif ext == ".pptx":
        doc = _parse_pptx(filename, data)
    elif ext == ".pdf":
        doc = _parse_pdf(filename, data)
    else:
        raise ValueError(
            f"Format non supporté : {ext}. Formats acceptés : .docx, .pptx, .pdf"
        )
    doc.language = detect_language(doc.full_text)
    if not doc.full_text.strip():
        raise ValueError(
            "Aucun texte n'a pu être extrait. S'il s'agit d'un PDF scanné, "
            "exportez plutôt le fichier source (.docx / .pptx)."
        )
    return doc


# --------------------------------------------------------------------------- #
# Word
# --------------------------------------------------------------------------- #

def _hex(color) -> str | None:
    try:
        if color is not None and color.type is not None and color.rgb is not None:
            return str(color.rgb).upper()
    except (AttributeError, ValueError):
        pass
    return None


def _docx_run_info(run, paragraph) -> TextRun:
    font = run.font.name or paragraph.style.font.name
    size = run.font.size or paragraph.style.font.size
    return TextRun(
        font=font,
        size_pt=size.pt if size else None,
        color_hex=_hex(run.font.color),
    )


def _is_heading(paragraph) -> bool:
    name = (paragraph.style.name or "").lower() if paragraph.style is not None else ""
    return name.startswith(_HEADING_STYLES)


def _docx_has_page_number(document) -> bool:
    for section in document.sections:
        for part in (section.footer, section.header, section.first_page_footer):
            try:
                xml = part._element.xml
            except Exception:
                continue
            if "PAGE" in xml and ("fldSimple" in xml or "instrText" in xml):
                return True
    return False


def _parse_docx(filename: str, data: bytes) -> ParsedDocument:
    import docx  # python-docx

    document = docx.Document(io.BytesIO(data))
    has_page_number = _docx_has_page_number(document)

    sections: list[Section] = []
    current: dict | None = None

    pending_picture = False

    def flush():
        nonlocal pending_picture
        if current and not (current["text"] or current["title"]):
            # e.g. a logo placed before the title: attach it to the next block
            pending_picture = pending_picture or current["picture"]
        if current and (current["text"] or current["title"]):
            current["picture"] = current["picture"] or pending_picture
            pending_picture = False
            idx = len(sections)
            title = current["title"]
            location = f"Partie {idx + 1}" + (f" « {title[:60]} »" if title else "")
            sections.append(
                Section(
                    id=f"B{idx + 1}",
                    location=location,
                    index=idx,
                    title=title,
                    text="\n".join(current["text"]),
                    has_picture=current["picture"],
                    has_chart=current["chart"],
                    has_table=current["table"],
                    has_page_number=has_page_number,
                    runs=current["runs"],
                )
            )

    def new_block(title: str = "") -> dict:
        return {"title": title, "text": [], "runs": [], "picture": False,
                "chart": False, "table": False}

    current = new_block()
    body = document.element.body
    # iterate paragraphs and tables in document order
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, document)
            text = p.text.strip()
            xml = child.xml
            if _is_heading(p) and text:
                flush()
                current = new_block(text)
                current["text"].append(text)
            elif text:
                current["text"].append(text)
            if "graphic" in xml:
                if "drawingml/2006/chart" in xml:
                    current["chart"] = True
                else:
                    current["picture"] = True
            for run in p.runs:
                if run.text.strip():
                    current["runs"].append(_docx_run_info(run, p))
        elif tag == "tbl":
            table = Table(child, document)
            current["table"] = True
            for row in table.rows:
                cells = []
                for cell in row.cells:
                    t = cell.text.strip()
                    if t and (not cells or cells[-1] != t):  # merged cells repeat
                        cells.append(t)
                if cells:
                    current["text"].append(" | ".join(cells))
    flush()

    # first picture anywhere before the first heading counts as cover logo
    return ParsedDocument(
        filename=filename,
        file_type="docx",
        sections=sections,
        metadata={
            "has_page_number": has_page_number,
            "core_title": document.core_properties.title or "",
            "author": document.core_properties.author or "",
        },
    )


# --------------------------------------------------------------------------- #
# PowerPoint
# --------------------------------------------------------------------------- #

def _iter_shapes(shapes):
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _iter_shapes(shape.shapes)
        else:
            yield shape


def _parse_pptx(filename: str, data: bytes) -> ParsedDocument:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER

    prs = Presentation(io.BytesIO(data))
    sw, sh_ = prs.slide_width or 0, prs.slide_height or 0
    tol = 914400 // 4  # 1/4 inch tolerance
    sections: list[Section] = []
    for i, slide in enumerate(prs.slides):
        title = _pptx_title(slide)
        lines: list[str] = []
        runs: list[TextRun] = []
        has_picture = has_chart = has_table = has_page_number = False
        text_shapes = 0
        for shape in _iter_shapes(slide.shapes):
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                has_picture = True
            if getattr(shape, "is_placeholder", False):
                try:
                    if shape.placeholder_format.type == PP_PLACEHOLDER.SLIDE_NUMBER:
                        has_page_number = True
                    if shape.placeholder_format.type == PP_PLACEHOLDER.PICTURE:
                        has_picture = True
                except ValueError:
                    pass
            if getattr(shape, "has_chart", False) and shape.has_chart:
                has_chart = True
            if getattr(shape, "has_table", False) and shape.has_table:
                has_table = True
                for row in shape.table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text.strip()]
                    if cells:
                        lines.append(" | ".join(cells))
            if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
                if _looks_like_page_number(shape.text_frame.text.strip(), i + 1):
                    has_page_number = True
                    continue
                if shape.text_frame.text.strip():
                    text_shapes += 1
                for para in shape.text_frame.paragraphs:
                    t = "".join(r.text for r in para.runs).strip()
                    if t:
                        lines.append(t)
                    for r in para.runs:
                        if r.text.strip():
                            runs.append(
                                TextRun(
                                    font=r.font.name,
                                    size_pt=r.font.size.pt if r.font.size else None,
                                    color_hex=_hex(r.font.color),
                                )
                            )
        # Content placed (partly) outside the slide: invisible in slideshow / PDF export
        off_slide = []
        for shape in slide.shapes:
            if shape.left is None or shape.top is None or not shape.width:
                continue
            if (shape.left + shape.width > sw + tol or shape.left < -tol
                    or shape.top + (shape.height or 0) > sh_ + tol or shape.top < -tol):
                label = shape.text_frame.text.strip()[:40] if getattr(
                    shape, "has_text_frame", False) and shape.has_text_frame else ""
                off_slide.append(label or shape.name)
        text = "\n".join(lines)
        sections.append(
            Section(
                id=f"S{i + 1}",
                location=f"Slide {i + 1}",
                index=i,
                title=title,
                text=text,
                has_picture=has_picture,
                has_chart=has_chart,
                has_table=has_table,
                has_page_number=has_page_number,
                runs=runs,
                off_slide=off_slide,
                is_divider=_is_divider(slide, runs, text, text_shapes,
                                       has_picture or has_chart or has_table),
                layout=slide.slide_layout.name or "",
            )
        )
    return ParsedDocument(
        filename=filename,
        file_type="pptx",
        sections=sections,
        metadata={"slide_count": len(sections),
                  "slide_ratio": round(sw / sh_, 2) if sh_ else None},
    )


def _is_divider(slide, runs: list[TextRun], text: str, text_shapes: int,
                has_visual: bool) -> bool:
    """Section divider: a few words in large type (or a title/section layout), no visual."""
    if has_visual or text_shapes > 2 or not 0 < len(text.split()) <= 10:
        return False
    sizes = [r.size_pt for r in runs if r.size_pt]
    if sizes:
        return max(sizes) >= 28
    layout = (slide.slide_layout.name or "").lower()
    return any(k in layout for k in ("section", "diapositive de titre", "title slide"))


def _pptx_title(slide) -> str:
    """Title placeholder, else a text box named "Title"/"Titre", else the top-most text."""
    try:
        if slide.shapes.title is not None and slide.shapes.title.text_frame.text.strip():
            return " ".join(slide.shapes.title.text_frame.text.split())
    except (AttributeError, KeyError):
        pass
    candidates = []
    for shape in slide.shapes:
        if not (getattr(shape, "has_text_frame", False) and shape.has_text_frame):
            continue
        text = shape.text_frame.text.strip()
        if not text or text.isdigit():
            continue
        name = (shape.name or "").lower()
        if name.startswith(("title", "titre")):
            return " ".join(text.split())
        candidates.append((shape.top or 0, " ".join(text.split())))
    if candidates:
        top, text = min(candidates)
        if top < 914400 * 1.5:  # within the top 1.5 inch
            return text[:150]
    return ""


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #

def _parse_pdf(filename: str, data: bytes) -> ParsedDocument:
    import pymupdf as fitz

    pdf = fitz.open(stream=data, filetype="pdf")
    sections: list[Section] = []
    for i, page in enumerate(pdf):
        text = page.get_text("text").strip()
        runs: list[TextRun] = []
        biggest = (0.0, "")
        for block in page.get_text("dict").get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    t = span.get("text", "").strip()
                    if not t:
                        continue
                    size = float(span.get("size", 0))
                    runs.append(
                        TextRun(
                            font=_clean_pdf_font(span.get("font", "")),
                            size_pt=round(size, 1),
                            color_hex=f"{int(span.get('color', 0)):06X}",
                        )
                    )
                    if size > biggest[0] + 0.5 and len(t) > 3:
                        biggest = (size, t)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        has_page_number = bool(
            lines and (_looks_like_page_number(lines[-1], i + 1)
                       or _looks_like_page_number(lines[0], i + 1))
        )
        sections.append(
            Section(
                id=f"P{i + 1}",
                location=f"Page {i + 1}",
                index=i,
                title=biggest[1][:120],
                text=text,
                has_picture=bool(page.get_images()),
                has_page_number=has_page_number,
                runs=runs,
            )
        )
    return ParsedDocument(
        filename=filename,
        file_type="pdf",
        sections=sections,
        metadata={"page_count": len(sections)},
    )


def _clean_pdf_font(name: str) -> str:
    # "ABCDEF+Montserrat-Bold" -> "Montserrat-Bold"
    return name.split("+", 1)[-1] if name else name


def _looks_like_page_number(line: str, page_no: int) -> bool:
    m = re.fullmatch(r"(?:page\s*)?(\d{1,4})(?:\s*(?:/|sur|of)\s*\d{1,4})?", line.lower())
    return bool(m and abs(int(m.group(1)) - page_no) <= 2)
