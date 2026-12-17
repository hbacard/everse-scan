"""Cross-language checks: regressions found on C/C++, Rust and Java repositories."""

from pathlib import Path

import pytest

from everse_scan.checks.cicd import check_cicd
from everse_scan.checks.documentation import check_documentation
from everse_scan.checks.license import _detect_spdx, check_license
from everse_scan.checks.packaging import check_packaging
from everse_scan.checks.security import find_secrets
from everse_scan.checks.structure import check_structure
from everse_scan.models import CheckStatus


def _write(repo: Path, rel: str, content: str = "x") -> None:
    f = repo / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content)


class TestStructure:
    def test_maven_layout(self, tmp_path):
        """commons-lang: src/main/java + src/test/java."""
        _write(tmp_path, "pom.xml")
        _write(tmp_path, "src/main/java/A.java")
        _write(tmp_path, "src/test/java/ATest.java")
        result = check_structure(str(tmp_path))
        assert "Tests: src/test" in result.details

    def test_multi_module(self, tmp_path):
        """guava: guava/, guava-tests/ modules was 'Flat structure'."""
        _write(tmp_path, "guava/pom.xml")
        _write(tmp_path, "guava-tests/pom.xml")
        _write(tmp_path, "docs/index.md")
        assert check_structure(str(tmp_path)).status == CheckStatus.PASS

    def test_code_only_folder_and_colocated_tests(self, tmp_path):
        """abseil: absl/ with *_test.cc next to the code was 'Flat structure'."""
        for sub in ("base", "strings", "container"):
            _write(tmp_path, f"absl/{sub}/x.cc")
            _write(tmp_path, f"absl/{sub}/x_test.cc")
        result = check_structure(str(tmp_path))
        assert result.status != CheckStatus.FAIL
        assert "Tests: colocated with sources" in result.details

    def test_go_module_root(self, tmp_path):
        _write(tmp_path, "go.mod", "module github.com/x/y\n")
        _write(tmp_path, "app.go")
        _write(tmp_path, "app_test.go")
        assert "Source code directories: module root (Go convention)" in check_structure(str(tmp_path)).details


class TestDocumentation:
    def test_plain_comments_are_not_docs(self, tmp_path):
        _write(tmp_path, "src/a.c", "// helper\n" * 50)
        assert "Documentation comments found: 0" in check_documentation(str(tmp_path), "C/C++").details

    def test_rustdoc_comments(self, tmp_path):
        _write(tmp_path, "src/lib.rs", "//! Crate docs\n" + "/// Adds numbers.\npub fn f() {}\n" * 6)
        assert "Documentation comments found: 7" in check_documentation(str(tmp_path), "Rust").details

    def test_doxyfile_in_docs(self, tmp_path):
        _write(tmp_path, "docs/Doxyfile", "PROJECT_NAME = x\n")
        assert "Doc site configs: Doxygen" in check_documentation(str(tmp_path), "C/C++").details

    def test_sphinx_in_docs_dir(self, tmp_path):
        _write(tmp_path, "docs/conf.py", "project = 'x'\n")
        assert "Sphinx" in " ".join(check_documentation(str(tmp_path), "Python").details)


class TestCILint:
    def test_cargo_clippy_counts_as_lint(self, tmp_path):
        """ripgrep/tokio: 'cargo clippy' / 'cargo fmt --check' jobs were not seen as linting."""
        _write(tmp_path, ".github/workflows/ci.yml", "steps:\n  - run: cargo test\n  - run: cargo clippy\n")
        assert "Lint job: yes" in check_cicd(str(tmp_path)).details

    def test_doclint_is_not_lint(self, tmp_path):
        _write(tmp_path, ".github/workflows/ci.yml", "steps:\n  - run: make test -Ddoclint=all\n")
        assert "Lint job: no" in check_cicd(str(tmp_path)).details

    def test_maven_bound_linters(self, tmp_path):
        """commons-lang: checkstyle/spotbugs/pmd run through the Maven default goal."""
        _write(tmp_path, ".github/workflows/maven.yml", "steps:\n  - run: mvn --batch-mode\n")
        _write(
            tmp_path,
            "pom.xml",
            "<project><build><plugins><plugin><artifactId>maven-checkstyle-plugin"
            "</artifactId></plugin></plugins></build></project>",
        )
        result = check_cicd(str(tmp_path))
        assert result.status == CheckStatus.PASS
        assert any("via build: Checkstyle" in d for d in result.details)


def test_rust_workspace_with_member_versions(tmp_path):
    """tokio: workspace without [workspace.package]; each crate declares its version."""
    _write(tmp_path, "Cargo.toml", '[workspace]\nmembers = ["tokio", "tokio-util"]\n')
    _write(tmp_path, "tokio/Cargo.toml", '[package]\nname = "tokio"\nversion = "1.48.0"\n')
    _write(tmp_path, "tokio-util/Cargo.toml", '[package]\nname = "tokio-util"\nversion = "0.7.16"\n')
    assert check_packaging(str(tmp_path), "Rust").status == CheckStatus.PASS


class TestLicense:
    GPL2 = "GNU GENERAL PUBLIC LICENSE\n                       Version 2, June 1991\n"
    LIBGIT2 = (
        " Note that the only valid version of the GPL is v2\n LINKING EXCEPTION\n"
        + GPL2
        + "\n" * 50
        + "Permission is hereby granted, free of charge"
    )
    REDIS = (
        "subject to your choice of: (a) the Redis Source Available License v2 (RSALv2); or (b) the "
        "Server Side Public License v1 (SSPLv1); or (c) the GNU Affero General Public License v3 (AGPLv3)."
    )
    CURL = (
        "COPYRIGHT AND PERMISSION NOTICE\n\nCopyright (c) 1996 - 2026, Daniel Stenberg\n"
        "Permission to use, copy, modify, and distribute this software for any purpose"
    )
    IMAGEJ = "ImageJ ... this software is not subject to copyright protection and is in the public domain."
    LGPL3 = "GNU LESSER GENERAL PUBLIC LICENSE\n Version 3, 29 June 2007\n GNU General Public License"

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            (LIBGIT2, "GPL-2.0 WITH linking exception"),
            (REDIS, "RSALv2 OR SSPL-1.0 OR AGPL-3.0"),
            (CURL, "curl"),
            (IMAGEJ, "Public domain"),
            (GPL2, "GPL-2.0"),
            (LGPL3, "LGPL-3.0"),
            ("Redistribution and use in source and binary forms ... Neither the name of", "BSD-3-Clause"),
            ("Redistribution and use in source and binary forms, with or without modification", "BSD-2-Clause"),
        ],
    )
    def test_identification(self, text, expected):
        assert _detect_spdx(text) == expected

    def test_license_dot_mit(self, tmp_path):
        """nlohmann/json: LICENSE.MIT was reported as 'No license information found'."""
        _write(tmp_path, "LICENSE.MIT", "MIT License\n\nPermission is hereby granted, free of charge")
        assert check_license(str(tmp_path)).status == CheckStatus.PASS

    def test_manifest_expression(self, tmp_path):
        _write(tmp_path, "COPYING", "This project is dual-licensed under the Unlicense and MIT.\n")
        _write(tmp_path, "Cargo.toml", '[package]\nname = "rg"\nlicense = "Unlicense OR MIT"\n')
        assert "Unlicense OR MIT" in check_license(str(tmp_path)).message


class TestSecretKeysNotValues:
    def test_property_names(self, tmp_path):
        """commons-lang / JabRef: constants holding property *names* were flagged as passwords."""
        _write(
            tmp_path,
            "src/main/java/A.java",
            'String JAVA_NET_SOCKS_PASSWORD = "java.net.socks.password";\n'
            'String SHARED_DATABASE_PASSWORD = "sharedDatabasePassword";\n',
        )
        assert find_secrets(tmp_path) == []

    def test_comment_examples_and_known_fakes(self, tmp_path):
        _write(tmp_path, "src/db.rs", "/// e.g. `user=me password='p w'`\nlet s = \"password='hunter2'\";\n")
        assert find_secrets(tmp_path) == []
