"""Tests for secret detection: false positives must not raise critical alerts."""

from pathlib import Path

from everse_scan.checks.security import check_security, find_secrets, is_test_path
from everse_scan.models import CheckStatus


def _write(repo: Path, rel: str, content: str) -> None:
    f = repo / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content)


class TestIsTestPath:
    def test_test_files(self):
        assert is_test_path(Path("lowfat/test_fundrequest.py"))
        assert is_test_path(Path("pkg/models_test.py"))
        assert is_test_path(Path("tests/helpers.py"))
        assert is_test_path(Path("src/app/__tests__/login.js"))
        assert is_test_path(Path("web/login.spec.ts"))
        assert is_test_path(Path("conftest.py"))

    def test_regular_files(self):
        assert not is_test_path(Path("lowfat/settings.py"))
        assert not is_test_path(Path("src/attestation.py"))
        assert not is_test_path(Path("contest/app.py"))


class TestSecretDetection:
    def test_dummy_password_in_test_file_is_not_critical(self, tmp_path):
        """Regression: lowFAT test login (password="12345!!") was flagged as critical."""
        _write(tmp_path, "lowfat/test_fundrequest.py", 'self.client.login(username="u", password="12345!!")\n')
        result = check_security(str(tmp_path))
        assert result.status != CheckStatus.FAIL
        assert "CRITICAL" not in result.message
        assert not any("Rotate" in r for r in result.recommendations)
        assert any("test code" in d for d in result.details)

    def test_placeholder_password_ignored(self, tmp_path):
        _write(tmp_path, "app/config.py", 'password = "changeme"\nDB_PASSWORD = "<your-password>"\n')
        assert find_secrets(tmp_path) == []

    def test_generic_password_in_code_is_warning(self, tmp_path):
        _write(tmp_path, "app/db.py", 'connect(user="admin", password="S3cr3t-Pr0d")\n')
        result = check_security(str(tmp_path))
        assert result.status == CheckStatus.WARN
        assert "verify" in result.message
        assert any("app/db.py:1" in d for d in result.details)

    def test_real_token_is_critical(self, tmp_path):
        _write(tmp_path, "deploy.sh", "export AWS_KEY=AKIAQ7R3XK2M9PLT4WZN\n")
        result = check_security(str(tmp_path))
        assert result.status == CheckStatus.FAIL
        assert result.message.startswith("CRITICAL")
        assert any("Rotate" in r for r in result.recommendations)

    def test_token_fixtures_in_test_code_not_critical(self, tmp_path):
        """Regression (trivy, Decepticon): secret scanners test themselves with key/token fixtures."""
        _write(tmp_path, "pkg/secret/scanner_test.go", 'c := "GITHUB_PAT=ghp_012345678901234567890123456789abcdef"\n')
        _write(
            tmp_path,
            "tests/unit/test_strings.py",
            'data = b"AKIAQWERTYUIOPASDFGH"\nkey = "-----BEGIN RSA PRIVATE KEY-----"\n',
        )
        result = check_security(str(tmp_path))
        assert result.status != CheckStatus.FAIL
        assert any("test code" in d for d in result.details)

    def test_documented_fake_key_outside_tests_not_critical(self, tmp_path):
        _write(tmp_path, "docs/config.yml", "aws_key: AKIAIOSFODNN7EXAMPLE\n")
        assert check_security(str(tmp_path)).status != CheckStatus.FAIL

    def test_private_key_outside_tests_is_critical(self, tmp_path):
        body = "b3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQAAAAAAAAABAAAAMwAAAAtzc2gtZW"
        _write(tmp_path, "deploy/key.yml", f"key: |\n  -----BEGIN OPENSSH PRIVATE KEY-----\n  {body}\n")
        assert check_security(str(tmp_path)).status == CheckStatus.FAIL

    def test_bare_private_key_header_not_critical(self, tmp_path):
        """Regression (Decepticon): a detector's test case containing only a PEM header string."""
        _write(tmp_path, "runtime/cases.json", '{"input": "-----BEGIN OPENSSH PRIVATE KEY-----",\n "risk": "medium"}\n')
        assert check_security(str(tmp_path)).status != CheckStatus.FAIL

    def test_ignored_dirs_not_scanned(self, tmp_path):
        _write(tmp_path, "node_modules/pkg/index.js", "const k = 'AKIAABCDEFGHIJKLMNOP'\n")
        assert find_secrets(tmp_path) == []
