"""Check: Documentation presence and quality."""

from __future__ import annotations

import os
import re
from pathlib import Path

from everse_scan.models import CheckResult, CheckStatus

DOC_SITE_FILES = {
    "mkdocs.yml": "MkDocs",
    "conf.py": "Sphinx",
    ".readthedocs.yaml": "Read the Docs",
    ".readthedocs.yml": "Read the Docs",
    "docusaurus.config.js": "Docusaurus",
    "docusaurus.config.ts": "Docusaurus",
    "_pkgdown.yml": "pkgdown",
}

# Real projects use docs/, doc/, documentation/ or documentations/
DOC_DIR_NAMES = ("docs", "doc", "documentation", "documentations")


def _find_docs_dir(path: Path) -> Path | None:
    for name in DOC_DIR_NAMES:
        d = path / name
        if d.is_dir():
            return d
    return None


# Documentation comments only (plain // comments are not documentation)
DOCSTRING_PATTERNS = {
    "Python": [r'"""', r"'''"],
    "JavaScript/TypeScript": [r"/\*\*"],
    "R": [r"^\s*#'"],
    "C/C++": [r"/\*\*|/\*!", r"^\s*///?<?\s*[@\\](brief|param|return)|^\s*//!"],
    "Julia": [r'"""'],
    "Rust": [r"^\s*///[^/]", r"^\s*//!"],
    "Go": [r"^// [A-Z][A-Za-z0-9_]* "],  # godoc: a comment starting with the identifier name
    "Java": [r"/\*\*"],
    "Kotlin": [r"/\*\*"],
    "C#": [r"^\s*///\s*<summary>"],
}
DOC_GENERATOR_REC = {
    "Python": "Sphinx or MkDocs",
    "R": "pkgdown",
    "JavaScript/TypeScript": "Docusaurus or TypeDoc",
    "C/C++": "Doxygen (optionally with Sphinx/Breathe)",
    "Rust": "rustdoc (docs.rs) or mdBook",
    "Go": "pkg.go.dev doc comments",
    "Java": "Javadoc (maven-javadoc-plugin)",
    "C#": "DocFX",
    "Julia": "Documenter.jl",
}

SOURCE_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".R",
    ".r",
    ".jl",
    ".c",
    ".cpp",
    ".cc",
    ".cxx",
    ".h",
    ".hpp",
    ".hh",
    ".rs",
    ".go",
    ".java",
    ".kt",
    ".cs",
}


def _count_docstrings(path: Path, language: str | None) -> int:
    patterns = DOCSTRING_PATTERNS.get(language or "Python", [r'"""'])
    count = 0
    ignore_dirs = {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        "dist",
        "build",
        # Generated/build/IDE output that would skew docstring counting
        "doxygen",
        "cmake-build-debug",
        "cmake-build-release",
        ".idea",
    }
    for root, dirs, files in os.walk(path):
        if any(p in ignore_dirs for p in Path(root).parts):
            dirs.clear()
            continue
        for f in files:
            if Path(f).suffix in SOURCE_EXTENSIONS:
                content = (Path(root) / f).read_text(errors="ignore")
                for pattern in patterns:
                    count += len(re.findall(pattern, content, re.MULTILINE))
    return count


def _doc_generators(path: Path) -> list[str]:
    """Documentation generators configured at the root or in the docs directory, plus API doc hosting."""
    found: list[str] = []

    def add(tool: str) -> None:
        if tool not in found:
            found.append(tool)

    locations = [path] + [path / d for d in DOC_DIR_NAMES if (path / d).is_dir()]
    extra = {
        "Doxyfile": "Doxygen",
        "Doxyfile.in": "Doxygen",
        "book.toml": "mdBook",
        "antora.yml": "Antora",
        "typedoc.json": "TypeDoc",
        "docfx.json": "DocFX",
        "make.jl": "Documenter.jl",
    }
    for loc in locations:
        for fname, tool in {**DOC_SITE_FILES, **extra}.items():
            if (loc / fname).exists():
                add(tool)
    build = ""
    for f in ("pom.xml", "build.gradle", "build.gradle.kts"):
        if (path / f).exists():
            build += (path / f).read_text(errors="ignore")
    if "maven-javadoc-plugin" in build or "javadoc" in build.lower():
        add("Javadoc")
    cargo = (path / "Cargo.toml").read_text(errors="ignore") if (path / "Cargo.toml").exists() else ""
    if "documentation =" in cargo or "package.metadata.docs.rs" in cargo:
        add("rustdoc (docs.rs)")
    gomod = (path / "go.mod").read_text(errors="ignore") if (path / "go.mod").exists() else ""
    if re.search(r"^module\s+(github\.com|gitlab\.com|golang\.org|go\.\w+)/", gomod, re.MULTILINE):
        add("pkg.go.dev")
    return found


def check_documentation(repo_path: str, language: str | None = None) -> CheckResult:
    path = Path(repo_path)

    docs_dir = _find_docs_dir(path)
    has_docs_dir = docs_dir is not None
    docs_file_count = 0
    if has_docs_dir:
        assert docs_dir is not None
        docs_file_count = len(list(docs_dir.rglob("*.md")) + list(docs_dir.rglob("*.rst")))

    doc_sites = _doc_generators(path)

    docstring_count = _count_docstrings(path, language)

    readme = path / "README.md"
    has_readme = readme.exists()
    readme_quality = len(readme.read_text(errors="ignore")) if has_readme else 0

    details = [
        f"Documentation dir: {'yes (' + docs_dir.name + '/)' if has_docs_dir else 'no'} ({docs_file_count} files)",
        f"Doc site configs: {', '.join(doc_sites) if doc_sites else 'none'}",
        f"Documentation comments found: {docstring_count}",
        f"README: {'present' if has_readme else 'missing'} ({readme_quality} chars)",
    ]

    score = sum(
        [
            has_docs_dir and docs_file_count > 0,
            bool(doc_sites),
            docstring_count > 5,
            has_readme and readme_quality > 200,
        ]
    )

    if score >= 3:
        status = CheckStatus.PASS
        msg = "Good documentation coverage"
    elif score >= 1:
        status = CheckStatus.WARN
        msg = "Partial documentation"
    else:
        status = CheckStatus.FAIL
        msg = "No documentation found"

    recs = []
    if not has_docs_dir:
        recs.append("Create a documentation directory (docs/ or documentation/)")
    if not doc_sites:
        tool_rec = DOC_GENERATOR_REC.get(language or "", "a documentation generator")
        recs.append(f"Set up {tool_rec} for documentation generation")
    if docstring_count < 5:
        recs.append("Add documentation comments (docstrings, Doxygen, rustdoc, Javadoc...) to the public API")

    return CheckResult(
        name="Documentation",
        status=status,
        message=msg,
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/software_documentation",
        category="quality",
    )
