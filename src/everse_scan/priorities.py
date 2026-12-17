"""2D prioritization model: effort x impact for each check."""

from __future__ import annotations

from dataclasses import dataclass

from everse_scan.models import CheckResult, CheckStatus


# Effort levels: 1 (low) -> 3 (high)
# Impact levels: 1 (low) -> 4 (critical)
@dataclass(frozen=True)
class Priority:
    effort: int  # 1=low, 2=medium, 3=high
    impact: int  # 1=low, 2=medium, 3=high, 4=critical
    category: str = ""  # fair, engineering, security, documentation


# Base priorities per check name (when the check is failing/warning)
_CHECK_PRIORITIES: dict[str, Priority] = {
    "README": Priority(effort=1, impact=3, category="documentation"),
    "LICENSE": Priority(effort=1, impact=3, category="fair"),
    "CITATION.cff": Priority(effort=1, impact=3, category="fair"),
    "codemeta.json": Priority(effort=2, impact=3, category="fair"),
    "Structure": Priority(effort=2, impact=2, category="engineering"),
    "Version control": Priority(effort=1, impact=3, category="engineering"),
    "Tests": Priority(effort=3, impact=3, category="engineering"),
    "Documentation": Priority(effort=2, impact=2, category="documentation"),
    "CI/CD": Priority(effort=2, impact=3, category="engineering"),
    "Packaging": Priority(effort=2, impact=2, category="engineering"),
    "Static analysis": Priority(effort=1, impact=2, category="engineering"),
    "Security": Priority(effort=2, impact=4, category="security"),
    "Reproducible environments": Priority(effort=2, impact=3, category="engineering"),
    "Code review": Priority(effort=2, impact=2, category="engineering"),
    "Software identifiers": Priority(effort=1, impact=2, category="fair"),
    "Releasing": Priority(effort=2, impact=2, category="engineering"),
    "Readable code": Priority(effort=1, impact=1, category="engineering"),
    # Extended checks
    "Authorship": Priority(effort=1, impact=2, category="fair"),
    "ORCID": Priority(effort=1, impact=1, category="fair"),
    "Dependency management": Priority(effort=1, impact=2, category="engineering"),
    "Containerization": Priority(effort=2, impact=2, category="engineering"),
    "Computational workflows": Priority(effort=3, impact=1, category="engineering"),
    "API documentation": Priority(effort=2, impact=2, category="documentation"),
    "Changelog": Priority(effort=1, impact=2, category="documentation"),
    "Contribution guidelines": Priority(effort=1, impact=2, category="documentation"),
    "Code of conduct": Priority(effort=1, impact=1, category="documentation"),
    "Issue templates": Priority(effort=1, impact=1, category="documentation"),
    "Secret management": Priority(effort=1, impact=2, category="security"),
    "Data management plan": Priority(effort=2, impact=1, category="documentation"),
    "Reproducibility checklist": Priority(effort=2, impact=2, category="engineering"),
    "Archiving": Priority(effort=1, impact=2, category="fair"),
    "Future proofing": Priority(effort=2, impact=2, category="engineering"),
    "Software sustainability plan": Priority(effort=2, impact=1, category="documentation"),
    "Environmental sustainability": Priority(effort=2, impact=1, category="engineering"),
    "Software peer review": Priority(effort=3, impact=1, category="fair"),
    "Software quality model": Priority(effort=2, impact=1, category="engineering"),
}

EFFORT_LABELS = {1: "Low", 2: "Medium", 3: "High"}
IMPACT_LABELS = {1: "Low", 2: "Medium", 3: "High", 4: "Critical"}

# Priority quadrants
QUICK_WIN = "quick_win"  # low effort, high+ impact
CRITICAL_FIX = "critical"  # any effort, critical impact
STANDARD = "standard"  # medium effort, medium impact
LONG_TERM = "long_term"  # high effort, any impact
LOW_PRIORITY = "low_priority"  # low impact


def get_priority(check_name: str) -> Priority:
    return _CHECK_PRIORITIES.get(check_name, Priority(effort=2, impact=2))


def adjusted_priority(check: CheckResult, tier: str = "", lifecycle: str = "", role: str = "") -> Priority:
    """Return the effort/impact of a failing or warning check after context adjustments.

    Factors:
    - Base effort x impact from the priority table
    - Critical impact is reserved for failures: a warning is capped at "high"
      (e.g. a missing SECURITY.md is not a critical risk, a leaked token is)
    - Tier adjustment: tier 1 (script) reduces engineering impact
    - Lifecycle adjustment: early stage boosts fair/documentation, published boosts engineering
    - Role adjustment: researcher boosts fair, rse boosts engineering
    Context adjustments never promote a check to critical.
    """
    base = get_priority(check.name)
    impact = base.impact
    if check.status != CheckStatus.FAIL:
        impact = min(impact, 3)
    ceiling = 4 if impact >= 4 else 3

    if tier == "script" and base.category == "engineering":
        impact = max(1, impact - 1)
    if lifecycle == "early" and base.category in ("fair", "documentation"):
        impact = min(ceiling, impact + 1)
    if lifecycle == "published" and base.category == "engineering":
        impact = min(ceiling, impact + 1)
    if role == "researcher" and base.category == "fair":
        impact = min(ceiling, impact + 1)
    if role == "rse" and base.category == "engineering":
        impact = min(ceiling, impact + 1)
    return Priority(effort=base.effort, impact=impact, category=base.category)


def _quadrant(p: Priority) -> str:
    if p.impact >= 4:
        return CRITICAL_FIX
    if p.effort <= 1 and p.impact >= 3:
        return QUICK_WIN
    if p.impact <= 1:
        return LOW_PRIORITY
    if p.effort >= 3:
        return LONG_TERM
    return STANDARD


def classify(check: CheckResult, tier: str = "", lifecycle: str = "", role: str = "") -> str:
    """Classify a failing/warning check into a priority quadrant."""
    if check.status not in (CheckStatus.WARN, CheckStatus.FAIL):
        return ""
    return _quadrant(adjusted_priority(check, tier, lifecycle, role))


def prioritize_checks(
    checks: list[CheckResult],
    tier: str = "",
    lifecycle: str = "",
    role: str = "",
) -> list[tuple[CheckResult, str, Priority]]:
    """Return failing/warning checks sorted by priority (impact desc, effort asc, failures first)."""
    prioritized: list[tuple[CheckResult, str, Priority]] = []
    for check in checks:
        if check.status not in (CheckStatus.WARN, CheckStatus.FAIL):
            continue
        p = adjusted_priority(check, tier, lifecycle, role)
        prioritized.append((check, _quadrant(p), p))

    prioritized.sort(key=lambda x: (-x[2].impact, x[2].effort, x[0].status != CheckStatus.FAIL))
    return prioritized


def priority_label(quadrant: str) -> str:
    labels = {
        QUICK_WIN: "Quick win",
        CRITICAL_FIX: "Critical",
        STANDARD: "Standard",
        LONG_TERM: "Long term",
        LOW_PRIORITY: "Low priority",
    }
    return labels.get(quadrant, quadrant)
