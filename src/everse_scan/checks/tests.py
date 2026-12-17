"""Check: Test presence and framework."""

from __future__ import annotations

import os
import re
from pathlib import Path

from everse_scan.models import CheckResult, CheckStatus

# Source files that count as tests when they live under a test/ or tests/ directory
NATIVE_TEST_EXTS = {".c", ".cc", ".cpp", ".cxx", ".c++", ".m", ".mm", ".tcl", ".test", ".bats", ".t", ".f90"}


def _find_test_files(path: Path) -> list[str]:
    test_patterns = [
        "test_*.py",
        "*_test.py",
        "tests.py",
        "test-*.R",
        "*.test.js",
        "*.spec.js",
        "test_*.cpp",
        "test_*.c",
        "test_*.cc",
        "test-*.c",
        "*_test.cpp",
        "*-test.cc",
        "*-test.cpp",
        "*_unittest.cc",
        "*_unittest.cpp",
        "*_tests.cpp",
        "*_test.cxx",
        "*_test.cc",
        "*.test.ts",
        "*.spec.ts",
        "*.test.tsx",
        "*.spec.tsx",
        "*.test.mjs",
        "*_test.go",
        "*Tests.cs",
        "*Test.cs",
        "*_spec.rb",
        "*_test.rb",
        "*Test.java",
        "*Tests.java",
        "test_*.jl",
    ]
    results: list[str] = []
    ignore_dirs = {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        "dist",
        "build",
        # Generated/build/IDE output that would skew test-file detection
        "doxygen",
        "cmake-build-debug",
        "cmake-build-release",
        ".idea",
    }
    for root, dirs, files in os.walk(path):
        if any(p in ignore_dirs for p in Path(root).parts):
            dirs.clear()
            continue
        in_tests_dir = any(p in ("tests", "test") for p in Path(root).relative_to(path).parts)
        for f in files:
            if any(Path(f).match(pattern) for pattern in test_patterns):
                results.append(str(Path(root) / f))
            elif in_tests_dir and Path(f).suffix in NATIVE_TEST_EXTS:
                # C/C++ and script-based suites have no naming convention: sources under test(s)/ are tests
                results.append(str(Path(root) / f))
            elif f.endswith(".rs") and (in_tests_dir or _has_inline_rust_tests(Path(root) / f)):
                # Rust: integration tests in tests/, unit tests inline in #[cfg(test)] modules
                results.append(str(Path(root) / f))
    return results


def _has_inline_rust_tests(f: Path) -> bool:
    try:
        content = f.read_text(errors="ignore")
    except OSError:
        return False
    return "#[cfg(test)]" in content or "#[test]" in content


def _read(path: Path, limit: int = 200_000) -> str:
    try:
        return path.read_text(errors="ignore")[:limit].lower()
    except OSError:
        return ""


def _python_runner_texts(path: Path) -> str:
    """Concatenate files that usually declare how Python tests are run."""
    names = [
        "pyproject.toml",
        "setup.cfg",
        "tox.ini",
        "pytest.ini",
        "noxfile.py",
        "Makefile",
        "setup.py",
    ]
    texts = [_read(path / n) for n in names]
    texts += [_read(p) for p in sorted(path.glob("requirements*.txt")) + sorted(path.glob("requirements*.in"))]
    for ci_dir in (path / ".github" / "workflows",):
        if ci_dir.is_dir():
            texts += [_read(p) for p in sorted(ci_dir.glob("*.y*ml"))]
    for ci_file in (".gitlab-ci.yml", ".travis.yml", "azure-pipelines.yml", ".circleci/config.yml"):
        texts.append(_read(path / ci_file))
    return "\n".join(texts)


def _detect_python_framework(path: Path, test_files: list[str]) -> str | None:
    runner_text = _python_runner_texts(path)
    samples = "\n".join(_read(Path(f), 20_000) for f in test_files[:30])

    if "pytest-django" in runner_text:
        return "pytest (pytest-django)"
    # Django: test runner invoked through manage.py, tests based on django.test
    if (path / "manage.py").exists() and (
        "manage.py test" in runner_text or "django.test" in samples or "django-admin test" in runner_text
    ):
        return "Django test runner"
    if (
        "pytest" in runner_text
        or (path / "conftest.py").exists()
        or (path / "pytest.ini").exists()
        or "import pytest" in samples
    ):
        return "pytest"
    if "nose2" in runner_text:
        return "nose2"
    if "unittest" in runner_text or "import unittest" in samples or "from unittest" in samples:
        return "unittest"
    if "django.test" in samples:
        return "Django test runner"
    return None


def _detect_dotnet_framework(path: Path) -> str | None:
    projects = [p for p in path.rglob("*.?sproj") if ".git" not in p.parts][:200]
    text = "\n".join(_read(p, 50_000) for p in projects) + _read(path / "Directory.Packages.props")
    for name, label in (("xunit", "xUnit"), ("nunit", "NUnit"), ("mstest", "MSTest"), ("tunit", "TUnit")):
        if name in text:
            return label
    return None


def _detect_test_framework(path: Path, language: str | None, test_files: list[str] | None = None) -> str | None:
    if language == "Python" or language is None:
        fw = _detect_python_framework(path, test_files or [])
        if fw:
            return fw

    has_go_tests = (path / "go.mod").exists() or any(f.endswith("_test.go") for f in test_files or [])
    if language in ("Go", None) and has_go_tests:
        gomod = _read(path / "go.mod")
        return "go test (testify)" if "stretchr/testify" in gomod else "go test"

    if language in ("Rust", None) and (path / "Cargo.toml").exists():
        return "cargo test"

    if language in ("Java", "Kotlin") or (language is None and ((path / "pom.xml").exists())):
        from everse_scan.checks.jvm import test_framework

        fw = test_framework(path)
        if fw:
            return fw

    if language in ("C#", "F#"):
        fw = _detect_dotnet_framework(path)
        if fw:
            return fw

    if language == "JavaScript/TypeScript":
        pkg = path / "package.json"
        if pkg.exists():
            content = pkg.read_text(errors="ignore").lower()
            for fw, needle in (
                ("vitest", '"vitest"'),
                ("jest", '"jest"'),
                ("mocha", '"mocha"'),
                ("playwright", '"@playwright/test"'),
                ("ava", '"ava"'),
                ("node:test", "node --test"),
            ):
                if needle in content:
                    return fw

    if language == "R":
        testthat = path / "tests" / "testthat"
        if testthat.exists():
            return "testthat"

    if language == "Julia":
        runtests = path / "test" / "runtests.jl"
        if runtests.exists():
            return "Test.jl"

    if language == "C/C++" or language is None:
        from everse_scan.checks.native import test_framework
        from everse_scan.checks.tooling import tooling_text

        fw = test_framework(path, test_files or [], tooling_text(path))
        if fw:
            return fw

    return None


def check_tests(repo_path: str, language: str | None = None) -> CheckResult:
    path = Path(repo_path)
    test_files = _find_test_files(path)
    framework = _detect_test_framework(path, language, test_files)

    has_tests_dir = any((path / d).is_dir() for d in ("tests", "test", "GTest", "gtest", "spec", "__tests__"))

    # Check for coverage config
    coverage_tools = []
    if (language == "Python" or language is None) and (
        (path / ".coveragerc").exists() or re.search(r"\bcoverage\b|pytest-cov|--cov", _python_runner_texts(path))
    ):
        coverage_tools.append("coverage/pytest-cov")
    from everse_scan.checks.tooling import tooling_text

    tooling = tooling_text(path)
    for label, pattern in (
        ("nyc/c8", r"\bnyc\b|\bc8\b|--coverage|istanbul"),
        ("go test -cover", r"-cover(profile|pkg|mode)?\b"),
        ("tarpaulin/llvm-cov", r"tarpaulin|llvm-cov|grcov"),
        ("coverlet", r"coverlet|XPlat Code Coverage"),
        ("JaCoCo/Kover", r"jacoco|kover"),
    ):
        if label == "nyc/c8" and language != "JavaScript/TypeScript":
            continue
        if label == "go test -cover" and language != "Go":
            continue
        if re.search(pattern, tooling) and label not in coverage_tools:
            coverage_tools.append(label)

    details = [
        f"Test files found: {len(test_files)}",
        f"Test framework: {framework or 'not detected'}",
        f"Tests directory: {'yes' if has_tests_dir else 'no'}",
        f"Coverage tool: {', '.join(coverage_tools) if coverage_tools else 'none'}",
    ]

    if test_files and framework:
        status = CheckStatus.PASS
        msg = f"Tests found ({len(test_files)} files, framework: {framework})"
    elif test_files:
        status = CheckStatus.WARN
        msg = f"Test files found ({len(test_files)}) but no framework detected"
    else:
        status = CheckStatus.FAIL
        msg = "No test files found"

    recs = []
    if not test_files:
        fw_rec = {
            "Python": "pytest",
            "JavaScript/TypeScript": "jest",
            "R": "testthat",
            "Julia": "Test.jl",
            "C/C++": "Google Test / CTest",
            "Go": "go test (*_test.go files)",
            "Rust": "cargo test (#[cfg(test)] modules and tests/)",
            "C#": "xUnit or NUnit",
            "Java": "JUnit 5 (src/test/java)",
        }
        rec_fw = fw_rec.get(language or "", "a testing framework")
        recs.append(f"Create a tests/ directory with {rec_fw}")
    elif not framework:
        recs.append(
            "Declare how tests are run (e.g. pytest configuration, tox.ini, or a CI step) so the framework is explicit"
        )
    if not coverage_tools:
        cov_rec = {
            "Python": "pytest-cov",
            "JavaScript/TypeScript": "c8 or the test runner's --coverage",
            "Go": "go test -coverprofile",
            "Rust": "cargo-llvm-cov or tarpaulin",
            "C#": "coverlet",
            "Java": "JaCoCo",
        }.get(language or "", "a coverage tool")
        recs.append(f"Add coverage measurement ({cov_rec})")

    return CheckResult(
        name="Tests",
        status=status,
        message=msg,
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/testing_software",
        category="quality",
    )
