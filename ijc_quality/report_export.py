"""Export the review report as Markdown (to paste in an email / Notion / Teams)."""

from __future__ import annotations

from .models import CATEGORY_LABELS, ReviewReport

SEVERITY_ICON = {"critique": "🔴", "majeur": "🟠", "mineur": "🟡"}


def to_markdown(report: ReviewReport) -> str:
    status = "✅ Prêt pour relecture alumni" if report.ready_for_review else "⚠️ À retravailler"
    out = [
        f"# Pré-relecture IA — {report.filename}",
        "",
        f"**Score qualité : {report.global_score:.0f}/100** — {status}  ",
        f"_{report.readiness_reason}_",
        "",
    ]
    if report.document_type:
        out.append(f"**Type de livrable :** {report.document_type}\n")
    out += ["## Synthèse", report.summary, ""]
    if report.strengths:
        out.append("## Points forts")
        out += [f"- {s}" for s in report.strengths]
        out.append("")
    if report.reference_comparison:
        out += ["## Comparaison avec les livrables de référence IJC",
                report.reference_comparison, ""]
        if report.references_used:
            out.append("_Références : " + ", ".join(report.references_used) + "_\n")
    out += ["## Grille Qualité", "", "| Critère | Note | Commentaire |", "|---|---|---|"]
    for c in report.criteria:
        auto = " (auto)" if c.automatic else ""
        out.append(f"| {c.label}{auto} | {c.score:.1f}/5 | "
                   f"{c.justification.replace('|', '/')} |")
    out.append("")
    for cat, issues in report.issues_by_category().items():
        if not issues:
            continue
        out.append(f"## {CATEGORY_LABELS[cat]} ({len(issues)})")
        for i in issues:
            line = f"- {SEVERITY_ICON[i.severity.value]} **{i.location or 'Document'}** — {i.problem}"
            if i.quote and i.source != "languagetool":
                line += f"\n  > « {i.quote} »"
            if i.suggestion:
                line += f"\n  → {i.suggestion}"
            out.append(line)
        out.append("")
    if report.warnings:
        out.append("## Avertissements")
        out += [f"- {w}" for w in report.warnings]
        out.append("")
    out.append("---\n_Pré-relecture automatique : elle ne remplace ni le PM, ni le "
               "département Qualité, ni la relecture des alumni._")
    return "\n".join(out)
