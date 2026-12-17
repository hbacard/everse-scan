"""Check: README presence and quality."""

from __future__ import annotations

import re
from pathlib import Path

from everse_scan.models import CheckResult, CheckStatus

README_NAMES = ("README.md", "README.rst", "README.txt", "README", "README.markdown")

# Markdown linked image: [![alt](img)](link), Markdown image, reST image directive, HTML <img>
_IMAGE_RE = re.compile(
    r"!\[[^\]]*\]\(\s*<?([^)\s>]+)"  # Markdown image
    r"|\.\.\s+(?:image|figure)::\s*(\S+)"  # reST
    r"|<img[^>]+src=[\"']([^\"']+)",  # HTML
    re.IGNORECASE,
)
_BADGE_HOST_RE = re.compile(
    r"shields\.io|badge|travis-ci\.|circleci\.com|codecov\.io|coveralls\.io|readthedocs\.org/projects"
    r"|zenodo\.org/badge|/workflows/.+\.svg|/actions/workflows/|pipeline\.svg|coverage\.svg|status\.svg"
    r"|\.svg\?branch=|appveyor\.com|pypi\.org|anaconda\.org/.+/badges|bestpractices",
    re.IGNORECASE,
)

_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+)$|^(.+)\n[=\-~^\"'`*+#]{3,}\s*$", re.MULTILINE)
_INSTALL_WORDS = re.compile(
    r"\b(install\w*|setup|set up|getting started|quick ?start|prerequisites?|requirements)\b", re.IGNORECASE
)
_USAGE_WORDS = re.compile(
    r"\b(usage|examples?|how to use|quick ?start|tutorials?|getting started|running)\b", re.IGNORECASE
)
_LICENSE_WORDS = re.compile(r"\b(licen[cs]e[ds]?|mit|apache|gpl|lgpl|bsd|mpl|eupl|cc-by)\b", re.IGNORECASE)

# Links to a hosted documentation site
_URL_RE = re.compile(r"https?://[^\s)\]>\"'`]+", re.IGNORECASE)
_DOCS_URL_RE = re.compile(
    r"readthedocs\.(io|org)|\.github\.io|\.gitlab\.io|/docs?(/|$)|//docs?\.|/documentation|/wiki|/manual|/handbook",
    re.IGNORECASE,
)


def find_readme(path: Path) -> Path | None:
    for name in README_NAMES:
        if (path / name).is_file():
            return path / name
    # Case-insensitive fallback (readme.md, Readme.rst, ...)
    for f in sorted(path.iterdir()) if path.is_dir() else []:
        if f.is_file() and f.name.lower().startswith("readme"):
            return f
    return None


def has_badges(content: str) -> bool:
    for m in _IMAGE_RE.finditer(content):
        url = next(g for g in m.groups() if g)
        if _BADGE_HOST_RE.search(url):
            return True
    return False


def _headings(content: str) -> list[str]:
    return [(a or b).strip() for a, b in _HEADING_RE.findall(content)]


def find_docs_links(content: str) -> list[str]:
    """Return URLs in the README that point to a documentation site."""
    links = []
    for url in _URL_RE.findall(content):
        url = url.rstrip(".,;:*")
        if _IMAGE_RE.search(f"![]({url})") and _BADGE_HOST_RE.search(url):
            continue  # badge image, not a docs link
        if _DOCS_URL_RE.search(url):
            links.append(url)
    # A URL on a line that explicitly mentions documentation also counts
    for line in content.splitlines():
        if re.search(r"\bdocumentation\b|\bdocs\b|\bmanual\b|\buser guide\b", line, re.IGNORECASE):
            for url in _URL_RE.findall(line):
                url = url.rstrip(".,;:*")
                if url not in links and not _BADGE_HOST_RE.search(url):
                    links.append(url)
    return links


def check_readme(repo_path: str) -> CheckResult:
    path = Path(repo_path)
    readme_file = find_readme(path)

    if not readme_file:
        return CheckResult(
            name="README",
            status=CheckStatus.FAIL,
            message="No README found at repository root",
            rsqkit_url="https://everse.software/RSQKit/creating_good_readme",
            category="documentation",
            recommendations=[
                "Create a README.md with: project name, description, installation, usage, license",
            ],
        )

    content = readme_file.read_text(errors="ignore").strip()
    headings = " | ".join(_headings(content))
    has_description = len(content) > 100
    has_installation = bool(_INSTALL_WORDS.search(headings)) or bool(
        re.search(r"\b(pip|conda|npm|cargo|apt(-get)?|brew|docker)\s+(install|pull|run)\b|install\.packages\(", content)
    )
    has_usage = bool(_USAGE_WORDS.search(headings)) or bool(
        re.search(r"\b(usage|example)s?\s*:", content, re.IGNORECASE)
    )
    has_license = bool(_LICENSE_WORDS.search(content))
    badges = has_badges(content)
    docs_links = find_docs_links(content)

    details = []
    details.append("Description present" if has_description else "Description too short or missing")

    install_delegated = not has_installation and bool(docs_links)
    usage_delegated = not has_usage and bool(docs_links)
    if has_installation:
        details.append("Installation instructions present")
    elif install_delegated:
        details.append(f"Installation instructions delegated to external documentation ({docs_links[0]})")
    else:
        details.append("Installation instructions missing")
    if has_usage:
        details.append("Usage examples present")
    elif usage_delegated:
        details.append(f"Usage instructions delegated to external documentation ({docs_links[0]})")
    else:
        details.append("Usage examples missing")
    details.append("License mentioned" if has_license else "License not mentioned")
    details.append("Badges present" if badges else "No badges found")

    score = sum(
        [
            has_description,
            has_installation or install_delegated,
            has_usage or usage_delegated,
            has_license,
        ]
    )

    if score >= 4:
        status = CheckStatus.PASS
    elif score >= 2:
        status = CheckStatus.WARN
    else:
        status = CheckStatus.FAIL

    recs = []
    if not has_installation and not install_delegated:
        recs.append("Add an 'Installation' section")
    if not has_usage and not usage_delegated:
        recs.append("Add a 'Usage' section with examples")
    if install_delegated or usage_delegated:
        recs.append("Consider adding a short quick-start (install + minimal example) alongside the documentation link")
    if not has_license:
        recs.append("Mention the license in the README")
    if not badges:
        recs.append("Consider adding badges (CI, license, coverage)")

    return CheckResult(
        name="README",
        status=status,
        message=f"README found: {readme_file.name}, quality score {score}/4",
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/creating_good_readme",
        category="documentation",
    )
