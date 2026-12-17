"""Check: Project structure quality."""

from __future__ import annotations

import re
from pathlib import Path

from everse_scan.models import CheckResult, CheckStatus

IGNORE_DIRS = {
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
    ".eggs",
    # Generated/build/IDE output that would skew structure listing
    "cmake-build-debug",
    "cmake-build-release",
    ".idea",
}

# Standard dirs across ecosystems (GitHub/Python + GitLab/C++ CMake layouts)
EXPECTED_DIRS = {
    "src",
    "source",
    "tests",
    "test",
    "docs",
    "doc",
    "documentation",
    "documentations",
    "examples",
    "example",
    "GTest",
    "gtest",
}


def _list_top_dirs(path: Path) -> set[str]:
    return {f.name for f in path.iterdir() if f.is_dir() and f.name not in IGNORE_DIRS}


SOURCE_DIR_NAMES = {
    "src",
    "source",
    "lib",
    "libs",
    "include",
    "crates",
    "packages",
    "pkg",
    "cmd",
    "internal",
    "modules",
    "app",
    "apps",
}
TEST_DIR_NAMES = {"tests", "test", "testing", "spec", "specs", "__tests__", "testsuite", "GTest", "gtest"}
DOC_DIR_NAMES = {"docs", "doc", "documentation", "documentations", "book", "manual", "website"}
_TEST_DIR_RE = re.compile(r"(^|[-_])(tests?|testing|testlib)($|[-_])", re.IGNORECASE)
_MANIFESTS = (
    "Cargo.toml",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "package.json",
    "pyproject.toml",
    "setup.py",
    "CMakeLists.txt",
    "meson.build",
    "BUILD.bazel",
    "BUILD",
    "__init__.py",
    "go.mod",
)
_SOURCE_EXTS = {
    ".py",
    ".js",
    ".ts",
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hpp",
    ".rs",
    ".go",
    ".java",
    ".kt",
    ".cs",
    ".jl",
    ".R",
    ".r",
    ".f90",
    ".rb",
    ".swift",
    ".scala",
}


def _has_src_layout(path: Path) -> bool:
    src = path / "src"
    if not src.is_dir():
        return False
    return any(p.is_dir() for p in src.iterdir())


def _source_dirs(path: Path, top_dirs: set[str]) -> list[str]:
    """Top-level directories that hold code: conventional names, packages/modules, or code-only folders."""
    found = sorted(top_dirs & SOURCE_DIR_NAMES)
    for d in sorted(top_dirs - SOURCE_DIR_NAMES - TEST_DIR_NAMES - DOC_DIR_NAMES):
        if d.startswith(".") or _TEST_DIR_RE.search(d) or d in ("examples", "example", "benches", "scripts", "ci"):
            continue
        sub = path / d
        # a module/crate/package with its own manifest, or a Maven/Gradle module layout
        if any((sub / m).exists() for m in _MANIFESTS) or (sub / "src" / "main").is_dir():
            found.append(d)
            continue
        # a folder mostly made of source files (e.g. ImageJ's ij/, abseil's absl/)
        try:
            entries = list(sub.iterdir())
        except OSError:
            continue
        files = [f for f in entries if f.is_file()]
        subdirs_with_code = sum(
            1 for e in entries if e.is_dir() and any(f.suffix in _SOURCE_EXTS for f in list(e.iterdir())[:50])
        )
        if (len(files) >= 3 and sum(f.suffix in _SOURCE_EXTS for f in files) >= len(files) * 0.5) or (
            subdirs_with_code >= 3
        ):
            found.append(d)
    return found


def _root_is_idiomatic_source(path: Path) -> bool:
    """Go modules keep package code at the module root by convention."""
    return (path / "go.mod").exists() and any(path.glob("*.go"))


def _test_locations(path: Path, top_dirs: set[str]) -> list[str]:
    found = sorted(d for d in top_dirs if d in TEST_DIR_NAMES or _TEST_DIR_RE.search(d))
    if (path / "src" / "test").is_dir():
        found.append("src/test")
    found += sorted(f"{d}/src/test" for d in top_dirs if (path / d / "src" / "test").is_dir())
    return found


def check_structure(repo_path: str) -> CheckResult:
    from everse_scan.checks.tests import _find_test_files

    path = Path(repo_path)
    top_dirs = _list_top_dirs(path)

    source_dirs = _source_dirs(path, top_dirs)
    idiomatic_root = _root_is_idiomatic_source(path)
    test_dirs = _test_locations(path, top_dirs)
    doc_dirs = sorted(top_dirs & DOC_DIR_NAMES)

    has_src = bool(source_dirs) or idiomatic_root
    has_tests = bool(test_dirs)
    colocated = False
    if not has_tests:
        # Go (*_test.go), Rust (#[cfg(test)]) and some C++ projects keep tests next to the code they test
        colocated = len(_find_test_files(path)) > 0
        has_tests = colocated
    has_docs = bool(doc_dirs)

    src_label = ", ".join(source_dirs) if source_dirs else ("module root (Go convention)" if idiomatic_root else "no")
    test_label = ", ".join(test_dirs) if test_dirs else ("colocated with sources" if colocated else "no")
    details = [
        f"Top-level directories: {', '.join(sorted(top_dirs))}" if top_dirs else "No directories found",
        f"Source code directories: {src_label}",
        f"Tests: {test_label}",
        f"Documentation directory: {', '.join(doc_dirs) if doc_dirs else 'no'}",
    ]

    score = sum([has_src, has_tests, has_docs])
    present = [n for n, ok in (("source", has_src), ("tests", has_tests), ("docs", has_docs)) if ok]

    if score >= 3:
        status = CheckStatus.PASS
        msg = "Well-structured project (source, tests and docs organised in dedicated locations)"
    elif score >= 1:
        status = CheckStatus.WARN
        msg = f"Partially structured (found: {', '.join(present)})"
    else:
        status = CheckStatus.FAIL
        msg = "Flat structure, no standard directories found"

    recs = []
    if not has_src:
        recs.append("Group source code in a dedicated directory (e.g. src/ or a package directory)")
    if not has_tests:
        recs.append("Create a tests/ directory for test files")
    if not has_docs:
        recs.append("Create a documentation directory (docs/ or documentation/)")

    return CheckResult(
        name="Structure",
        status=status,
        message=msg,
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/structuring_software_projects",
        category="quality",
    )
