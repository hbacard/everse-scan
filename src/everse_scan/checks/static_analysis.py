"""Check: Static analysis tools configuration (linters, formatters)."""

from __future__ import annotations

from pathlib import Path

from everse_scan.checks.tooling import FORMATTERS, LINTERS, RECOMMENDED, detect_tools
from everse_scan.models import CheckResult, CheckStatus


def check_static_analysis(repo_path: str, language: str | None = None) -> CheckResult:
    path = Path(repo_path)
    found_tools = detect_tools(path)

    details = [f"Linting tools configured: {', '.join(found_tools) if found_tools else 'none'}"]
    linter_rec, formatter_rec = RECOMMENDED.get(
        language or "", ("a linter (ruff for Python, eslint for JS, clang-tidy for C++)", "a code formatter")
    )

    if not found_tools:
        return CheckResult(
            name="Static analysis",
            status=CheckStatus.WARN,
            message="No linter or formatter configuration found",
            details=details,
            recommendations=[f"Configure {linter_rec}", f"Add {formatter_rec}"],
            rsqkit_url="https://everse.software/RSQKit/static_analysis",
            category="quality",
        )

    has_linter = any(t in LINTERS for t in found_tools)
    has_formatter = any(t in FORMATTERS for t in found_tools)

    if has_linter and has_formatter:
        status = CheckStatus.PASS
        msg = f"Static analysis tools configured ({', '.join(found_tools)})"
    else:
        status = CheckStatus.WARN
        msg = f"Partial static analysis config ({', '.join(found_tools)})"

    recs = []
    if not has_linter:
        recs.append(f"Configure {linter_rec}")
    if not has_formatter:
        recs.append(f"Add {formatter_rec}")

    return CheckResult(
        name="Static analysis",
        status=status,
        message=msg,
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/static_analysis",
        category="quality",
    )
