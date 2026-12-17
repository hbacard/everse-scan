"""Check: CI/CD configuration."""

from __future__ import annotations

import re
from pathlib import Path

from everse_scan.models import CheckResult, CheckStatus

CI_PATHS = {
    ".github/workflows": "GitHub Actions",
    ".gitlab-ci.yml": "GitLab CI",
    "Jenkinsfile": "Jenkins",
    ".circleci/config.yml": "CircleCI",
    ".travis.yml": "Travis CI",
    "azure-pipelines.yml": "Azure Pipelines",
}


# Build commands that run the test suite by default
_IMPLICIT_TEST_RE = re.compile(
    r"\bmvnw?\b(?![^\n]*-DskipTests)|\bgradlew?\b[^\n]*\b(build|check)\b|\bcargo (nextest|build --all-targets)\b"
)


def _runs_tests(content: str) -> bool:
    return "test" in content or "pytest" in content or bool(_IMPLICIT_TEST_RE.search(content))


def _runs_linter(content: str) -> bool:
    """True if CI content runs a linter or format check (any tool known to checks/tooling.py)."""
    from everse_scan.checks.tooling import TOOLS

    if re.search(
        r"\blint\b|lint:|-lint\b|\blint-|pre-commit run|fmt --check|--check-formatting|codespell|typos", content
    ):
        return True
    return any(pattern and re.search(pattern, content, re.IGNORECASE) for _, _, pattern in TOOLS.values())


def _build_bound_linters(path: Path) -> list[str]:
    """JVM linters bound to the build (Maven default goal / plugins, Gradle plugins) run whenever CI builds.

    Returns the linters, only if a CI configuration actually invokes Maven or Gradle.
    """
    from everse_scan.checks.jvm import build_text

    ci = ""
    wf = path / ".github" / "workflows"
    if wf.is_dir():
        ci += "\n".join(f.read_text(errors="ignore") for f in sorted(wf.glob("*.y*ml")))
    for f in (".gitlab-ci.yml", "Jenkinsfile", ".travis.yml", "azure-pipelines.yml"):
        if (path / f).exists():
            ci += (path / f).read_text(errors="ignore")
    if not re.search(r"\bmvnw?\b|\bgradlew?\b|maven|gradle/actions|gradle-build-action", ci):
        return []
    text = build_text(path)
    found = []
    for name, pattern in (
        ("Checkstyle", r"checkstyle"),
        ("SpotBugs", r"spotbugs"),
        ("PMD", r"maven-pmd-plugin|\bpmd\b"),
        ("Error Prone", r"error_prone|errorprone"),
        ("Spotless", r"spotless"),
    ):
        if re.search(pattern, text, re.IGNORECASE):
            found.append(name)
    return found


def _check_workflow_content(path: Path) -> dict[str, bool]:
    has_test_job = False
    has_lint_job = False
    has_matrix = False
    workflows_dir = path / ".github" / "workflows"
    if workflows_dir.is_dir():
        for wf in sorted(workflows_dir.glob("*.yml")) + sorted(workflows_dir.glob("*.yaml")):
            content = wf.read_text(errors="ignore").lower()
            if _runs_tests(content):
                has_test_job = True
            if _runs_linter(content):
                has_lint_job = True
            if "matrix" in content:
                has_matrix = True
    return {"test": has_test_job, "lint": has_lint_job, "matrix": has_matrix}


def _check_gitlab_ci_content(path: Path) -> dict[str, bool]:
    """Analyze .gitlab-ci.yml (jobs + script) for test/lint/matrix, like the GitHub workflows scan."""
    has_test_job = False
    has_lint_job = False
    has_matrix = False
    ci_file = path / ".gitlab-ci.yml"
    if ci_file.exists():
        content = ci_file.read_text(errors="ignore").lower()
        if any(k in content for k in ("test", "pytest", "ctest", "gtest", "unittest")):
            has_test_job = True
        if _runs_linter(content) or "cppcheck" in content:
            has_lint_job = True
        if "matrix" in content or "parallel:" in content:
            has_matrix = True
    return {"test": has_test_job, "lint": has_lint_job, "matrix": has_matrix}


def _has_dependency_bot(path: Path) -> bool:
    """Dependabot on GitHub, Renovate on GitLab (or GitHub)."""
    return (
        (path / ".github" / "dependabot.yml").exists()
        or (path / "renovate.json").exists()
        or (path / ".renovaterc").exists()
        or (path / ".renovaterc.json").exists()
    )


def check_cicd(repo_path: str) -> CheckResult:
    path = Path(repo_path)

    found_ci = []
    for ci_path, ci_name in CI_PATHS.items():
        if (path / ci_path).exists() or (path / ci_path).is_dir():
            found_ci.append(ci_name)

    if not found_ci:
        return CheckResult(
            name="CI/CD",
            status=CheckStatus.FAIL,
            message="No CI/CD configuration found",
            details=["No .github/workflows/, .gitlab-ci.yml, Jenkinsfile, or other CI config found"],
            recommendations=["Create a GitHub Actions workflow for automated testing"],
            rsqkit_url="https://everse.software/RSQKit/ci_cd",
            category="quality",
        )

    gh_info = _check_workflow_content(path)
    build_lint = _build_bound_linters(path)
    gl_info = _check_gitlab_ci_content(path)
    # Merge both forge formats so GitLab content is not scored as absent
    wf_info = {
        "test": gh_info["test"] or gl_info["test"],
        "lint": gh_info["lint"] or gl_info["lint"] or bool(build_lint),
        "matrix": gh_info["matrix"] or gl_info["matrix"],
    }
    has_dependabot = _has_dependency_bot(path)

    details = [
        f"CI system: {', '.join(found_ci)}",
        f"Test job: {'yes' if wf_info['test'] else 'no'}",
        f"Lint job: {'yes' if wf_info['lint'] else 'no'}"
        + (f" (via build: {', '.join(build_lint)})" if build_lint and not (gh_info["lint"] or gl_info["lint"]) else ""),
        f"Matrix builds: {'yes' if wf_info['matrix'] else 'no'}",
        f"Dependency bot (Dependabot/Renovate): {'yes' if has_dependabot else 'no'}",
    ]

    # Dependency bots are scored by the "Dependency management" check only,
    # so a missing Dependabot does not penalise three checks at once.
    recs = []
    if not wf_info["test"]:
        recs.append("Add a test job to your CI pipeline")
    if not wf_info["lint"]:
        recs.append("Add a linting/format-check job (e.g. ruff, eslint, clippy, golangci-lint, clang-tidy, Checkstyle)")

    if wf_info["test"] and wf_info["lint"]:
        status = CheckStatus.PASS
        msg = f"CI/CD runs tests and linting ({', '.join(found_ci)})"
    elif wf_info["test"] or wf_info["lint"]:
        status = CheckStatus.WARN
        what = "tests" if wf_info["test"] else "linting"
        msg = f"CI/CD runs {what} only ({', '.join(found_ci)})"
    else:
        status = CheckStatus.WARN
        msg = f"CI/CD configured but no test/lint jobs ({', '.join(found_ci)})"

    return CheckResult(
        name="CI/CD",
        status=status,
        message=msg,
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/ci_cd",
        category="quality",
    )
