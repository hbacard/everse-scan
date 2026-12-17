"""Regression tests: the report must not contradict its own findings."""

from pathlib import Path

from everse_scan.checks.extended import check_future_proofing, check_secret_management
from everse_scan.models import CheckResult, CheckStatus
from everse_scan.priorities import CRITICAL_FIX, LONG_TERM, QUICK_WIN, classify
from everse_scan.reporters.markdown import generate_markdown
from everse_scan.scanner import scan_repo


def _write(repo: Path, rel: str, content: str = "") -> None:
    f = repo / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content)


def test_env_in_gitignore_not_recommended_again(tmp_path):
    """Regression #5: '.env in .gitignore' found, then 'Add .env to .gitignore' recommended."""
    _write(tmp_path, ".gitignore", "__pycache__\n.venv/\n.env\n")
    result = check_secret_management(str(tmp_path))
    assert ".env in .gitignore" in result.details
    assert not any(".env" in r for r in result.recommendations)


def test_venv_is_not_env(tmp_path):
    _write(tmp_path, ".gitignore", ".venv/\nvenv/\n")
    result = check_secret_management(str(tmp_path))
    assert ".env in .gitignore" not in result.details


def test_gitignore_present_not_recommended(tmp_path):
    """Regression #6: '.gitignore present' found, then 'Add .gitignore' recommended."""
    _write(tmp_path, ".gitignore", "*.pyc\n")
    result = check_future_proofing(str(tmp_path))
    assert ".gitignore present" in result.details
    assert not any("gitignore" in r for r in result.recommendations)


def test_pinned_requirements_accepted_as_lockfile(tmp_path):
    """Regression #6: pinned requirements.txt passed one check while another asked for lockfiles."""
    _write(tmp_path, "requirements.txt", "Django==4.2.1\nrequests==2.31.0\n")
    result = check_future_proofing(str(tmp_path))
    assert not any("lockfile" in r.lower() for r in result.recommendations)


def test_tests_inside_package_count(tmp_path):
    _write(tmp_path, "app/test_models.py", "def test_x():\n    pass\n")
    result = check_future_proofing(str(tmp_path))
    assert not any("tests" in r.lower() for r in result.recommendations)


def _check(name, status=CheckStatus.FAIL):
    return CheckResult(name=name, status=status, message="m")


def test_missing_readme_section_is_a_quick_win():
    """Regression #8: 'Add an Installation section' was filed as long term / high effort."""
    assert classify(_check("README")) == QUICK_WIN
    assert classify(_check("README")) != LONG_TERM


def test_security_warning_is_not_critical():
    """A missing SECURITY.md (warning) must not be reported as a critical risk."""
    assert classify(_check("Security", CheckStatus.WARN)) != CRITICAL_FIX
    assert classify(_check("Security", CheckStatus.WARN), role="rse", lifecycle="published") != CRITICAL_FIX
    assert classify(_check("Security", CheckStatus.FAIL)) == CRITICAL_FIX


def test_no_recommendation_repeats_a_finding(tmp_path):
    """No 'Add X' recommendation for something the same check reports as found."""
    _write(tmp_path, ".gitignore", ".env\n")
    _write(tmp_path, "requirements.txt", "flask==3.0.0\n")
    _write(tmp_path, "README.md", "# x\n")
    result = scan_repo(str(tmp_path))
    for c in result.checks:
        found = " ".join(c.details).lower()
        for r in c.recommendations:
            if r.lower().startswith("add .gitignore") or r.lower().startswith("add .env"):
                assert ".gitignore present" not in found and ".env in .gitignore" not in found, (c.name, r)


def test_action_plan_lists_each_check_once(tmp_path):
    _write(tmp_path, "README.md", "# x\n")
    md = generate_markdown(scan_repo(str(tmp_path)))
    plan = md.split("## 2. Prioritized Action Plan")[1].split("## 3.")[0]
    names = [line.split("**")[1] for line in plan.splitlines() if line.startswith("1. ")]
    assert len(names) == len(set(names))
