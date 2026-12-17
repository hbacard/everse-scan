"""C/C++ support: regressions found on fmt, nlohmann/json, libgit2, jq, redis, curl and abseil."""

from pathlib import Path

import pytest

from everse_scan.checks.packaging import check_packaging
from everse_scan.checks.tests import check_tests
from everse_scan.models import CheckStatus


def _write(repo: Path, rel: str, content: str = "") -> None:
    f = repo / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content)


@pytest.mark.parametrize(
    ("files", "framework"),
    [
        # fmt: test/format-test.cc + bundled googletest
        (
            {"test/format-test.cc": '#include "gtest/gtest.h"\n', "test/CMakeLists.txt": "add_test(x y)\n"},
            "Google Test",
        ),
        # nlohmann/json: tests/src/unit-*.cpp with doctest
        ({"tests/src/unit-algorithms.cpp": '#include "doctest_compatibility.h"\n'}, "doctest"),
        # libgit2: clar
        ({"tests/libgit2/core/buffer.c": '#include "clar_libgit2.h"\n'}, "clar"),
        # jq: shell-driven tests registered with Automake
        (
            {"tests/jqtest": "", "tests/base64.test": "", "Makefile.am": "TESTS = tests/base64.test\n"},
            "Automake (make check)",
        ),
        # redis: Tcl suite driven by ./runtest
        ({"tests/unit/type/list.tcl": "start_server {}\n", "runtest": "#!/bin/sh\n"}, "Tcl test suite"),
        # Catch2
        ({"tests/test_main.cpp": "#include <catch2/catch_test_macros.hpp>\n"}, "Catch2"),
    ],
)
def test_cpp_frameworks(tmp_path, files, framework):
    _write(tmp_path, "src/lib.c", "int f(void){return 0;}\n")
    for rel, content in files.items():
        _write(tmp_path, rel, content)
    result = check_tests(str(tmp_path), "C/C++")
    assert result.status == CheckStatus.PASS, result.message
    assert framework in result.message


def test_cmake_version_and_install_in_subdir(tmp_path):
    """libgit2: install() rules live in src/libgit2/CMakeLists.txt."""
    _write(tmp_path, "CMakeLists.txt", "project(libgit2 VERSION 1.9.0 LANGUAGES C)\nadd_subdirectory(src)\n")
    _write(tmp_path, "src/libgit2/CMakeLists.txt", "install(TARGETS libgit2package)\n")
    result = check_packaging(str(tmp_path), "C/C++")
    assert result.status == CheckStatus.PASS
    assert "install rules=True" in " ".join(result.details)


def test_autotools_packaging(tmp_path):
    """jq: configure.ac + pkg-config template was 'No packaging configuration found'."""
    _write(tmp_path, "configure.ac", "AC_INIT([jq],[jq_version],[https://github.com/jqlang/jq/issues])\n")
    _write(tmp_path, "libjq.pc.in", "Name: libjq\n")
    assert check_packaging(str(tmp_path), "C/C++").status == CheckStatus.PASS


def test_makefile_only_is_partial_not_missing(tmp_path):
    """redis: a Makefile with an install target is minimal packaging, not 'none'."""
    _write(tmp_path, "Makefile", "all:\n\tcc x.c\n\ninstall: all\n\tcp redis /usr/local/bin\n")
    assert check_packaging(str(tmp_path), "C/C++").status == CheckStatus.WARN


def test_meson_and_bazel(tmp_path):
    _write(tmp_path, "meson.build", "project('nlohmann_json', 'cpp', version : '3.12.0')\n")
    _write(tmp_path, "MODULE.bazel", 'module(name = "nlohmann_json", version = "3.12.0")\n')
    assert check_packaging(str(tmp_path), "C/C++").status == CheckStatus.PASS
