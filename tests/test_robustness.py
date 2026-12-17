"""The scan must survive unusual repositories."""

import subprocess

from everse_scan import scanner
from everse_scan.models import CheckStatus
from everse_scan.scanner import scan_repo


def test_non_utf8_git_author(tmp_path):
    """Regression (JabRef): a Latin-1 author name in git history crashed the scan with UnicodeDecodeError."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a.txt").write_text("x")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    env = {
        "GIT_AUTHOR_NAME": "J\xfcrgen Stra\xdfe",
        "GIT_AUTHOR_EMAIL": "j@x",
        "GIT_COMMITTER_NAME": "c",
        "GIT_COMMITTER_EMAIL": "c@x",
        "PATH": "/usr/bin:/bin:/usr/local/bin",
    }
    # Write the commit with a raw Latin-1 author name (i18n.commitEncoding is only a label)
    subprocess.run(
        ["git", "-c", "i18n.commitEncoding=ISO-8859-1", "commit", "-q", "-m", "x"],
        cwd=tmp_path,
        check=True,
        env={k: v.encode("latin-1") if k.endswith("NAME") else v for k, v in env.items()},
    )
    result = scan_repo(str(tmp_path))
    assert result.total >= 36


def test_failing_check_does_not_abort_scan(tmp_path, monkeypatch):
    def boom(*_args):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(scanner, "check_changelog", boom)
    result = scan_repo(str(tmp_path))
    changelog = next(c for c in result.checks if c.name == "Changelog")
    assert changelog.status == CheckStatus.WARN
    assert "could not be completed" in changelog.message
