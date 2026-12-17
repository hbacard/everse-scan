"""Check: Test presence and framework."""

from __future__ import annotations

import os
import re
from pathlib import Path

from everse_scan.models import CheckResult, CheckStatus


def _find_test_files(path: Path) -> list[str]:
    test_patterns = [
        "test_*.py",
        "*_test.py",
        "tests.py",
        "test-*.R",
        "*.test.js",
        "*.spec.js",
        "test_*.cpp",
        "*_test.cpp",
        "*_test.cxx",
        "*_test.cc",
        "*.test.ts",
        "*.spec.ts",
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
        for f in files:
            for pattern in test_patterns:
                if Path(f).match(pattern):
                    results.append(str(Path(root) / f))
                    break
    return results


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


def _detect_test_framework(path: Path, language: str | None, test_files: list[str] | None = None) -> str | None:
    if language == "Python" or language is None:
        fw = _detect_python_framework(path, test_files or [])
        if fw:
            return fw

    if language == "JavaScript/TypeScript":
        pkg = path / "package.json"
        if pkg.exists():
            content = pkg.read_text(errors="ignore").lower()
            for fw in ["jest", "vitest", "mocha"]:
                if fw in content:
                    return fw

    if language == "R":
        testthat = path / "tests" / "testthat"
        if testthat.exists():
            return "testthat"

    if language == "Julia":
        runtests = path / "test" / "runtests.jl"
        if runtests.exists():
            return "Test.jl"

    if language == "C/C++":
        if (path / "GTest").is_dir() or (path / "gtest").is_dir():
            return "Google Test"
        cmake = path / "CMakeLists.txt"
        if cmake.exists() and "gtest" in cmake.read_text(errors="ignore").lower():
            return "Google Test"
        if cmake.exists() and "enable_testing" in cmake.read_text(errors="ignore").lower():
            return "CTest"

    return None


def check_tests(repo_path: str, language: str | None = None) -> CheckResult:
    path = Path(repo_path)
    test_files = _find_test_files(path)
    framework = _detect_test_framework(path, language, test_files)

    has_tests_dir = (
        (path / "tests").is_dir() or (path / "test").is_dir() or (path / "GTest").is_dir() or (path / "gtest").is_dir()
    )

    # Check for coverage config
    coverage_tools = []
    if (language == "Python" or language is None) and (
        (path / ".coveragerc").exists() or re.search(r"\bcoverage\b|pytest-cov|--cov", _python_runner_texts(path))
    ):
        coverage_tools.append("coverage/pytest-cov")
    if language == "JavaScript/TypeScript":
        pkg = path / "package.json"
        if pkg.exists():
            content = pkg.read_text(errors="ignore").lower()
            if "nyc" in content or "c8" in content:
                coverage_tools.append("nyc/c8")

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
        }
        rec_fw = fw_rec.get(language or "", "a testing framework")
        recs.append(f"Create a tests/ directory with {rec_fw}")
    elif not framework:
        recs.append(
            "Declare how tests are run (e.g. pytest configuration, tox.ini, or a CI step) so the framework is explicit"
        )
    if not coverage_tools:
        recs.append("Add coverage measurement (pytest-cov for Python)")

    return CheckResult(
        name="Tests",
        status=status,
        message=msg,
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/testing_software",
        category="quality",
    )
