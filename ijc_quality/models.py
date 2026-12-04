"""Shared data models for the AI Quality Assistant."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- #
# Parsed document
# --------------------------------------------------------------------------- #

class TextRun(BaseModel):
    """Formatting information for a run of text (used by the visual checks)."""

    font: str | None = None
    size_pt: float | None = None
    color_hex: str | None = None  # "1F3864" (no leading #)


class Section(BaseModel):
    """A logical unit of a deliverable: a slide, a PDF page or a Word paragraph block."""

    id: str  # stable identifier, e.g. "S3" (slide 3), "P2" (page 2), "B12" (block 12)
    location: str  # human-readable label shown to the user, e.g. "Slide 3"
    index: int  # 0-based position (slide / page / paragraph index)
    title: str = ""
    text: str = ""
    has_picture: bool = False
    has_chart: bool = False
    has_table: bool = False
    has_page_number: bool | None = None  # only known for some formats
    runs: list[TextRun] = Field(default_factory=list)
    off_slide: list[str] = Field(default_factory=list)  # shapes outside the slide area
    is_divider: bool = False  # section divider slide (few words, no visual)
    layout: str = ""


class ParsedDocument(BaseModel):
    filename: str
    file_type: Literal["docx", "pptx", "pdf"]
    language: str = "fr"  # ISO code detected
    sections: list[Section]
    metadata: dict = Field(default_factory=dict)

    @property
    def full_text(self) -> str:
        return "\n\n".join(s.text for s in self.sections if s.text.strip())

    def outline(self) -> list[str]:
        return [f"{s.location} : {s.title}" for s in self.sections if s.title.strip()]

    def as_prompt_text(self, max_chars: int | None = None) -> str:
        """Document rendered with location markers, so the LLM can cite them."""
        parts = []
        for s in self.sections:
            if not s.text.strip():
                continue
            header = f"[{s.id} | {s.location}]"
            if s.title:
                header += f" Titre : {s.title}"
            parts.append(f"{header}\n{s.text.strip()}")
        text = "\n\n".join(parts)
        if max_chars and len(text) > max_chars:
            raise ValueError(
                f"Le document fait {len(text)} caractères, au-delà de la limite de "
                f"{max_chars}. Découpez-le ou augmentez MAX_DOCUMENT_CHARS."
            )
        return text


# --------------------------------------------------------------------------- #
# Review results
# --------------------------------------------------------------------------- #

class Category(str, Enum):
    ORTHOGRAPHE = "orthographe"  # spelling / grammar (LanguageTool)
    STRUCTURE = "structure"  # outline, flow, missing parts
    COHERENCE = "coherence"  # contradictions, inconsistencies
    RAISONNEMENT = "raisonnement"  # weak / insufficiently developed reasoning
    CHIFFRES = "chiffres"  # figures / facts to verify
    CHARTE = "charte"  # IJC visual standards
    SUGGESTION = "suggestion"  # improvement ideas


CATEGORY_LABELS = {
    Category.ORTHOGRAPHE: "Orthographe & grammaire",
    Category.STRUCTURE: "Structure",
    Category.COHERENCE: "Cohérence & contradictions",
    Category.RAISONNEMENT: "Raisonnements fragiles",
    Category.CHIFFRES: "Chiffres & faits à vérifier",
    Category.CHARTE: "Charte visuelle IJC",
    Category.SUGGESTION: "Pistes d'amélioration",
}


class Severity(str, Enum):
    CRITIQUE = "critique"
    MAJEUR = "majeur"
    MINEUR = "mineur"


SEVERITY_ORDER = {Severity.CRITIQUE: 0, Severity.MAJEUR: 1, Severity.MINEUR: 2}


class Issue(BaseModel):
    category: Category
    severity: Severity
    section_id: str = ""  # matches Section.id when known
    location: str = ""  # "Slide 4", "Page 2", "Document"
    quote: str = ""  # exact excerpt of the deliverable (used to anchor annotations)
    problem: str
    suggestion: str = ""
    source: Literal["languagetool", "claude", "charte"] = "claude"


class CriterionScore(BaseModel):
    criterion_id: str
    label: str
    score: float  # 0..5
    weight: float
    justification: str = ""
    automatic: bool = False  # computed by rules rather than by the LLM


class ReviewReport(BaseModel):
    filename: str
    language: str
    document_type: str = ""
    summary: str = ""
    strengths: list[str] = Field(default_factory=list)
    reference_comparison: str = ""
    references_used: list[str] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)
    criteria: list[CriterionScore] = Field(default_factory=list)
    global_score: float = 0.0  # 0..100
    ready_for_review: bool = False
    readiness_reason: str = ""
    warnings: list[str] = Field(default_factory=list)  # e.g. "Claude non configuré"

    def issues_by_category(self) -> dict[Category, list[Issue]]:
        out: dict[Category, list[Issue]] = {c: [] for c in Category}
        for issue in self.issues:
            out[issue.category].append(issue)
        for lst in out.values():
            lst.sort(key=lambda i: SEVERITY_ORDER[i.severity])
        return out
