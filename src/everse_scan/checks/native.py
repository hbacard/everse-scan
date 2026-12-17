"""Helpers for C/C++ projects: build systems, test harnesses and packaging metadata."""

from __future__ import annotations

import re
from pathlib import Path

_IGNORE = {".git", "build", "cmake-build-debug", "cmake-build-release", "node_modules", "third_party", "vendor", "deps"}


def _read(p: Path, limit: int = 300_000) -> str:
    try:
        return p.read_text(errors="ignore")[:limit]
    except OSError:
        return ""


def _find(path: Path, names: tuple[str, ...], limit: int = 200) -> list[Path]:
    found: list[Path] = []
    for name in names:
        for p in path.rglob(name):
            if not (_IGNORE & set(p.relative_to(path).parts[:-1])):
                found.append(p)
                if len(found) >= limit:
                    return found
    return found


def build_text(path: Path) -> str:
    """CMake, Meson, Bazel, Automake/Autoconf and Makefile content (root and subdirectories)."""
    files = _find(path, ("CMakeLists.txt", "meson.build", "BUILD", "BUILD.bazel", "Makefile.am"))
    files += [
        path / n for n in ("configure.ac", "configure.in", "Makefile", "GNUmakefile", "MODULE.bazel", "WORKSPACE")
    ]
    return "\n".join(_read(f, 100_000) for f in files)


# (label, regex on build files + CI + test sources), most specific first
_FRAMEWORKS = [
    ("Google Test", r"\bgtest\b|GTest::|gmock|googletest|gtest/gtest\.h"),
    ("Catch2", r"catch2|Catch2::|catch\.hpp|catch_amalgamated"),
    ("doctest", r"\bdoctest"),
    ("Boost.Test", r"boost/test/|Boost::unit_test_framework"),
    ("clar", r"\bclar(_\w+)?\.h|\bclar\b|clar_suite"),
    ("CMocka", r"cmocka"),
    ("Unity", r"\bunity\.h\b|ThrowTheSwitch"),
    ("Check", r"<check\.h>|\bcheck_suite\b"),
    ("Criterion", r"criterion/criterion\.h"),
    ("Bazel cc_test", r"\bcc_test\s*\("),
    ("Meson test", r"\btest\s*\(\s*'[^']+'\s*,"),
    ("CTest", r"\benable_testing\s*\(|\badd_test\s*\("),
    ("Automake (make check)", r"^\s*TESTS\s*\+?=|\bmake (-\S+ )*check\b"),
]
_CUSTOM_HARNESS = [
    ("custom harness (runtests.pl)", r"runtests\.pl"),
    ("Tcl test suite", r"test_helper\.tcl|\./runtest\b"),
    ("make test", r"^test:|\bmake (-\S+ )*test\b"),
]


def test_framework(path: Path, test_files: list[str], ci_text: str = "") -> str | None:
    text = build_text(path) + "\n" + ci_text
    samples = "\n".join(_read(Path(f), 8_000) for f in test_files[:40])
    for label, pattern in _FRAMEWORKS:
        if re.search(pattern, text, re.MULTILINE) or (
            label not in ("CTest", "Automake (make check)", "Meson test", "Bazel cc_test")
            and re.search(pattern, samples)
        ):
            return label
    for label, pattern in _CUSTOM_HARNESS:
        if re.search(pattern, text, re.MULTILINE) or (label == "Tcl test suite" and (path / "runtest").exists()):
            return label
    return None


def packaging_info(path: Path) -> tuple[list[str], int, list[str]]:
    """Return (files found, score 0-3, details) for native build/packaging metadata."""
    found: list[str] = []
    details: list[str] = []
    has_version = False
    has_install = False

    cmake = _read(path / "CMakeLists.txt")
    if cmake:
        found.append("CMakeLists.txt")
        # Version in project(), or computed into a <NAME>_VERSION variable / target VERSION property
        v = bool(
            re.search(r"project\s*\([^)]*\bVERSION\b", cmake, re.IGNORECASE | re.DOTALL)
            or re.search(r"\b(set|string)\s*\(\s*\w*_VERSION\b|\bSOVERSION\b|PROJECT_VERSION", cmake)
        )
        # install() rules usually live in subdirectory CMakeLists.txt files
        all_cmake = "\n".join(_read(f, 100_000) for f in _find(path, ("CMakeLists.txt",), limit=100))
        inst = bool(re.search(r"\binstall\s*\(", all_cmake, re.IGNORECASE))
        has_version |= v
        has_install |= inst
        details.append(f"CMake: project VERSION={v}, install rules={inst}")
    meson = _read(path / "meson.build")
    if meson:
        found.append("meson.build")
        v = bool(re.search(r"project\s*\([^)]*version\s*:", meson, re.DOTALL))
        has_version |= v
        has_install = True  # 'meson install' is built in
        details.append(f"Meson: version={v}")
    autoconf = _read(path / "configure.ac") or _read(path / "configure.in")
    if autoconf:
        found.append("configure.ac")
        m = re.search(r"AC_INIT\s*\(\s*\[?[^,\]]+\]?\s*,\s*\[?([^,\]\)]+)", autoconf)
        v = bool(m and m.group(1).strip())
        has_version |= v
        has_install = True  # Automake generates 'make install'
        details.append(f"Autotools: AC_INIT version={v}")
    bazel = _read(path / "MODULE.bazel")
    if bazel:
        found.append("MODULE.bazel")
        v = bool(re.search(r"module\s*\([^)]*version\s*=", bazel, re.DOTALL))
        has_version |= v
        has_install = True  # a Bazel module is consumable through a registry (e.g. BCR)
        details.append(f"Bazel module: version={v}")
    for f in ("vcpkg.json", "conanfile.py", "conanfile.txt", "xmake.lua"):
        if (path / f).exists():
            found.append(f)
            has_install = True
            details.append(f"{f}: present")
    pkgconfig = sorted(p.name for p in path.glob("*.pc.in"))
    if pkgconfig:
        found.append(pkgconfig[0])
        has_install = True
        details.append(f"pkg-config template: {', '.join(pkgconfig)}")
    if not found:
        make = _read(path / "Makefile")
        if make:
            found.append("Makefile")
            has_install = bool(re.search(r"^install:", make, re.MULTILINE))
            details.append(f"Makefile only: install target={has_install}")
    if not has_version and ((path / "VERSION").exists() or (path / "version.txt").exists()):
        has_version = True
    score = (1 if found else 0) + has_version + has_install
    return found, score, details
