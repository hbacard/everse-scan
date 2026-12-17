"""Markdown reporter for everse-scan."""

from __future__ import annotations

from everse_scan.context.git_history import SHALLOW_NOTE
from everse_scan.knowledge.rsqkit import split_task_pages, task_page_url
from everse_scan.models import CheckStatus, ScanResult
from everse_scan.priorities import (
    CRITICAL_FIX,
    EFFORT_LABELS,
    IMPACT_LABELS,
    LONG_TERM,
    LOW_PRIORITY,
    QUICK_WIN,
    STANDARD,
    prioritize_checks,
)

STATUS_ICONS = {
    CheckStatus.PASS: "✅ Pass",
    CheckStatus.WARN: "⚠️ Warn",
    CheckStatus.FAIL: "❌ Fail",
    CheckStatus.NA: "⬜ N/A",
}


def _quality_dimensions(result: ScanResult) -> list[tuple[str, str, str]]:
    """Calculate quality dimension scores."""
    checks_by_name = {c.name: c for c in result.checks}

    def dim_status(check_names: list[str]) -> str:
        statuses = [checks_by_name.get(n).status for n in check_names if checks_by_name.get(n)]
        if not statuses:
            return "❌"
        if all(s == CheckStatus.PASS for s in statuses):
            return "✅"
        if any(s == CheckStatus.FAIL for s in statuses):
            return "❌"
        return "⚠️"

    return [
        ("Reproducibility", dim_status(["Packaging", "Tests", "CI/CD"]), "Packaging, Tests, CI/CD"),
        (
            "Maintainability",
            dim_status(["Structure", "Documentation", "Readable code"]),
            "Structure, Documentation, Readable code",
        ),
        (
            "Findability",
            dim_status(["CITATION.cff", "codemeta.json", "Software identifiers"]),
            "CITATION.cff, codemeta.json, Software identifiers",
        ),
        (
            "Trustworthiness",
            dim_status(["Tests", "CI/CD", "Version control", "Security"]),
            "Tests, CI/CD, Version control, Security",
        ),
        ("Reusability", dim_status(["LICENSE", "README", "Documentation"]), "LICENSE, README, Documentation"),
    ]


def _coverage_section(result: ScanResult) -> list[str]:
    """Disclose which RSQKit task pages the scan does and does not evaluate."""
    urls = {c.rsqkit_url for c in result.checks if c.rsqkit_url}
    evaluated, not_evaluated = split_task_pages(urls)
    total = len(evaluated) + len(not_evaluated)
    lines = ["### Non-evaluated Tasks", ""]
    lines.append(
        f"> This scan ran {result.total} checks, covering {len(evaluated)} of the {total} RSQKit task pages. "
        "The following RSQKit tasks are **not** evaluated:"
    )
    lines.append(">")
    for page_id, title in not_evaluated:
        lines.append(f"> - [{title}]({task_page_url(page_id)})")
    lines.append(">")
    lines.append("> See the [complete list of RSQKit tasks](https://everse.software/RSQKit/tasks).")
    lines.append("")
    return lines


def _tier_label(tier: str) -> str:
    labels = {"script": "Script (tier 1)", "tool": "Tool/Library (tier 2)", "infrastructure": "Infrastructure (tier 3)"}
    return labels.get(tier, tier)


def _lifecycle_label(stage: str) -> str:
    labels = {
        "early": "Early",
        "active_dev": "Active dev",
        "maintenance": "Maintenance",
        "published": "Published",
        "unknown": "Unknown (shallow clone)",
    }
    return labels.get(stage, stage)


def _ai_profile_section(profile) -> list[str]:
    """Generate the AI Usage Determination section.

    This is NOT an evaluation. It reads a self-determined profile
    (from ai-intensity.yaml) and presents it neutrally.
    """
    lines: list[str] = []

    if not profile.found:
        lines.append("## 4. AI Usage Determination")
        lines.append("")
        lines.append("**Profile**: Not found")
        lines.append("")
        lines.append("> No AI intensity profile (`ai-intensity.yaml`) found in this repository.")
        lines.append(">")
        lines.append("> The RSQKit AI spectrum is a **self-assessment framework** — it cannot be")
        lines.append("> determined by scanning repository files. To determine your AI intensity,")
        lines.append("> run the **AI Intensity Q&A skill**.")
        lines.append(">")
        lines.append("> See: https://everse.software/RSQKit/spectrum_of_intensity_of_ai_usage")
        lines.append("")
        return lines

    lines.append("## 4. AI Usage Determination")
    lines.append("")
    lines.append("**Profile**: Found — `ai-intensity.yaml` present")
    lines.append("")

    if (
        profile.current is not None
        or profile.desired is not None
        or profile.authorized is not None
        or profile.sustainable is not None
    ):
        lines.append("**Self-determined intensity levels** (RSQKit spectrum 0-10):")
        lines.append("")
        lines.append("| Dimension | Level | User's notes |")
        lines.append("|---|---|---|")
        lines.append(
            f"| Current usage | {profile.current if profile.current is not None else '—'} / 10 | {profile.current_usage or '—'} |"
        )
        lines.append(
            f"| Desired | {profile.desired if profile.desired is not None else '—'} / 10 | {profile.desired_intensity or '—'} |"
        )
        lines.append(
            f"| Authorized | {profile.authorized if profile.authorized is not None else '—'} / 10 | {profile.authorized_intensity or '—'} |"
        )
        lines.append(
            f"| Sustainable | {profile.sustainable if profile.sustainable is not None else '—'} / 10 | {profile.review_capacity or '—'} |"
        )
        lines.append("")

    lines.append('> **RSQKit**: "It is not a maturity scale. Higher intensity does not mean better')
    lines.append('> practice. It does not mean higher skill. It does not mean better quality."')
    lines.append(
        "> — [Spectrum of Intensity of AI Usage](https://everse.software/RSQKit/spectrum_of_intensity_of_ai_usage)"
    )
    lines.append("")

    if profile.determined_by:
        lines.append(f"*Determined by*: {profile.determined_by}" + (f" on {profile.date}" if profile.date else ""))
        lines.append("")

    lines.append("**RSQKit considerations** (questions for the user, not tool recommendations):")
    lines.append("- Where does your project sit? Where should it sit?")
    lines.append("- Where do you sit? Where do you want to be? Where should you be?")
    lines.append("- Move up when greater intensity solves a real problem.")
    lines.append("- Move down when a simpler practice provides the same benefit.")
    lines.append("- Source: https://everse.software/RSQKit/ai_intensity_considerations")
    lines.append("")

    return lines


def generate_markdown(result: ScanResult) -> str:
    """Generate a Markdown report from scan results."""
    lines: list[str] = []

    # Header
    lines.append("# EVERSE Scan Report")
    lines.append("")
    lines.append("- **Repository**: " + result.repo_name)
    lines.append("- **Date**: " + result.date)
    langs = ", ".join(result.languages) if result.languages else "Unknown"
    lines.append(f"- **Language(s) detected**: {langs}")
    lines.append(f"- **Software tier**: {_tier_label(result.tier)}")
    lines.append(f"- **Lifecycle stage**: {_lifecycle_label(result.lifecycle)}")
    lines.append(f"- **AI Intensity Profile**: {'Found' if result.ai_intensity_profile.found else 'Not found'}")
    if result.funder:
        lines.append(f"- **Funder**: {result.funder_label} (confidence: {result.funder_confidence})")
    lines.append("")
    if result.shallow_clone:
        lines.append(f"> ⚠️ {SHALLOW_NOTE}.")
        lines.append("")
    lines.append("---")
    lines.append("")

    # 1. Executive summary
    lines.append("## 1. Executive Summary")
    lines.append("")

    strong = [c for c in result.checks if c.status == CheckStatus.PASS]
    weak = [c for c in result.checks if c.status in (CheckStatus.WARN, CheckStatus.FAIL)]

    lines.append("### Strengths")
    if strong:
        for c in strong:
            lines.append(f"- **{c.name}**: {c.message}")
    else:
        lines.append("- No checks passed")
    lines.append("")

    lines.append("### Weaknesses")
    if weak:
        for c in weak:
            lines.append(f"- **{c.name}**: {c.message}")
    else:
        lines.append("- No weaknesses detected")
    lines.append("")

    # Conformity table
    lines.append("### Overall Compliance")
    lines.append("")
    lines.append("| Check | Status |")
    lines.append("|-------|--------|")
    for c in result.checks:
        lines.append(f"| {c.name} | {STATUS_ICONS[c.status]} |")
    lines.append("")

    # Quality dimensions
    lines.append("### Quality Dimensions (RSQKit mapping)")
    lines.append("")
    lines.append("> Source: https://everse.software/RSQKit/all_indicators")
    lines.append("")
    lines.append("| Dimension | Score | Checks involved |")
    lines.append("|---|---|---|")
    for dim_name, score, checks_list in _quality_dimensions(result):
        lines.append(f"| {dim_name} | {score} | {checks_list} |")
    lines.append("")

    # Tier
    lines.append("### Detected Software Tier")
    lines.append(f"**Tier**: {_tier_label(result.tier)}")
    lines.append(f"**Justification**: {result.tier_justification}")
    if result.tier_checks_adjusted:
        lines.append(f"**Adjusted checks**: {', '.join(result.tier_checks_adjusted)}")
    lines.append("")

    # Lifecycle
    lines.append("### Detected Lifecycle Stage")
    lines.append(f"**Stage**: {_lifecycle_label(result.lifecycle)}")
    lines.append(f"**Justification**: {result.lifecycle_justification}")
    lines.append("")

    # Disclosure
    lines.extend(_coverage_section(result))
    lines.append("---")
    lines.append("")

    # 2. Action plan
    lines.append("## 2. Prioritized Action Plan")
    lines.append("")
    lines.append("> Prioritization by effort × impact. Impact factors in risk, tier, lifecycle, and target role.")
    lines.append("")

    prioritized = prioritize_checks(result.checks, result.tier, result.lifecycle)
    sections = [
        (CRITICAL_FIX, "Critical Risks (address first)", "- No critical risks detected"),
        (QUICK_WIN, "Quick Wins (low effort, high impact)", "- No quick wins identified"),
        (STANDARD, "Medium Term (moderate impact)", "- Nothing to report"),
        (LONG_TERM, "Long Term (high effort)", "- Nothing to report"),
        (LOW_PRIORITY, "Low Priority / Optional", "- Nothing to report"),
    ]
    for quadrant, title, empty in sections:
        items = [(c, p) for c, q, p in prioritized if q == quadrant]
        lines.append(f"### {title}")
        if not items:
            lines.append(empty)
        for c, p in items:
            rec = c.recommendations[0] if c.recommendations else c.message
            icon = "🔴 " if quadrant == CRITICAL_FIX else ""
            ref = f" (cf. {c.rsqkit_url})" if c.rsqkit_url else ""
            lines.append(
                f"1. {icon}**{c.name}**: {rec}{ref} — effort: {EFFORT_LABELS[p.effort].lower()}, "
                f"impact: {IMPACT_LABELS[p.impact].lower()}"
            )
        lines.append("")
    lines.append("---")
    lines.append("")

    # Funder compliance section (if funder detected)
    if result.funder:
        from everse_scan.context.funder import FunderResult
        from everse_scan.reporters.funder import generate_funder_section

        funder_result = FunderResult(
            funder=result.funder,
            funder_label=result.funder_label,
            grant_ids=result.funder_grant_ids,
            detection_sources=[],
            confidence=result.funder_confidence,
        )
        lines.append(generate_funder_section(result, funder_result))
        lines.append("---")
        lines.append("")

    # 3. Technical details
    lines.append("## 3. Technical Details by Task")
    lines.append("")
    for i, c in enumerate(result.checks, 1):
        lines.append(f"### 3.{i} {c.name}")
        lines.append(f"**Status**: {STATUS_ICONS[c.status]}")
        if c.rsqkit_url:
            lines.append(f"**RSQKit**: {c.rsqkit_url}")
        lines.append("")
        lines.append("**Findings**:")
        for d in c.details:
            lines.append(f"- {d}")
        lines.append("")
        if c.recommendations:
            lines.append("**Recommendations**:")
            for r in c.recommendations:
                lines.append(f"- {r}")
            lines.append("")
        lines.append("---")
        lines.append("")

    # 4. AI Usage Determination
    lines.extend(_ai_profile_section(result.ai_intensity_profile))

    return "\n".join(lines)
