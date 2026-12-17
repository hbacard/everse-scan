"""Tests for README quality detection."""

from everse_scan.checks.readme import check_readme, find_docs_links, has_badges
from everse_scan.models import CheckStatus

LOWFAT_README = """# Software Sustainability Institute's low effort Fellowship Administration Tool

[![Build Status](https://travis-ci.org/softwaresaved/lowfat.svg?branch=master)](https://travis-ci.org/softwaresaved/lowfat)

Software Sustainability Institute internal tool to administrate the Fellowship
programme.

**All documentation is available on https://softwaresaved.github.io/lowfat/.**
"""


class TestBadges:
    def test_linked_markdown_badge(self):
        """Regression: `[![` badges were missed because the check looked for `![[`."""
        assert has_badges(LOWFAT_README)

    def test_shields_and_actions(self):
        assert has_badges("![CI](https://github.com/o/r/actions/workflows/ci.yml/badge.svg)")
        assert has_badges("![PyPI](https://img.shields.io/pypi/v/x)")

    def test_rst_and_html_badges(self):
        assert has_badges(".. image:: https://codecov.io/gh/o/r/branch/main/graph/badge.svg\n")
        assert has_badges('<img src="https://img.shields.io/badge/license-MIT-blue">')

    def test_plain_image_is_not_a_badge(self):
        assert not has_badges("![screenshot](docs/screenshot.png)")


class TestDocsDelegation:
    def test_docs_link_detected(self):
        assert find_docs_links(LOWFAT_README) == ["https://softwaresaved.github.io/lowfat/"]

    def test_readthedocs_link(self):
        assert find_docs_links("See https://mypkg.readthedocs.io/en/latest/ for details.")

    def test_lowfat_readme_is_not_a_failure(self, tmp_path):
        """Regression: README linking to a full docs site failed for missing install/usage sections."""
        (tmp_path / "README.md").write_text(LOWFAT_README)
        result = check_readme(str(tmp_path))
        assert result.status == CheckStatus.WARN  # only the license mention is missing
        assert "Add an 'Installation' section" not in result.recommendations
        assert any("delegated to external documentation" in d for d in result.details)
        assert "Badges present" in result.details

    def test_install_word_in_prose_is_not_a_section(self, tmp_path):
        (tmp_path / "README.md").write_text("# Tool\n\n" + "This tool is hard to install on Windows. " * 5)
        result = check_readme(str(tmp_path))
        assert "Installation instructions missing" in result.details

    def test_rst_readme_sections(self, tmp_path):
        (tmp_path / "README.rst").write_text(
            "Tool\n====\n\n" + "A description of the tool. " * 6 + "\n\nInstallation\n------------\n\n"
            "pip install tool\n\nUsage\n-----\n\ntool run\n\nLicense: BSD\n"
        )
        assert check_readme(str(tmp_path)).status == CheckStatus.PASS

    def test_lowercase_readme_found(self, tmp_path):
        (tmp_path / "readme.md").write_text("# x\n")
        assert "readme.md" in check_readme(str(tmp_path)).message
