"""Three-tier model detection (script / tool / infrastructure)."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

TIER_SCRIPT = "script"
TIER_TOOL = "tool"
TIER_INFRA = "infrastructure"

PACKAGING_FILES = {
    "pyproject.toml",
    "setup.py",
    "package.json",
    "Cargo.toml",
    "DESCRIPTION",
    "Project.toml",
    "CMakeLists.txt",
}

CI_PATHS = [
    ".github/workflows",
    ".gitlab-ci.yml",
    "Jenkinsfile",
    ".circleci/config.yml",
    ".travis.yml",
    "azure-pipelines.yml",
]


@dataclass
class TierResult:
    tier: str
    justification: str
    checks_adjusted: list[str]

    @property
    def is_script(self) -> bool:
        return self.tier == TIER_SCRIPT

    @property
    def is_tool(self) -> bool:
        return self.tier == TIER_TOOL

    @property
    def is_infrastructure(self) -> bool:
        return self.tier == TIER_INFRA


def _count_source_files(path: Path) -> int:
    source_exts = {
        ".py",
        ".js",
        ".ts",
        ".jsx",
        ".tsx",
        ".R",
        ".r",
        ".jl",
        ".c",
        ".cpp",
        ".cc",
        ".h",
        ".hpp",
        ".rs",
        ".go",
        ".java",
        ".rb",
        ".cs",
        ".fs",
        ".kt",
        ".swift",
    }
    ignore_dirs = {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        "dist",
        "build",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        # Generated/build/IDE output that would skew source-file counts
        "doxygen",
        "cmake-build-debug",
        "cmake-build-release",
        ".idea",
    }
    count = 0
    for root, dirs, files in os.walk(path):
        if any(p in ignore_dirs for p in Path(root).parts):
            dirs.clear()
            continue
        for f in files:
            if Path(f).suffix in source_exts:
                count += 1
    return count


def _has_packaging(path: Path) -> bool:
    return any((path / f).exists() for f in PACKAGING_FILES)


def _has_tests(path: Path) -> bool:
    from everse_scan.checks.tests import _find_test_files

    if (path / "tests").is_dir() or (path / "test").is_dir():
        return True
    # Test files anywhere in the tree (e.g. Django apps keep tests inside the package)
    return bool(_find_test_files(path))


def _count_git_authors(path: Path) -> int:
    try:
        result = subprocess.run(
            ["git", "log", "--format=%aN"],
            check=False,
            cwd=str(path),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        authors = {line.strip() for line in result.stdout.splitlines() if line.strip()}
        return len(authors)
    except (subprocess.SubprocessError, OSError):
        return 0


def _has_releases(path: Path) -> int:
    try:
        result = subprocess.run(
            ["git", "tag"],
            check=False,
            cwd=str(path),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        return len([t for t in result.stdout.splitlines() if t.strip()])
    except (subprocess.SubprocessError, OSError):
        return 0


def _has_ci(path: Path) -> bool:
    for ci_path in CI_PATHS:
        if (path / ci_path).exists() or (path / ci_path).is_dir():
            return True
    return False


def _has_docker(path: Path) -> bool:
    return (path / "Dockerfile").exists() or (path / "docker-compose.yml").exists()


def _has_extensive_docs(path: Path) -> bool:
    # Real projects use docs/, doc/, documentation/ or documentations/
    docs = next((path / n for n in ("docs", "doc", "documentation", "documentations") if (path / n).is_dir()), None)
    if docs is None:
        return False
    md_files = list(docs.rglob("*.md")) + list(docs.rglob("*.rst"))
    return len(md_files) >= 3


# Community/release signals for tier 3: a handful of contributors or tags is
# common for any small tool, so the bar is set at an established community.
INFRA_MIN_CONTRIBUTORS = 20
INFRA_MIN_RELEASES = 10

# Above this many source files a project is never classified as a script
SCRIPT_MAX_SOURCE_FILES = 30


def detect_tier(repo_path: str) -> TierResult:
    """Detect the software tier (script / tool / infrastructure).

    History-based signals (contributors, releases) are only used when the full
    git history is available: a shallow clone or a plain directory would
    otherwise look like a single-author project with no releases.
    """
    from everse_scan.context.git_history import history_available, is_shallow

    path = Path(repo_path)

    source_count = _count_source_files(path)
    has_packaging = _has_packaging(path)
    has_tests = _has_tests(path)
    has_ci = _has_ci(path)
    has_docker = _has_docker(path)
    has_docs = _has_extensive_docs(path)
    history = history_available(path)
    author_count = _count_git_authors(path) if history else 0
    release_count = _has_releases(path) if history else 0

    history_note = ""
    if not history:
        history_note = (
            "; git history unavailable (shallow clone), contributors/releases not used"
            if is_shallow(path)
            else "; no git history, contributors/releases not used"
        )

    # Tier 3: Infrastructure
    infra = {
        "CI + Docker": has_ci and has_docker,
        "extensive docs + CI": has_docs and has_ci,
        f"{author_count} contributors": history and author_count > INFRA_MIN_CONTRIBUTORS,
        f"{release_count} releases": history and release_count > INFRA_MIN_RELEASES,
        "packaging + CI + Docker": has_packaging and has_ci and has_docker,
    }
    infra_hits = [k for k, v in infra.items() if v]
    if len(infra_hits) >= 3:
        return TierResult(
            tier=TIER_INFRA,
            justification=f"{len(infra_hits)}/5 infrastructure signals: {', '.join(infra_hits)}" + history_note,
            checks_adjusted=[],
        )

    # Tier 1: Script
    script = {
        f"few source files ({source_count})": source_count < 10,
        "no packaging": not has_packaging,
        "no tests": not has_tests,
    }
    if history:
        script[f"{author_count} author(s)"] = author_count <= 1
        script["no releases"] = release_count == 0
    script_hits = [k for k, v in script.items() if v]
    # With history: 4 of 5 signals; without: all 3 file-based signals are required
    needed = 4 if history else 3
    if source_count < SCRIPT_MAX_SOURCE_FILES and len(script_hits) >= needed:
        return TierResult(
            tier=TIER_SCRIPT,
            justification=f"{len(script_hits)}/{len(script)} script signals: {', '.join(script_hits)}" + history_note,
            checks_adjusted=["codemeta.json", "CI/CD", "packaging", "containers"],
        )

    # Tier 2: Tool / Library
    parts = [
        f"source files={source_count}",
        f"packaging={'yes' if has_packaging else 'no'}",
        f"tests={'yes' if has_tests else 'no'}",
        f"CI={'yes' if has_ci else 'no'}",
    ]
    if history:
        parts.append(f"{author_count} author(s)")
    return TierResult(
        tier=TIER_TOOL,
        justification=", ".join(parts) + history_note,
        checks_adjusted=[],
    )
