"""Tests for test-framework detection beyond pytest."""

from pathlib import Path

from everse_scan.checks.tests import check_tests
from everse_scan.models import CheckStatus


def _write(repo: Path, rel: str, content: str = "") -> None:
    f = repo / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content)


def test_django_runner_via_tox(tmp_path):
    """Regression: lowFAT runs `manage.py test` from tox/CI; it was reported as 'no framework'."""
    _write(tmp_path, "manage.py", "import django\n")
    _write(tmp_path, "app/test_models.py", "from django.test import TestCase\n")
    _write(tmp_path, "tox.ini", "[testenv]\ncommands =\n    coverage run --source=app manage.py test\n")
    result = check_tests(str(tmp_path), "Python")
    assert result.status == CheckStatus.PASS
    assert "Django test runner" in result.message
    assert any("coverage" in d and "none" not in d for d in result.details)


def test_django_runner_from_imports_only(tmp_path):
    _write(tmp_path, "manage.py")
    _write(tmp_path, "app/tests.py", "from django.test import TestCase\n")
    assert "Django" in check_tests(str(tmp_path), "Python").message


def test_unittest_from_imports(tmp_path):
    _write(tmp_path, "tests/test_core.py", "import unittest\n\nclass T(unittest.TestCase):\n    pass\n")
    result = check_tests(str(tmp_path), "Python")
    assert result.status == CheckStatus.PASS
    assert "unittest" in result.message


def test_pytest_declared_in_ci(tmp_path):
    _write(tmp_path, "tests/test_core.py", "def test_x():\n    assert True\n")
    _write(tmp_path, ".github/workflows/ci.yml", "jobs:\n  t:\n    steps:\n      - run: python -m pytest\n")
    assert "pytest" in check_tests(str(tmp_path), "Python").message


def test_pytest_django(tmp_path):
    _write(tmp_path, "manage.py")
    _write(tmp_path, "app/test_views.py", "from django.test import Client\n")
    _write(tmp_path, "requirements-dev.txt", "pytest-django==4.8\n")
    assert "pytest-django" in check_tests(str(tmp_path), "Python").message


def test_undeclared_runner_still_warns(tmp_path):
    _write(tmp_path, "tests/test_core.py", "def test_x():\n    assert True\n")
    result = check_tests(str(tmp_path), "Python")
    assert result.status == CheckStatus.WARN
