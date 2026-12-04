"""Orchestration: parse -> spelling -> charter -> RAG -> Claude -> scoring."""

from __future__ import annotations

import logging
from typing import Callable

from .models import Category, CriterionScore, Issue, ParsedDocument, ReviewReport, Severity
from .settings import Settings, quality_grid

log = logging.getLogger(__name__)

Progress = Callable[[float, str], None]


def spelling_score(doc: ParsedDocument, spelling_issues: list[Issue]) -> float:
    """0-5 score from the density of spelling/grammar errors (per 1,000 words)."""
    words = max(1, len(doc.full_text.split()))
    per_k = len(spelling_issues) * 1000 / words
    # 0 error -> 5 ; 2/1000 -> 4 ; 5/1000 -> 2.5 ; >=10/1000 -> 0
    return round(max(0.0, 5.0 - per_k * 0.5), 2)


def compute_scores(report: ReviewReport, llm_criteria: list[CriterionScore],
                   auto_scores: dict[str, tuple[float, str]], grid: dict | None = None) -> None:
    grid = grid or quality_grid()
    criteria: list[CriterionScore] = []
    by_id = {c.criterion_id: c for c in llm_criteria}
    for c in grid.get("criteria", []):
        if c.get("automatic"):
            if c["id"] in auto_scores:
                score, why = auto_scores[c["id"]]
                criteria.append(CriterionScore(
                    criterion_id=c["id"], label=c["label"], weight=float(c.get("weight", 1)),
                    score=score, justification=why, automatic=True))
        elif c["id"] in by_id:
            criteria.append(by_id[c["id"]])
    report.criteria = criteria

    total_w = sum(c.weight for c in criteria)
    report.global_score = round(
        sum(c.score / 5 * 100 * c.weight for c in criteria) / total_w, 1) if total_w else 0.0

    readiness = grid.get("readiness", {})
    min_score = float(readiness.get("min_global_score", 70))
    max_crit = int(readiness.get("max_critical_issues", 0))
    n_crit = sum(1 for i in report.issues if i.severity == Severity.CRITIQUE)
    llm_done = any(not c.automatic for c in criteria)

    if not llm_done:
        report.ready_for_review = False
        report.readiness_reason = ("Analyse de fond (Claude) non effectuée : seul le contrôle "
                                   "de forme a été réalisé.")
    elif report.global_score >= min_score and n_crit <= max_crit:
        report.ready_for_review = True
        report.readiness_reason = (f"Score {report.global_score:.0f}/100 ≥ {min_score:.0f} et "
                                   f"{n_crit} point(s) critique(s).")
    else:
        reasons = []
        if report.global_score < min_score:
            reasons.append(f"score {report.global_score:.0f}/100 < {min_score:.0f}")
        if n_crit > max_crit:
            reasons.append(f"{n_crit} point(s) critique(s) à corriger")
        report.readiness_reason = "À retravailler avant relecture : " + ", ".join(reasons) + "."


def run_review(doc: ParsedDocument, settings: Settings, *, spell_checker=None,
               knowledge_base=None, reviewer=None, progress: Progress | None = None,
               ) -> ReviewReport:
    from .visual import check_visual

    def step(p: float, msg: str):
        log.info(msg)
        if progress:
            progress(p, msg)

    report = ReviewReport(filename=doc.filename, language=doc.language)
    auto_scores: dict[str, tuple[float, str]] = {}

    # 1. Spelling & grammar ------------------------------------------------- #
    step(0.10, "Vérification de l'orthographe et de la grammaire (LanguageTool)…")
    if spell_checker is not None:
        try:
            spelling = spell_checker.check(doc)
            report.issues.extend(spelling)
            auto_scores["forme"] = (spelling_score(doc, spelling),
                                    f"{len(spelling)} faute(s) détectée(s) pour "
                                    f"{len(doc.full_text.split())} mots.")
        except Exception as exc:  # network error, rate limit...
            log.exception("LanguageTool failed")
            report.warnings.append("Correcteur orthographique indisponible (LanguageTool injoignable "
                                   f"ou quota dépassé). Détail : {str(exc)[:160]}")
    else:
        report.warnings.append("Correcteur orthographique désactivé.")

    # 2. Visual charter ----------------------------------------------------- #
    step(0.25, "Contrôle de la charte visuelle IJC…")
    charte_issues, charte_score = check_visual(doc)
    report.issues.extend(charte_issues)
    auto_scores["charte"] = (charte_score, f"{len(charte_issues)} écart(s) à la charte.")

    # 3. References from past deliverables ---------------------------------- #
    refs = []
    if knowledge_base is not None:
        step(0.35, "Recherche de livrables similaires dans la base IJC…")
        try:
            refs = knowledge_base.find_references(doc)
            report.references_used = sorted({r.filename for r in refs})
        except Exception as exc:
            log.exception("RAG failed")
            report.warnings.append(f"Base de livrables indisponible : {str(exc)[:200]}")

    # 4. Claude ------------------------------------------------------------- #
    llm_criteria: list[CriterionScore] = []
    if reviewer is not None:
        step(0.45, "Analyse approfondie par Claude (structure, cohérence, raisonnement, "
                   "chiffres)… cela peut prendre 1 à 3 minutes.")
        try:
            issues, llm_criteria, raw = reviewer.review(doc, refs)
            report.issues.extend(issues)
            report.summary = raw.summary
            report.document_type = raw.document_type
            report.strengths = raw.strengths
            report.reference_comparison = raw.reference_comparison
        except Exception as exc:
            log.exception("Claude review failed")
            report.warnings.append(f"Analyse IA indisponible : {str(exc)[:300]}")
    else:
        report.warnings.append("Clé API Anthropic absente : seule l'analyse de forme est "
                               "réalisée (orthographe et charte).")

    step(0.95, "Calcul du score qualité…")
    compute_scores(report, llm_criteria, auto_scores)
    if not report.summary:
        n = len(report.issues)
        report.summary = (f"{n} point(s) relevé(s) par les contrôles automatiques "
                          f"(orthographe et charte).")
    step(1.0, "Analyse terminée.")
    return report


def count_by_category(report: ReviewReport) -> dict[Category, int]:
    return {c: len(v) for c, v in report.issues_by_category().items()}
