"""CLI behaviour: output paths, error messages, integration selection."""

import json
import subprocess
from pathlib import Path

import pytest

from everse_scan import cli
from everse_scan.cli import CliError, _parse_integrations, clone_repo, main, output_path
from everse_scan.scanner import INTEGRATIONS, scan_repo


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    (r / "README.md").write_text("# Demo\n")
    return r


class TestOutputPath:
    """Regression #10: '-o lowfat-report' wrote a file with no extension."""

    def test_prefix_gets_extension(self):
        assert output_path("lowfat-report", "x", ".md") == Path("lowfat-report.md")
        assert output_path("lowfat-report", "x", ".json") == Path("lowfat-report.json")

    def test_explicit_extension_kept(self):
        assert output_path("report.md", "x", ".md") == Path("report.md")
        assert output_path("report.json", "x", ".json") == Path("report.json")

    def test_other_extension_replaced_for_both_format(self):
        assert output_path("report.md", "x", ".json") == Path("report.json")

    def test_dotted_prefix(self):
        assert output_path("out/scan-v1.2", "x", ".md") == Path("out/scan-v1.2.md")

    def test_default(self):
        assert output_path(None, "everse-scan-report.md", ".md") == Path("everse-scan-report.md")


def test_markdown_written_with_extension(repo, tmp_path):
    prefix = tmp_path / "lowfat-report"
    assert main([str(repo), "-o", str(prefix)]) == 0
    assert (tmp_path / "lowfat-report.md").exists()
    assert not prefix.exists()


def test_both_formats_from_prefix(repo, tmp_path):
    prefix = tmp_path / "scan"
    assert main([str(repo), "--format", "both", "-o", str(prefix)]) == 0
    assert json.loads((tmp_path / "scan.json").read_text())["repo_name"] == "repo"
    assert (tmp_path / "scan.md").exists()


class TestErrors:
    """Regression #11: a failed clone printed a raw Python traceback."""

    def test_failed_clone_is_a_clean_error(self, monkeypatch, capsys):
        def fake_run(*a, **kw):
            raise subprocess.CalledProcessError(128, a[0], stderr="fatal: repository 'x' not found\n")

        monkeypatch.setattr(cli.subprocess, "run", fake_run)
        assert main(["https://example.org/nope/missing.git"]) == 1
        err = capsys.readouterr().err
        assert "could not clone" in err
        assert "repository 'x' not found" in err
        assert "Traceback" not in err

    def test_missing_git(self, monkeypatch, tmp_path):
        def fake_run(*a, **kw):
            raise FileNotFoundError("git")

        monkeypatch.setattr(cli.subprocess, "run", fake_run)
        with pytest.raises(CliError, match="git is not installed"):
            clone_repo("https://example.org/r.git", tmp_path / "r")

    def test_clone_timeout(self, monkeypatch, tmp_path):
        def fake_run(*a, **kw):
            raise subprocess.TimeoutExpired(a[0], 1)

        monkeypatch.setattr(cli.subprocess, "run", fake_run)
        with pytest.raises(CliError, match="aborted"):
            clone_repo("https://example.org/r.git", tmp_path / "r")

    def test_missing_path(self, capsys):
        assert main(["/definitely/not/here"]) == 1
        assert "does not exist" in capsys.readouterr().err

    def test_file_instead_of_directory(self, tmp_path, capsys):
        f = tmp_path / "file.txt"
        f.write_text("x")
        assert main([str(f)]) == 1
        assert "not a directory" in capsys.readouterr().err

    def test_missing_baseline_checked_before_scan(self, repo, capsys):
        assert main([str(repo), "--diff", "nope.json"]) == 1
        assert "not found" in capsys.readouterr().err


class TestIntegrations:
    """Regression #12: '--use <name>' switched on all integrations."""

    def test_parse(self):
        assert _parse_integrations(None) is None
        assert _parse_integrations([]) == set(INTEGRATIONS)
        assert _parse_integrations(["cffconvert"]) == {"cffconvert"}
        assert _parse_integrations(["howfairis,codemeta"]) == {"howfairis", "codemeta"}
        assert _parse_integrations(["all"]) == set(INTEGRATIONS)

    def test_unknown_name_rejected(self, repo, capsys):
        assert main([str(repo), "--use", "fairness", "--format", "json"]) == 1
        assert "unknown integration 'fairness'" in capsys.readouterr().err

    def test_only_named_integration_runs(self, repo):
        base = {c.name for c in scan_repo(str(repo)).checks}
        only_cff = {c.name for c in scan_repo(str(repo), integrations={"cffconvert"}).checks} - base
        all_int = {c.name for c in scan_repo(str(repo), integrations=set(INTEGRATIONS)).checks} - base
        assert len(only_cff) == 1
        assert len(all_int) > len(only_cff)

    def test_cli_use_single(self, repo, capsys):
        main([str(repo), "--format", "json"])
        n_base = json.loads(capsys.readouterr().out)["summary"]["total"]
        main([str(repo), "--format", "json", "--use", "codemeta"])
        assert json.loads(capsys.readouterr().out)["summary"]["total"] == n_base + 1
