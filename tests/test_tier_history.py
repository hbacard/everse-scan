"""Tier/lifecycle detection must not be fooled by missing git history."""

import subprocess
from pathlib import Path

import pytest

from everse_scan.context.git_history import is_shallow
from everse_scan.context.lifecycle import LIFECYCLE_UNKNOWN, detect_lifecycle
from everse_scan.context.tier import TIER_SCRIPT, TIER_TOOL, detect_tier
from everse_scan.scanner import scan_repo


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@t", *args], cwd=str(cwd), check=True, capture_output=True
    )


def _make_project(repo: Path, n_files: int = 40) -> None:
    pkg = repo / "app"
    pkg.mkdir(parents=True)
    for i in range(n_files):
        (pkg / f"mod{i}.py").write_text(f"X = {i}\n")
    (pkg / "test_models.py").write_text("def test_x():\n    assert True\n")


@pytest.fixture
def shallow_repo(tmp_path):
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q")
    _make_project(origin)
    for i in range(3):
        (origin / f"f{i}.txt").write_text(str(i))
        _git(origin, "add", "-A")
        _git(origin, "commit", "-q", "-m", f"c{i}")
    _git(origin, "tag", "v1.0.0")
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "1", "--no-tags", f"file://{origin}", str(clone)],
        check=True,
        capture_output=True,
    )
    return clone


def test_shallow_detected(shallow_repo):
    assert is_shallow(shallow_repo)


def test_shallow_clone_not_classified_as_script(shallow_repo):
    """Regression: a depth-1 clone of lowFAT (234 source files) was a 'script', '< 10 source files (234)'."""
    tier = detect_tier(str(shallow_repo))
    assert tier.tier == TIER_TOOL
    assert "shallow" in tier.justification
    assert "< 10 source files" not in tier.justification


def test_shallow_clone_lifecycle_unknown(shallow_repo):
    assert detect_lifecycle(str(shallow_repo)).stage == LIFECYCLE_UNKNOWN


def test_shallow_clone_no_tag_recommendation(shallow_repo):
    result = scan_repo(str(shallow_repo))
    assert result.shallow_clone
    vc = next(c for c in result.checks if c.name == "Version control")
    assert not any("Create tags" in r for r in vc.recommendations)


def test_many_files_never_script(tmp_path):
    _make_project(tmp_path, n_files=60)
    (tmp_path / "app" / "test_models.py").unlink()
    assert detect_tier(str(tmp_path)).tier != TIER_SCRIPT


def test_script_justification_lists_real_signals(tmp_path):
    (tmp_path / "analysis.py").write_text("print(1)\n")
    tier = detect_tier(str(tmp_path))
    assert tier.tier == TIER_SCRIPT
    assert "few source files (1)" in tier.justification


def test_small_community_is_not_infrastructure(tmp_path):
    """Regression (mattpocock/skills): 8 contributors + 10 tags + docs/CI was classified as infrastructure."""
    from everse_scan.context.tier import TIER_INFRA

    _git(tmp_path, "init", "-q")
    (tmp_path / "docs").mkdir()
    for i in range(3):
        (tmp_path / "docs" / f"p{i}.md").write_text("x")
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "ci.yml").write_text("on: push\n")
    (tmp_path / "package.json").write_text('{"name": "x"}')
    for i in range(8):
        (tmp_path / f"f{i}.txt").write_text(str(i))
        _git(tmp_path, "add", "-A")
        subprocess.run(
            ["git", "-c", f"user.name=A{i}", "-c", "user.email=a@a", "commit", "-q", "-m", str(i)],
            cwd=str(tmp_path),
            check=True,
        )
        _git(tmp_path, "tag", f"v0.{i}.0")
    _git(tmp_path, "tag", "v1.0.0")
    _git(tmp_path, "tag", "v1.1.0")
    assert detect_tier(str(tmp_path)).tier != TIER_INFRA


def test_recent_commits_never_exceed_total(tmp_path):
    from everse_scan.context.lifecycle import _git_commit_count, _git_recent_commits

    _git(tmp_path, "init", "-q")
    for i in range(3):
        (tmp_path / f"f{i}").write_text(str(i))
        _git(tmp_path, "add", "-A")
        _git(tmp_path, "commit", "-q", "-m", f"line one\n\nbody {i}")
    assert _git_recent_commits(tmp_path) == _git_commit_count(tmp_path) == 3
