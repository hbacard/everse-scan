"""Extended checks: covers additional RSQKit tasks to reach 35+ total."""

from __future__ import annotations

import re
from pathlib import Path

from everse_scan.models import CheckResult, CheckStatus


def check_authorship(repo_path: str) -> CheckResult:
    """Check for authorship and contribution metadata."""
    path = Path(repo_path)
    details: list[str] = []

    has_citation = (path / "CITATION.cff").exists()
    has_codemeta = (path / "codemeta.json").exists()
    has_authors = (path / "AUTHORS").exists() or (path / "AUTHORS.md").exists()

    if has_citation:
        details.append("CITATION.cff found (authors field)")
    if has_codemeta:
        details.append("codemeta.json found (author field)")
    if has_authors:
        details.append("AUTHORS file found")

    if has_citation or has_codemeta or has_authors:
        return CheckResult(
            name="Authorship",
            status=CheckStatus.PASS,
            message="Authorship information found",
            details=details,
            rsqkit_url="https://everse.software/RSQKit/credit_recognition_research_software",
            category="fair",
        )
    return CheckResult(
        name="Authorship",
        status=CheckStatus.WARN,
        message="No authorship metadata found (CITATION.cff, codemeta.json, or AUTHORS)",
        details=details,
        recommendations=["Add authorship info to CITATION.cff or codemeta.json"],
        rsqkit_url="https://everse.software/RSQKit/credit_recognition_research_software",
        category="fair",
    )


def check_orcid(repo_path: str) -> CheckResult:
    """Check for ORCID references in metadata files."""
    path = Path(repo_path)
    orcid_pattern = re.compile(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]")

    files_to_check = ["CITATION.cff", "codemeta.json", "README.md", "AUTHORS", "AUTHORS.md"]
    found_in: list[str] = []

    for fname in files_to_check:
        fpath = path / fname
        if fpath.exists():
            content = fpath.read_text(errors="ignore")
            if orcid_pattern.search(content):
                found_in.append(fname)

    if found_in:
        return CheckResult(
            name="ORCID",
            status=CheckStatus.PASS,
            message=f"ORCID references found in: {', '.join(found_in)}",
            details=[f"ORCID found in {f}" for f in found_in],
            rsqkit_url="https://everse.software/RSQKit/software_metadata",
            category="fair",
        )
    return CheckResult(
        name="ORCID",
        status=CheckStatus.WARN,
        message="No ORCID references found in metadata files",
        details=["ORCID pattern not found in any metadata file"],
        recommendations=["Add ORCID to CITATION.cff authors or codemeta.json"],
        rsqkit_url="https://everse.software/RSQKit/software_metadata",
        category="fair",
    )


def check_dependency_management(repo_path: str) -> CheckResult:
    """Check for dependency management tools (Dependabot, Renovate, etc.)."""
    path = Path(repo_path)
    details: list[str] = []
    found: list[str] = []

    dependabot = path / ".github" / "dependabot.yml"
    dependabot2 = path / ".github" / "dependabot.yaml"
    renovate = path / "renovate.json"
    renovate2 = path / ".renovaterc.json"
    renovate3 = path / ".renovaterc"

    if dependabot.exists():
        found.append("Dependabot")
        details.append(f"{dependabot.relative_to(path)} found")
    elif dependabot2.exists():
        found.append("Dependabot")
        details.append(f"{dependabot2.relative_to(path)} found")
    if any(p.exists() for p in [renovate, renovate2, renovate3]):
        found.append("Renovate")
        details.append("Renovate config found")

    if found:
        return CheckResult(
            name="Dependency management",
            status=CheckStatus.PASS,
            message=f"Dependency management configured: {', '.join(found)}",
            details=details,
            rsqkit_url="https://everse.software/RSQKit/maintaining_research_software",
            category="engineering",
        )
    return CheckResult(
        name="Dependency management",
        status=CheckStatus.WARN,
        message="No dependency management tool found (Dependabot, Renovate)",
        details=["No dependabot.yml, renovate.json, or .renovaterc found"],
        recommendations=["Add Dependabot: .github/dependabot.yml", "Or add Renovate: renovate.json"],
        rsqkit_url="https://everse.software/RSQKit/maintaining_research_software",
        category="engineering",
    )


def check_containers(repo_path: str) -> CheckResult:
    """Check for containerization (Dockerfile, docker-compose)."""
    path = Path(repo_path)
    details: list[str] = []
    found: list[str] = []

    dockerfile = path / "Dockerfile"
    dockerfile_alt = path / "docker" / "Dockerfile"
    compose = path / "docker-compose.yml"
    compose_alt = path / "docker-compose.yaml"
    compose2 = path / "compose.yml"

    if dockerfile.exists():
        found.append("Dockerfile")
        details.append("Dockerfile found at root")
    elif dockerfile_alt.exists():
        found.append("Dockerfile")
        details.append("Dockerfile found in docker/")
    if any(p.exists() for p in [compose, compose_alt, compose2]):
        found.append("docker-compose")
        details.append("docker-compose file found")

    if found:
        return CheckResult(
            name="Containerization",
            status=CheckStatus.PASS,
            message=f"Container support: {', '.join(found)}",
            details=details,
            rsqkit_url="https://everse.software/RSQKit/using_containers",
            category="engineering",
        )
    return CheckResult(
        name="Containerization",
        status=CheckStatus.WARN,
        message="No containerization files found",
        details=["No Dockerfile or docker-compose found"],
        recommendations=["Add a Dockerfile for reproducible deployment"],
        rsqkit_url="https://everse.software/RSQKit/using_containers",
        category="engineering",
    )


def check_workflow_files(repo_path: str) -> CheckResult:
    """Check for computational workflow files (Snakemake, Nextflow, CWL, Galaxy)."""
    path = Path(repo_path)
    found: list[str] = []
    details: list[str] = []

    workflow_patterns = [
        ("**/*.smk", "Snakemake"),
        ("**/Snakefile", "Snakemake"),
        ("**/*.nf", "Nextflow"),
        ("**/*.cwl", "Common Workflow Language"),
        ("**/*.ga", "Galaxy"),
        ("**/*.nf", "Nextflow"),
        ("**/*.dag", "DAGman"),
    ]

    for pattern, tool in workflow_patterns:
        matches = list(path.glob(pattern))
        if matches:
            found.append(tool)
            details.append(f"{tool}: {len(matches)} file(s)")

    if found:
        return CheckResult(
            name="Computational workflows",
            status=CheckStatus.PASS,
            message=f"Workflow files found: {', '.join(set(found))}",
            details=details,
            rsqkit_url="https://everse.software/RSQKit/computational_workflows",
            category="engineering",
        )
    return CheckResult(
        name="Computational workflows",
        status=CheckStatus.NA,
        message="No computational workflow files found (may not be applicable)",
        details=["No .smk, .nf, .cwl, .ga files found"],
        rsqkit_url="https://everse.software/RSQKit/computational_workflows",
        category="engineering",
    )


def check_api_docs(repo_path: str) -> CheckResult:
    """Check for API documentation (OpenAPI/Swagger, auto-generated docs)."""
    path = Path(repo_path)
    found: list[str] = []
    details: list[str] = []

    api_files = [
        "openapi.yaml",
        "openapi.json",
        "swagger.yaml",
        "swagger.json",
        "openapi.yml",
    ]
    for f in api_files:
        if (path / f).exists():
            found.append(f)
            details.append(f"{f} found")

    docs_dirs = [path / "docs", path / "doc", path / "documentation", path / "documentations"]
    for d in docs_dirs:
        if d.is_dir():
            for p in d.iterdir():
                if p.name in ("api.md", "api.rst", "api.txt"):
                    found.append(str(p.relative_to(path)))
                    details.append(f"API docs: {p.relative_to(path)}")

    if found:
        return CheckResult(
            name="API documentation",
            status=CheckStatus.PASS,
            message=f"API documentation found: {', '.join(found)}",
            details=details,
            rsqkit_url="https://everse.software/RSQKit/software_documentation",
            category="engineering",
        )
    return CheckResult(
        name="API documentation",
        status=CheckStatus.WARN,
        message="No API documentation found (OpenAPI/Swagger or docs/api)",
        details=["No openapi.yaml/json, swagger.yaml/json, or docs/api.md found"],
        recommendations=["Add API documentation (OpenAPI spec or docs/api.md)"],
        rsqkit_url="https://everse.software/RSQKit/software_documentation",
        category="engineering",
    )


CHANGELOG_FILES = [
    "CHANGELOG.md",
    "CHANGELOG.rst",
    "CHANGELOG.txt",
    "CHANGELOG",
    "CHANGES.md",
    "CHANGES.rst",
    "CHANGES.txt",
    "CHANGES",
    "HISTORY.md",
    "HISTORY.rst",
    "NEWS.md",
    "NEWS",
    "RELEASES.md",
    "RELEASE_NOTES.md",
    "RELEASE-NOTES.md",
    "docs/changelog.md",
    "docs/CHANGELOG.md",
    "docs/changelog.rst",
]


def find_changelog(path: Path) -> str | None:
    """Return the repository-relative path of the changelog, if any (shared by several checks)."""
    for f in CHANGELOG_FILES:
        if (path / f).is_file():
            return f
    return None


def check_changelog(repo_path: str) -> CheckResult:
    """Check for CHANGELOG file."""
    path = Path(repo_path)
    f = find_changelog(path)
    if f:
        content = (path / f).read_text(errors="ignore")
        has_entries = any(line.strip().startswith(("#", "-", "*", "=", "v")) for line in content.splitlines())
        return CheckResult(
            name="Changelog",
            status=CheckStatus.PASS if has_entries else CheckStatus.WARN,
            message=f"Changelog found: {f}" + ("" if has_entries else " (but may be empty)"),
            details=[f"File: {f}", f"Has entries: {has_entries}"],
            rsqkit_url="https://everse.software/RSQKit/releasing_software",
            category="documentation",
        )

    return CheckResult(
        name="Changelog",
        status=CheckStatus.WARN,
        message="No changelog file found",
        details=["No CHANGELOG.md, CHANGES.md, or similar found"],
        recommendations=["Add a CHANGELOG.md to track version history"],
        rsqkit_url="https://everse.software/RSQKit/releasing_software",
        category="documentation",
    )


def check_contribution_guide(repo_path: str) -> CheckResult:
    """Check for CONTRIBUTING file."""
    path = Path(repo_path)
    for f in [
        "CONTRIBUTING.md",
        "CONTRIBUTING.rst",
        "CONTRIBUTING.txt",
        "CONTRIBUTING",
        ".github/CONTRIBUTING.md",
        ".gitlab/CONTRIBUTING.md",
        "docs/CONTRIBUTING.md",
        "docs/contributing.md",
        "docs/CONTRIBUTING.rst",
        "docs/contributing.rst",
    ]:
        if (path / f).exists():
            return CheckResult(
                name="Contribution guidelines",
                status=CheckStatus.PASS,
                message=f"Contribution guide found: {f}",
                details=[f"File: {f}"],
                rsqkit_url="",
                category="documentation",
            )
    return CheckResult(
        name="Contribution guidelines",
        status=CheckStatus.WARN,
        message="No CONTRIBUTING.md found",
        details=["No CONTRIBUTING file at the root, in .github/ or in docs/"],
        recommendations=["Add CONTRIBUTING.md with guidelines for contributors"],
        rsqkit_url="",
        category="documentation",
    )


def check_code_of_conduct(repo_path: str) -> CheckResult:
    """Check for CODE_OF_CONDUCT file."""
    path = Path(repo_path)
    for f in [
        "CODE_OF_CONDUCT.md",
        "CODE_OF_CONDUCT.rst",
        "CODE_OF_CONDUCT.txt",
        ".github/CODE_OF_CONDUCT.md",
        "docs/CODE_OF_CONDUCT.md",
    ]:
        if (path / f).exists():
            return CheckResult(
                name="Code of conduct",
                status=CheckStatus.PASS,
                message=f"Code of conduct found: {f}",
                details=[f"File: {f}"],
                rsqkit_url="https://everse.software/RSQKit/code_of_conduct",
                category="documentation",
            )
    return CheckResult(
        name="Code of conduct",
        status=CheckStatus.WARN,
        message="No CODE_OF_CONDUCT.md found",
        details=["No CODE_OF_CONDUCT.md found"],
        recommendations=["Add CODE_OF_CONDUCT.md (see Contributor Covenant)"],
        rsqkit_url="https://everse.software/RSQKit/code_of_conduct",
        category="documentation",
    )


def check_issue_templates(repo_path: str) -> CheckResult:
    """Check for issue templates."""
    path = Path(repo_path)
    # GitHub uses .github/ISSUE_TEMPLATE, GitLab uses .gitlab/issue_templates
    for template_dir in [path / ".github" / "ISSUE_TEMPLATE", path / ".gitlab" / "issue_templates"]:
        if template_dir.is_dir():
            templates = (
                list(template_dir.glob("*.md")) + list(template_dir.glob("*.yml")) + list(template_dir.glob("*.yaml"))
            )
            if templates:
                return CheckResult(
                    name="Issue templates",
                    status=CheckStatus.PASS,
                    message=f"Issue templates found: {len(templates)}",
                    details=[f"Templates: {', '.join(t.name for t in templates)}"],
                    rsqkit_url="",
                    category="documentation",
                )
    return CheckResult(
        name="Issue templates",
        status=CheckStatus.WARN,
        message="No issue templates found",
        details=["No .github/ISSUE_TEMPLATE/ or .gitlab/issue_templates/ directory"],
        recommendations=["Add issue templates in .github/ISSUE_TEMPLATE/ or .gitlab/issue_templates/"],
        rsqkit_url="",
        category="documentation",
    )


_ENV_IGNORE_RE = re.compile(r"^/?(\*\*/)?(\*)?\.env(\b|\*|\.|/|$)")


def _gitignore_ignores_env(content: str) -> bool:
    for line in content.splitlines():
        line = line.strip()
        if line and not line.startswith(("#", "!")) and _ENV_IGNORE_RE.match(line):
            return True
    return False


def check_secret_management(repo_path: str) -> CheckResult:
    """Check for secret management practices (.env in .gitignore, pre-commit hooks)."""
    path = Path(repo_path)
    details: list[str] = []

    env_ignored = False
    secrets_ignored = False
    gitignore = path / ".gitignore"
    if gitignore.exists():
        content = gitignore.read_text(errors="ignore")
        env_ignored = _gitignore_ignores_env(content)
        secrets_ignored = bool(re.search(r"secret|credential", content, re.IGNORECASE))
    if env_ignored:
        details.append(".env in .gitignore")
    if secrets_ignored:
        details.append("secrets/credentials in .gitignore")

    scanning = False
    precommit = path / ".pre-commit-config.yaml"
    if precommit.exists():
        content = precommit.read_text(errors="ignore").lower()
        scanning = any(t in content for t in ("detect-secrets", "gitleaks", "trufflehog", "detect-private-key"))
    if scanning:
        details.append("Secret scanning in pre-commit hooks")

    score = sum([env_ignored, secrets_ignored, scanning])

    # Only recommend what is actually missing
    recs: list[str] = []
    if not env_ignored:
        recs.append("Add .env to .gitignore")
    if not scanning:
        recs.append("Add a secret scanner (gitleaks or detect-secrets) to pre-commit hooks")

    if score >= 2:
        status, msg = CheckStatus.PASS, f"Good secret management practices ({score} indicators)"
    elif score == 1:
        status, msg = CheckStatus.WARN, f"Partial secret management ({score} indicator)"
    else:
        status, msg = CheckStatus.WARN, "No secret management practices found"
        details.append("No .env in .gitignore, no secret scanning hooks")

    return CheckResult(
        name="Secret management",
        status=status,
        message=msg,
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/research_software_security",
        category="security",
    )


def check_data_management(repo_path: str) -> CheckResult:
    """Check for data management plan or data documentation."""
    path = Path(repo_path)
    dmp_files = [
        "DATA_MANAGEMENT_PLAN.md",
        "DMP.md",
        "data_management.md",
        "docs/dmp.md",
        "docs/DATA_MANAGEMENT_PLAN.md",
        "documentation/dmp.md",
        "documentation/DATA_MANAGEMENT_PLAN.md",
    ]

    for f in dmp_files:
        if (path / f).exists():
            return CheckResult(
                name="Data management plan",
                status=CheckStatus.PASS,
                message=f"Data management plan found: {f}",
                details=[f"File: {f}"],
                rsqkit_url="https://everse.software/RSQKit/software_management_planning",
                category="reproducibility",
            )

    data_dir = path / "data"
    if data_dir.is_dir():
        readme = data_dir / "README.md"
        if readme.exists():
            return CheckResult(
                name="Data management plan",
                status=CheckStatus.WARN,
                message="Data directory with README found (partial DMP)",
                details=["data/README.md found"],
                rsqkit_url="https://everse.software/RSQKit/software_management_planning",
                category="reproducibility",
            )

    return CheckResult(
        name="Data management plan",
        status=CheckStatus.WARN,
        message="No data management plan found",
        details=["No DMP.md or DATA_MANAGEMENT_PLAN.md found"],
        recommendations=["Add a data management plan (DMP.md) if your software uses/produces data"],
        rsqkit_url="https://everse.software/RSQKit/software_management_planning",
        category="reproducibility",
    )


def check_reproducibility_checklist(repo_path: str) -> CheckResult:
    """Check for reproducibility checklist or checklist file."""
    path = Path(repo_path)
    checklist_files = [
        "REPRODUCIBILITY.md",
        "reproducibility.md",
        "CHECKLIST.md",
        "checklist.md",
        "docs/reproducibility.md",
        "documentation/reproducibility.md",
    ]

    for f in checklist_files:
        if (path / f).exists():
            return CheckResult(
                name="Reproducibility checklist",
                status=CheckStatus.PASS,
                message=f"Reproducibility checklist found: {f}",
                details=[f"File: {f}"],
                rsqkit_url="https://everse.software/RSQKit/reproducible_software_environments",
                category="reproducibility",
            )

    return CheckResult(
        name="Reproducibility checklist",
        status=CheckStatus.WARN,
        message="No reproducibility checklist found",
        details=["No REPRODUCIBILITY.md or CHECKLIST.md found"],
        recommendations=["Add a reproducibility checklist documenting how to reproduce results"],
        rsqkit_url="https://everse.software/RSQKit/reproducible_software_environments",
        category="reproducibility",
    )


def check_archiving(repo_path: str) -> CheckResult:
    """Check for software archiving indicators (Zenodo, Software Heritage)."""
    path = Path(repo_path)
    details: list[str] = []
    found: list[str] = []

    zenodo = path / ".zenodo.json"
    if zenodo.exists():
        found.append("Zenodo")
        details.append(".zenodo.json found")

    readme = path / "README.md"
    if readme.exists():
        content = readme.read_text(errors="ignore").lower()
        if "zenodo" in content or "doi.org" in content:
            found.append("Zenodo DOI in README")
            details.append("Zenodo/DOI reference in README")
        if "softwareheritage.org" in content or "swh:" in content:
            found.append("Software Heritage")
            details.append("Software Heritage reference in README")

    if found:
        return CheckResult(
            name="Archiving",
            status=CheckStatus.PASS,
            message=f"Archiving indicators found: {', '.join(found)}",
            details=details,
            rsqkit_url="https://everse.software/RSQKit/archiving_software",
            category="sustainability",
        )
    return CheckResult(
        name="Archiving",
        status=CheckStatus.WARN,
        message="No software archiving indicators found",
        details=["No .zenodo.json, no Zenodo DOI in README, no Software Heritage reference"],
        recommendations=["Create .zenodo.json", "Archive on Zenodo after first release"],
        rsqkit_url="https://everse.software/RSQKit/archiving_software",
        category="sustainability",
    )


def check_future_proofing(repo_path: str) -> CheckResult:
    """Check for future proofing indicators (dependency pinning, ignore rules, tests)."""
    from everse_scan.checks.reproducible_envs import _is_pinned_requirements
    from everse_scan.checks.tests import _find_test_files

    path = Path(repo_path)
    details: list[str] = []

    lockfiles = [
        "uv.lock",
        "pdm.lock",
        "poetry.lock",
        "Pipfile.lock",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "Cargo.lock",
        "Gemfile.lock",
        "go.sum",
        "renv.lock",
        "Manifest.toml",
    ]
    found_locks = [f for f in lockfiles if (path / f).exists()]
    # A fully pinned requirements file is accepted as a lockfile (consistent with
    # the "Reproducible environments" check).
    for req in sorted(path.glob("requirements*.txt")):
        if _is_pinned_requirements(req):
            found_locks.append(f"{req.name} (pinned)")
    has_locks = bool(found_locks)
    if has_locks:
        details.append(f"Pinned dependencies: {', '.join(found_locks)}")

    has_gitignore = (path / ".gitignore").exists()
    if has_gitignore:
        details.append(".gitignore present")

    test_files = _find_test_files(path)
    has_tests = bool(test_files) or (path / "tests").is_dir() or (path / "test").is_dir()
    if has_tests:
        details.append(f"Tests present ({len(test_files)} test file(s))")

    score = sum([has_locks, has_gitignore, has_tests])
    recs: list[str] = []
    if not has_locks:
        recs.append(
            "Pin dependencies with a lockfile (uv.lock, poetry.lock, package-lock.json...) or pinned requirements"
        )
    if not has_gitignore:
        recs.append("Add a .gitignore")
    if not has_tests:
        recs.append("Add automated tests")

    if score >= 3:
        status, msg = CheckStatus.PASS, f"Good future proofing ({score}/3 indicators)"
    elif score >= 1:
        status, msg = CheckStatus.WARN, f"Partial future proofing ({score}/3 indicators)"
    else:
        status, msg = CheckStatus.WARN, "Limited future proofing indicators"
        details.append("No pinned dependencies, .gitignore, or tests found")

    return CheckResult(
        name="Future proofing",
        status=status,
        message=msg,
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/future_proofing",
        category="sustainability",
    )


def check_sustainability_plan(repo_path: str) -> CheckResult:
    """Check for software sustainability plan."""
    path = Path(repo_path)
    plan_files = [
        "SUSTAINABILITY.md",
        "sustainability_plan.md",
        "docs/sustainability.md",
        "SUSTAINABILITY_PLAN.md",
        "documentation/sustainability.md",
    ]

    for f in plan_files:
        if (path / f).exists():
            return CheckResult(
                name="Software sustainability plan",
                status=CheckStatus.PASS,
                message=f"Sustainability plan found: {f}",
                details=[f"File: {f}"],
                rsqkit_url="https://everse.software/RSQKit/sustain_long_term",
                category="sustainability",
            )
    return CheckResult(
        name="Software sustainability plan",
        status=CheckStatus.WARN,
        message="No sustainability plan found",
        details=["No SUSTAINABILITY.md or similar found"],
        recommendations=["Add a sustainability plan (SUSTAINABILITY.md)"],
        rsqkit_url="https://everse.software/RSQKit/sustain_long_term",
        category="sustainability",
    )


def check_env_sustainability(repo_path: str) -> CheckResult:
    """Check for environmental sustainability practices."""
    path = Path(repo_path)
    details: list[str] = []
    score = 0

    wf_dir = path / ".github" / "workflows"
    ci_files = sorted(wf_dir.glob("*.yml")) + sorted(wf_dir.glob("*.yaml")) if wf_dir.is_dir() else []
    for ci in ci_files:
        content = ci.read_text(errors="ignore").lower()
        if "cache" in content:
            score += 1
            details.append(f"CI caching in {ci.name}")

    dockerfile = path / "Dockerfile"
    if dockerfile.exists():
        content = dockerfile.read_text(errors="ignore").lower()
        if "multi-stage" in content or "as builder" in content or "as build" in content:
            score += 1
            details.append("Multi-stage Docker build (smaller images)")

    green_computing_files = ["GREEN_COMPUTING.md", ".github/green-software.yml"]
    for f in green_computing_files:
        if (path / f).exists():
            score += 1
            details.append(f"{f} found")

    if score >= 1:
        return CheckResult(
            name="Environmental sustainability",
            status=CheckStatus.PASS if score >= 2 else CheckStatus.WARN,
            message=f"Environmental practices: {score} indicator(s)",
            details=details,
            rsqkit_url="https://everse.software/RSQKit/improving_environmental_sustainability",
            category="sustainability",
        )
    return CheckResult(
        name="Environmental sustainability",
        status=CheckStatus.NA,
        message="No environmental sustainability indicators found (may not be applicable)",
        details=["No CI caching, multi-stage Docker, or green computing files"],
        rsqkit_url="https://everse.software/RSQKit/improving_environmental_sustainability",
        category="sustainability",
    )


def check_software_peer_review(repo_path: str) -> CheckResult:
    """Check for software peer review indicators (JOSS, rOpenSci, etc.)."""
    path = Path(repo_path)

    # Check for JOSS paper
    paper_dir = path / "paper"
    if paper_dir.is_dir() and (any(paper_dir.glob("*.tex")) or any(paper_dir.glob("paper.md"))):
        return CheckResult(
            name="Software peer review",
            status=CheckStatus.PASS,
            message="JOSS paper found (peer review indicator)",
            details=["paper/ directory with .tex or .md found"],
            rsqkit_url="https://everse.software/RSQKit/publishing_software",
            category="quality",
        )

    # Check README for review badges
    readme = path / "README.md"
    if readme.exists():
        content = readme.read_text(errors="ignore").lower()
        if "joss" in content or "ropensci" in content or "peer-reviewed" in content:
            return CheckResult(
                name="Software peer review",
                status=CheckStatus.PASS,
                message="Peer review badge/reference found in README",
                details=["JOSS/rOpenSci/peer-reviewed reference in README"],
                rsqkit_url="https://everse.software/RSQKit/publishing_software",
                category="quality",
            )

    return CheckResult(
        name="Software peer review",
        status=CheckStatus.NA,
        message="No peer review indicators found (optional practice)",
        details=["No JOSS paper, rOpenSci badge, or peer review reference"],
        rsqkit_url="https://everse.software/RSQKit/publishing_software",
        category="quality",
    )


def check_quality_model(repo_path: str) -> CheckResult:
    """Check for software quality model adoption (ISO 25010, SQOCE, etc.)."""
    path = Path(repo_path)
    quality_files = [
        "QUALITY.md",
        "quality_model.md",
        "docs/quality.md",
        ".github/quality.yml",
        "documentation/quality.md",
    ]

    for f in quality_files:
        if (path / f).exists():
            return CheckResult(
                name="Software quality model",
                status=CheckStatus.PASS,
                message=f"Quality model documentation found: {f}",
                details=[f"File: {f}"],
                rsqkit_url="https://everse.software/RSQKit/fair_rs",
                category="quality",
            )

    # Check for quality badges in README
    readme = path / "README.md"
    if readme.exists():
        content = readme.read_text(errors="ignore").lower()
        if any(q in content for q in ["iso 25010", "sqoce", "quality model", "quality badge"]):
            return CheckResult(
                name="Software quality model",
                status=CheckStatus.PASS,
                message="Quality model reference found in README",
                details=["Quality model reference in README"],
                rsqkit_url="https://everse.software/RSQKit/fair_rs",
                category="quality",
            )

    return CheckResult(
        name="Software quality model",
        status=CheckStatus.NA,
        message="No software quality model adoption found (optional)",
        details=["No QUALITY.md or quality model references"],
        rsqkit_url="https://everse.software/RSQKit/fair_rs",
        category="quality",
    )
