"""Shared detection of developer tooling (linters, formatters) across languages.

Tools are found either through their dedicated configuration file or through a
mention in the files where projects usually run them: CI workflows, Makefile,
task runners, pre-commit hooks and package manifests.
"""

from __future__ import annotations

import re
from pathlib import Path

_TOOLING_FILES = [
    "Makefile",
    "makefile",
    "GNUmakefile",
    "justfile",
    "Justfile",
    "Taskfile.yml",
    "Taskfile.yaml",
    ".pre-commit-config.yaml",
    "tox.ini",
    "noxfile.py",
    "package.json",
    "pyproject.toml",
    "setup.cfg",
    "Cargo.toml",
    "Directory.Build.props",
    ".gitlab-ci.yml",
    ".travis.yml",
    "azure-pipelines.yml",
    ".circleci/config.yml",
    "magefile.go",
    # Lint configurations can enable formatters (e.g. golangci-lint v2 "formatters:" section)
    ".golangci.yml",
    ".golangci.yaml",
    ".golangci.toml",
    ".pre-commit-config.yml",
    "lefthook.yml",
    ".lefthook.yml",
]

# tool -> (kind, config files, regex searched in tooling files)
TOOLS: dict[str, tuple[str, list[str], str | None]] = {
    # Python
    "ruff": ("both", ["ruff.toml", ".ruff.toml"], r"\bruff\b"),
    "black": ("formatter", [".black"], r"psf/black|\bblack (--check|--diff|\.|src)"),
    "mypy": ("linter", [".mypy.ini", "mypy.ini"], r"\bmypy\b"),
    "flake8": ("linter", [".flake8"], r"\bflake8\b"),
    "pylint": ("linter", [".pylintrc", "pylintrc"], r"\bpylint\b"),
    # JavaScript / TypeScript
    "eslint": (
        "linter",
        [
            ".eslintrc",
            ".eslintrc.js",
            ".eslintrc.cjs",
            ".eslintrc.json",
            ".eslintrc.yml",
            "eslint.config.js",
            "eslint.config.mjs",
            "eslint.config.cjs",
            "eslint.config.ts",
        ],
        r"\beslint\b",
    ),
    "biome": ("both", ["biome.json", "biome.jsonc"], r"@biomejs|\bbiome (check|lint|format)"),
    "prettier": (
        "formatter",
        [
            ".prettierrc",
            ".prettierrc.json",
            ".prettierrc.yml",
            ".prettierrc.yaml",
            ".prettierrc.js",
            "prettier.config.js",
            "prettier.config.mjs",
            ".prettierrc.cjs",
        ],
        r"\bprettier\b",
    ),
    # C / C++
    "clang-tidy": ("linter", [".clang-tidy"], r"clang-tidy"),
    "clang-format": ("formatter", [".clang-format"], r"clang-format"),
    # R / Julia
    "lintr": ("linter", [".lintr"], None),
    "styler": ("formatter", [], r"\bstyler\b"),
    "JuliaFormatter": ("formatter", [".JuliaFormatter.toml"], r"JuliaFormatter"),
    # Go
    "golangci-lint": (
        "linter",
        [".golangci.yml", ".golangci.yaml", ".golangci.toml", ".golangci.json"],
        r"golangci",
    ),
    "go vet": ("linter", [], r"\bgo vet\b|\bstaticcheck\b"),
    "gofmt": ("formatter", [], r"\bgofmt\b|\bgofumpt\b|\bgoimports\b|\bgo fmt\b"),
    # Rust
    "clippy": ("linter", ["clippy.toml", ".clippy.toml"], r"\bclippy\b"),
    "rustfmt": ("formatter", ["rustfmt.toml", ".rustfmt.toml"], r"\brustfmt\b|\bcargo fmt\b"),
    # C# / .NET
    ".NET analyzers": (
        "linter",
        [".globalconfig"],
        r"EnableNETAnalyzers|AnalysisLevel|AnalysisMode|StyleCop\.Analyzers|Roslynator|TreatWarningsAsErrors",
    ),
    "dotnet format": ("formatter", [], r"dotnet[- ]format|\bcsharpier\b"),
    # Java / Kotlin (Maven and Gradle plugins)
    "Checkstyle": ("linter", ["checkstyle.xml", "config/checkstyle/checkstyle.xml"], r"checkstyle"),
    "SpotBugs": ("linter", ["spotbugs-exclude.xml"], r"spotbugs"),
    "PMD": ("linter", [], r"maven-pmd-plugin|\bpmd\b"),
    "Error Prone": ("linter", [], r"error_prone|errorprone"),
    "OpenRewrite": ("linter", [], r"rewrite-static-analysis"),
    "detekt": ("linter", ["detekt.yml"], r"\bdetekt\b"),
    "ktlint": ("both", [], r"\bktlint\b"),
    "Spotless": ("formatter", [], r"spotless"),
    "google-java-format": ("formatter", [], r"google-java-format|googleJavaFormat|palantir-java-format"),
    # Shell
    "shellcheck": ("linter", [".shellcheckrc"], r"\bshellcheck\b"),
}

LINTERS = {t for t, (k, _, _) in TOOLS.items() if k in ("linter", "both")}
FORMATTERS = {t for t, (k, _, _) in TOOLS.items() if k in ("formatter", "both")}

# Formatter + linter recommendations per language
RECOMMENDED = {
    "Python": ("ruff", "ruff format or black"),
    "JavaScript/TypeScript": ("eslint or biome", "prettier or biome"),
    "C/C++": ("clang-tidy", "clang-format"),
    "R": ("lintr", "styler"),
    "Julia": ("JET.jl", "JuliaFormatter"),
    "Go": ("golangci-lint", "gofmt (enforce it in CI, e.g. via golangci-lint)"),
    "Rust": ("clippy (cargo clippy in CI)", "rustfmt (cargo fmt --check in CI)"),
    "C#": (".NET analyzers (EnableNETAnalyzers / AnalysisLevel)", "dotnet format"),
    "Java": ("Checkstyle, SpotBugs or Error Prone", "Spotless with google-java-format"),
    "Kotlin": ("detekt", "ktlint"),
}


def _read(p: Path) -> str:
    try:
        return p.read_text(errors="ignore")[:300_000]
    except OSError:
        return ""


def tooling_text(path: Path) -> str:
    """Concatenated content of CI, task runner, hook and manifest files."""
    texts = [_read(path / f) for f in _TOOLING_FILES]
    for ci_dir in (path / ".github" / "workflows", path / ".gitlab" / "ci"):
        if ci_dir.is_dir():
            texts += [_read(p) for p in sorted(ci_dir.glob("*.y*ml"))]
    # .NET: analyzer settings usually live in project files
    for proj in list(path.glob("*.csproj"))[:20] + list(path.glob("src/*/*.csproj"))[:20]:
        texts.append(_read(proj))
    # JVM: plugins are declared in pom.xml / build.gradle(.kts), modules and build logic
    from everse_scan.checks.jvm import build_text

    texts.append(build_text(path))
    return "\n".join(texts)


def detect_tools(path: Path) -> list[str]:
    """Return the linters/formatters configured or run in the repository, in a stable order."""
    text = tooling_text(path)
    found: list[str] = []
    for tool, (_, configs, pattern) in TOOLS.items():
        if any((path / c).exists() for c in configs) or (pattern and re.search(pattern, text)):
            found.append(tool)
    # pyproject [tool.x] sections
    pp = _read(path / "pyproject.toml").lower()
    for tool in ("ruff", "black", "mypy", "pylint"):
        if f"[tool.{tool}" in pp and tool not in found:
            found.append(tool)
    return found
