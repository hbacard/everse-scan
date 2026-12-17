"""Check: Readable code (formatting conventions)."""

from __future__ import annotations

from pathlib import Path

from everse_scan.checks.tooling import FORMATTERS, RECOMMENDED, detect_tools
from everse_scan.models import CheckResult, CheckStatus

EDITORCONFIG = ".editorconfig"


def check_readable_code(repo_path: str, language: str | None = None) -> CheckResult:
    path = Path(repo_path)

    found_formatters = [t for t in detect_tools(path) if t in FORMATTERS]
    has_editorconfig = (path / EDITORCONFIG).exists()

    details = [
        f"Formatters configured: {', '.join(found_formatters) if found_formatters else 'none'}",
        f".editorconfig: {'yes' if has_editorconfig else 'no'}",
    ]

    score = sum([len(found_formatters) > 0, has_editorconfig])

    recs = []
    if not found_formatters:
        _, tool_rec = RECOMMENDED.get(language or "", ("", "a code formatter"))
        recs.append(f"Configure {tool_rec}")
    if not has_editorconfig:
        recs.append("Add an .editorconfig for consistent editor settings")

    configured = []
    if found_formatters:
        configured.append(", ".join(found_formatters))
    if has_editorconfig:
        configured.append(".editorconfig")

    if score >= 2:
        status = CheckStatus.PASS
        msg = f"Code formatting configured ({'; '.join(configured)})"
    elif score >= 1:
        status = CheckStatus.WARN
        msg = f"Partial formatting config ({'; '.join(configured)})"
    else:
        status = CheckStatus.WARN
        msg = "No code formatting configuration found"

    return CheckResult(
        name="Readable code",
        status=status,
        message=msg,
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/writing_readable_code",
        category="quality",
    )
