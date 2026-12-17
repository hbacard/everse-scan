"""Helpers to know whether git history can be trusted for history-based signals."""

from __future__ import annotations

import subprocess
from pathlib import Path

SHALLOW_NOTE = (
    "Shallow clone: git history is truncated, so commit, author and tag counts are not reliable "
    "(in CI, use a full checkout, e.g. actions/checkout with fetch-depth: 0)"
)


def _git(path: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            check=False,
            cwd=str(path),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        return result.stdout.strip() if result.returncode == 0 else ""
    except (subprocess.SubprocessError, OSError):
        return ""


def is_git_repo(path: Path) -> bool:
    return (path / ".git").exists() and _git(path, "rev-parse", "--is-inside-work-tree") == "true"


def is_shallow(path: Path) -> bool:
    """True if the repository is a shallow clone (e.g. CI checkout with depth 1)."""
    if not (path / ".git").exists():
        return False
    if _git(path, "rev-parse", "--is-shallow-repository") == "true":
        return True
    return (path / ".git" / "shallow").exists()


def history_available(path: Path) -> bool:
    """True if full git history is available for history-based signals."""
    return is_git_repo(path) and not is_shallow(path)
