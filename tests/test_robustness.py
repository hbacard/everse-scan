"""The scan must survive unusual repositories."""

import subprocess

from everse_scan import scanner
from everse_scan.models import CheckStatus
from everse_scan.scanner import scan_repo


def test_non_utf8_git_author(tmp_path):
    """Regression (JabRef): a raw Latin-1 author name in git history crashed the scan with UnicodeDecodeError."""

    def git(*args, **kw):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True, **kw).stdout

    git("init", "-q")
    (tmp_path / "a.txt").write_text("x")
    git("add", "-A")
    tree = git("write-tree").strip()
    # Same shape as JabRef's 2011 commit: Latin-1 byte, no 'encoding' header
    raw = b"tree " + tree + b"\nauthor Florian Stra\xdfer <f@x> 1324078623 +0100\n"
    raw += b"committer c <c@x> 1324078623 +0100\n\nimport\n"
    commit = git("hash-object", "-t", "commit", "-w", "--stdin", input=raw).strip()
    git("update-ref", "HEAD", commit.decode())
    assert b"\xdf" in git("log", "--format=%aN")  # the condition that used to crash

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
