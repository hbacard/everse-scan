"""Helpers for JVM projects (Maven / Gradle), shared by several checks."""

from __future__ import annotations

import re
from pathlib import Path

MAVEN = "pom.xml"
GRADLE_FILES = ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")
_MAX_FILES = 80


def _read(p: Path) -> str:
    try:
        return p.read_text(errors="ignore")[:400_000]
    except OSError:
        return ""


def is_maven(path: Path) -> bool:
    return (path / MAVEN).is_file()


def is_gradle(path: Path) -> bool:
    return any((path / f).is_file() for f in GRADLE_FILES)


def build_files(path: Path) -> list[Path]:
    """Root and module build files (one or two levels deep), Gradle convention plugins and version catalog."""
    names = (MAVEN, *GRADLE_FILES)
    files = [path / n for n in names if (path / n).is_file()]
    for pattern in ("*/" + n for n in names):
        files += sorted(path.glob(pattern))
    for pattern in ("*/*/" + n for n in names):
        files += sorted(path.glob(pattern))
    for extra in ("gradle/libs.versions.toml", "gradle.properties"):
        if (path / extra).is_file():
            files.append(path / extra)
    for logic in ("buildSrc", "build-logic"):
        if (path / logic).is_dir():
            files += sorted((path / logic).rglob("*.gradle.kts"))[:30]
            files += sorted((path / logic).rglob("*.gradle"))[:30]
    seen: list[Path] = []
    for f in files:
        if f not in seen and ".git" not in f.parts:
            seen.append(f)
    return seen[:_MAX_FILES]


def build_text(path: Path) -> str:
    return "\n".join(_read(f) for f in build_files(path))


def maven_coordinates(path: Path) -> dict[str, bool]:
    """groupId/artifactId/version of the root pom (outside <parent> and <dependencies>)."""
    pom = re.sub(
        r"<parent>.*?</parent>|<dependencies>.*?</dependencies>|<build>.*?</build>",
        "",
        _read(path / MAVEN),
        flags=re.DOTALL,
    )
    return {
        "group": "<groupId>" in pom or "<parent>" in _read(path / MAVEN),
        "artifact": "<artifactId>" in pom,
        "version": "<version>" in pom or "<parent>" in _read(path / MAVEN),
    }


def gradle_coordinates(path: Path) -> dict[str, bool]:
    # Coordinates are often declared per module (e.g. jabgui/build.gradle.kts) rather than at the root
    gradle = [f for f in build_files(path) if f.name.startswith(("build.gradle", "settings.gradle"))]
    text = "\n".join(_read(f) for f in gradle) + _read(path / "gradle.properties")
    versioned_by_tool = any((path / f).exists() for f in ("GitVersion.yml", "version.txt", "VERSION"))
    return {
        "group": bool(re.search(r"^\s*group\s*[=:]", text, re.MULTILINE)),
        "artifact": bool(re.search(r"rootProject\.name|archivesBaseName|artifactId", text)),
        "version": bool(re.search(r"^\s*version\s*[=:]", text, re.MULTILINE)) or versioned_by_tool,
    }


def test_framework(path: Path) -> str | None:
    text = build_text(path).lower()
    if not text:
        return None
    if "junit-jupiter" in text or "junit5" in text or "junit-bom" in text or "usejunitplatform" in text:
        return "JUnit 5"
    if "testng" in text:
        return "TestNG"
    if "spock-core" in text:
        return "Spock"
    if re.search(r"<artifactid>junit</artifactid>|['\"]junit:junit", text):
        return "JUnit 4"
    if "kotest" in text:
        return "Kotest"
    return None
