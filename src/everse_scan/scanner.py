"""Scanner orchestration for everse-scan."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from everse_scan.checks.cicd import check_cicd
from everse_scan.checks.citation import check_citation
from everse_scan.checks.code_review import check_code_review
from everse_scan.checks.codemeta import check_codemeta
from everse_scan.checks.documentation import check_documentation
from everse_scan.checks.extended import (
    check_api_docs,
    check_archiving,
    check_authorship,
    check_changelog,
    check_code_of_conduct,
    check_containers,
    check_contribution_guide,
    check_data_management,
    check_dependency_management,
    check_env_sustainability,
    check_future_proofing,
    check_issue_templates,
    check_orcid,
    check_quality_model,
    check_reproducibility_checklist,
    check_secret_management,
    check_software_peer_review,
    check_sustainability_plan,
    check_workflow_files,
)
from everse_scan.checks.license import check_license
from everse_scan.checks.packaging import check_packaging
from everse_scan.checks.readable_code import check_readable_code
from everse_scan.checks.readme import check_readme
from everse_scan.checks.releasing import check_releasing
from everse_scan.checks.reproducible_envs import check_reproducible_envs
from everse_scan.checks.security import check_security
from everse_scan.checks.software_identifiers import check_software_identifiers
from everse_scan.checks.static_analysis import check_static_analysis
from everse_scan.checks.structure import check_structure
from everse_scan.checks.tests import check_tests
from everse_scan.checks.version_control import check_version_control
from everse_scan.context.funder import detect_funder
from everse_scan.context.git_history import is_shallow
from everse_scan.context.lifecycle import LifecycleResult, detect_lifecycle
from everse_scan.context.tier import TierResult, detect_tier
from everse_scan.languages.detector import LanguageInfo, detect_languages
from everse_scan.models import AIIntensityProfile, CheckResult, CheckStatus, ScanResult


def _read_ai_intensity_profile(repo_path: str) -> AIIntensityProfile:
    """Read ai-intensity.yaml from the repository if present.

    This does NOT detect or infer AI usage from repository files.
    It only reads a self-determined profile created by the AI Intensity Q&A skill.
    """
    profile_path = Path(repo_path) / "ai-intensity.yaml"
    if not profile_path.exists():
        return AIIntensityProfile(found=False)

    try:
        import yaml

        with open(profile_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        intensity = data.get("intensity", {}) or {}
        determination = data.get("determination", {}) or {}
        declaration = data.get("declaration", {}) or {}

        return AIIntensityProfile(
            found=True,
            current=intensity.get("current"),
            desired=intensity.get("desired"),
            authorized=intensity.get("authorized"),
            sustainable=intensity.get("sustainable"),
            current_usage=determination.get("current_usage", ""),
            desired_intensity=determination.get("desired_intensity", ""),
            authorized_intensity=determination.get("authorized_intensity", ""),
            review_capacity=determination.get("review_capacity", ""),
            determined_by=declaration.get("determined_by", ""),
            date=declaration.get("date", ""),
        )
    except (ImportError, OSError, ValueError):
        return AIIntensityProfile(found=False)


INTEGRATIONS = ("howfairis", "cffconvert", "codemeta")


def _safe_check(name: str, func, *args) -> CheckResult:
    """Run one check; an unexpected error is reported for that check instead of aborting the scan."""
    try:
        return func(*args)
    except Exception as exc:  # noqa: BLE001 - a single faulty check must not break the whole report
        return CheckResult(
            name=name,
            status=CheckStatus.WARN,
            message=f"Check could not be completed ({type(exc).__name__})",
            details=[f"Internal error: {exc}", "Please report this at https://github.com/hbacard/everse-scan/issues"],
            category="quality",
        )


def scan_repo(
    repo_path: str,
    use_integrations: bool = False,
    integrations: set[str] | list[str] | tuple[str, ...] | None = None,
) -> ScanResult:
    """Run the full scan on a repository.

    Args:
        repo_path: Path to the repository to scan.
        use_integrations: If True, run all external tool integrations (kept for backward compatibility).
        integrations: Names of the integrations to run (subset of INTEGRATIONS). Takes precedence
            over ``use_integrations`` when given.
    """
    if integrations is None:
        selected = set(INTEGRATIONS) if use_integrations else set()
    else:
        unknown = set(integrations) - set(INTEGRATIONS)
        if unknown:
            raise ValueError(f"Unknown integration(s): {', '.join(sorted(unknown))}")
        selected = set(integrations)
    path = Path(repo_path).resolve()
    repo_name = path.name

    # Language detection
    lang_info: LanguageInfo = detect_languages(str(path))

    # Tier detection
    tier_result: TierResult = detect_tier(str(path))

    # Lifecycle detection
    lifecycle_result: LifecycleResult = detect_lifecycle(str(path))

    # AI intensity profile (read-only, no detection)
    ai_profile = _read_ai_intensity_profile(str(path))

    # Funder detection
    funder_result = detect_funder(str(path))

    # Run all 17 core checks + 18 extended checks = 35 total
    checks: list[CheckResult] = []
    lang = lang_info.primary

    # Core checks (M3)
    checks.append(_safe_check("README", check_readme, str(path)))
    checks.append(_safe_check("LICENSE", check_license, str(path)))
    checks.append(_safe_check("CITATION.cff", check_citation, str(path)))
    checks.append(_safe_check("codemeta.json", check_codemeta, str(path)))
    checks.append(_safe_check("Structure", check_structure, str(path)))
    checks.append(_safe_check("Version control", check_version_control, str(path)))
    checks.append(_safe_check("Tests", check_tests, str(path), lang))
    checks.append(_safe_check("Documentation", check_documentation, str(path), lang))
    checks.append(_safe_check("CI/CD", check_cicd, str(path)))
    checks.append(_safe_check("Packaging", check_packaging, str(path), lang))
    checks.append(_safe_check("Static analysis", check_static_analysis, str(path), lang))
    checks.append(_safe_check("Security", check_security, str(path)))
    checks.append(_safe_check("Reproducible environments", check_reproducible_envs, str(path), lang))
    checks.append(_safe_check("Code review", check_code_review, str(path)))
    checks.append(_safe_check("Software identifiers", check_software_identifiers, str(path)))
    checks.append(_safe_check("Releasing", check_releasing, str(path)))
    checks.append(_safe_check("Readable code", check_readable_code, str(path), lang))

    # Extended checks (M5)
    checks.append(_safe_check("Authorship", check_authorship, str(path)))
    checks.append(_safe_check("ORCID", check_orcid, str(path)))
    checks.append(_safe_check("Dependency management", check_dependency_management, str(path)))
    checks.append(_safe_check("Containerization", check_containers, str(path)))
    checks.append(_safe_check("Computational workflows", check_workflow_files, str(path)))
    checks.append(_safe_check("API documentation", check_api_docs, str(path)))
    checks.append(_safe_check("Changelog", check_changelog, str(path)))
    checks.append(_safe_check("Contribution guidelines", check_contribution_guide, str(path)))
    checks.append(_safe_check("Code of conduct", check_code_of_conduct, str(path)))
    checks.append(_safe_check("Issue templates", check_issue_templates, str(path)))
    checks.append(_safe_check("Secret management", check_secret_management, str(path)))
    checks.append(_safe_check("Data management plan", check_data_management, str(path)))
    checks.append(_safe_check("Reproducibility checklist", check_reproducibility_checklist, str(path)))
    checks.append(_safe_check("Archiving", check_archiving, str(path)))
    checks.append(_safe_check("Future proofing", check_future_proofing, str(path)))
    checks.append(_safe_check("Software sustainability plan", check_sustainability_plan, str(path)))
    checks.append(_safe_check("Environmental sustainability", check_env_sustainability, str(path)))
    checks.append(_safe_check("Software peer review", check_software_peer_review, str(path)))
    checks.append(_safe_check("Software quality model", check_quality_model, str(path)))

    # Run only the integrations that were requested
    if "howfairis" in selected:
        from everse_scan.integrations.howfairis import check_howfairis

        checks.extend(check_howfairis(str(path)))
    if "cffconvert" in selected:
        from everse_scan.integrations.cffconvert import check_cffconvert

        checks.append(check_cffconvert(str(path)))
    if "codemeta" in selected:
        from everse_scan.integrations.codemeta import check_codemeta_validation

        checks.append(check_codemeta_validation(str(path)))

    # Adjust checks for tier 1 (script)
    if tier_result.is_script:
        na_checks = (
            "codemeta.json",
            "CI/CD",
            "Packaging",
            "API documentation",
            "Computational workflows",
            "Software sustainability plan",
            "Environmental sustainability",
            "Software peer review",
            "Software quality model",
            "Containerization",
        )
        for check in checks:
            if check.name in na_checks:
                check.status = CheckStatus.NA
                check.message = f"N/A for tier 1 (script): {check.message}"

    return ScanResult(
        repo_path=str(path),
        repo_name=repo_name,
        date=datetime.now().strftime("%Y-%m-%d"),
        languages=lang_info.languages,
        primary_language=lang_info.primary,
        tier=tier_result.tier,
        tier_justification=tier_result.justification,
        tier_checks_adjusted=tier_result.checks_adjusted,
        lifecycle=lifecycle_result.stage,
        lifecycle_justification=lifecycle_result.justification,
        ai_intensity_profile=ai_profile,
        funder=funder_result.funder,
        funder_label=funder_result.funder_label,
        funder_grant_ids=funder_result.grant_ids,
        funder_confidence=funder_result.confidence,
        shallow_clone=is_shallow(path),
        checks=checks,
    )
