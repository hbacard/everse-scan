"""Check: Security practices (secrets, dependabot, CODEOWNERS)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from everse_scan.models import CheckResult, CheckStatus

# High-confidence patterns: the format itself identifies a real credential.
# A match is reported as a critical finding wherever it appears.
HIGH_CONFIDENCE_PATTERNS = [
    (r"sk-[a-zA-Z0-9]{20,}", "OpenAI API key"),
    (r"ghp_[a-zA-Z0-9]{36}", "GitHub personal access token"),
    (r"gho_[a-zA-Z0-9]{36}", "GitHub OAuth token"),
    (r"glpat-[a-zA-Z0-9_\-]{20,}", "GitLab personal access token"),
    (r"AKIA[0-9A-Z]{16}", "AWS access key"),
    (r"-----BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", "Private key"),
]

# Generic patterns: an assignment that *looks* like a credential. These are
# heuristics with many false positives (test logins, placeholders, docs), so a
# match outside test code is reported as a warning to verify, never as critical.
GENERIC_PATTERNS = [
    (r"api[_-]?key\s*=\s*['\"]([a-zA-Z0-9]{20,})['\"]", "Hardcoded API key"),
    (r"password\s*=\s*['\"]([^'\"]+)['\"]", "Hardcoded password"),
]

# Values that are obviously not real secrets.
_PLACEHOLDER_RE = re.compile(
    r"^(?:\*+|x+|\.{3}|"
    r"(?:change[_-]?me|changeit|password|passwd|secret|example|sample|dummy|fake|test|testing|"
    r"placeholder|your[_-]?\w*|todo|none|null|redacted)\w*)$"
    r"|^[<{$%].*|.*[>}]$",
    re.IGNORECASE,
)

TEST_DIR_NAMES = {"test", "tests", "testing", "spec", "specs", "fixtures", "__tests__", "testdata", "test_data"}
TEST_FILE_RE = re.compile(
    r"^(?:test_.*|.*_test|.*_tests|tests?|conftest|testwrapper|.*\.(?:test|spec))\.[a-z]+$",
    re.IGNORECASE,
)

SECRET_FILE_EXTS = {
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".env",
    ".yml",
    ".yaml",
    ".json",
    ".toml",
    ".cfg",
    ".ini",
    ".sh",
    ".rb",
    ".go",
    ".rs",
    ".cs",
    ".java",
    ".kt",
    ".php",
}
IGNORE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    # Generated/build/IDE output that would skew secret scanning
    "doxygen",
    "cmake-build-debug",
    "cmake-build-release",
    ".idea",
}


def is_test_path(rel_path: Path) -> bool:
    """Return True if a repository-relative path is test or fixture code."""
    if any(part.lower() in TEST_DIR_NAMES for part in rel_path.parts[:-1]):
        return True
    return bool(TEST_FILE_RE.match(rel_path.name))


# Well-known fake credentials used in documentation and tests
_FAKE_TOKEN_RE = re.compile(
    r"EXAMPLE|0123456789|1234567890|ABCDEFGHIJ|abcdefghij|XXXXXXXX|xxxxxxxx|(.)\1{9,}",
)


_KEY_BODY_RE = re.compile(r"^[\s\"'|]*[A-Za-z0-9+/]{40,}={0,2}[\s\"',]*$")
_INLINE_KEY_BODY_RE = re.compile(r"PRIVATE KEY-----(?:\\n|\s)+[A-Za-z0-9+/]{40,}")


def _has_key_body(lines: list[str], idx: int) -> bool:
    """A real PEM private key has a base64 body after its header; a bare header is just a string."""
    if _INLINE_KEY_BODY_RE.search(lines[idx]):
        return True
    for nxt in lines[idx + 1 : idx + 4]:
        if nxt.strip():
            return bool(_KEY_BODY_RE.match(nxt))
    return False


def _looks_fake(token: str) -> bool:
    return bool(_FAKE_TOKEN_RE.search(token))


_KNOWN_FAKE_PASSWORDS = {"hunter2", "correcthorsebatterystaple", "p@ssw0rd", "s3cr3t"}


def _is_placeholder(value: str) -> bool:
    v = value.strip()
    if _PLACEHOLDER_RE.match(v) or v.lower() in _KNOWN_FAKE_PASSWORDS:
        return True
    # A property/config key, not a value: e.g. "java.net.socks.password", "db_password"
    # Also camelCase keys such as "sharedDatabasePassword" or "proxyPassword"
    return bool(
        re.fullmatch(r"[A-Za-z0-9_.\-]+", v) and re.search(r"pass(word|wd)?|secret|token|pwd", v, re.IGNORECASE)
    )


_COMMENT_LINE_RE = re.compile(r"^\s*(#|//|/\*|\*|--|;|<!--|%)")


@dataclass
class SecretFinding:
    path: str
    line: int
    kind: str
    confidence: str  # "high" or "low"
    in_test: bool = False


def _iter_candidate_files(path: Path):
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for f in files:
            fpath = Path(root) / f
            if fpath.suffix in SECRET_FILE_EXTS or f == ".env":
                yield fpath


def find_secrets(path: Path) -> list[SecretFinding]:
    """Scan a repository for potential secrets, with a confidence level per finding."""
    findings: list[SecretFinding] = []
    for fpath in _iter_candidate_files(path):
        try:
            content = fpath.read_text(errors="ignore")
        except OSError:
            continue
        rel = fpath.relative_to(path)
        in_test = is_test_path(rel)
        seen: set[str] = set()
        lines = content.splitlines()
        for lineno, line in enumerate(lines, 1):
            for pattern, name in HIGH_CONFIDENCE_PATTERNS:
                if name in seen:
                    continue
                m = re.search(pattern, line)
                if not m:
                    continue
                seen.add(name)
                # Fixtures and documented fake values are not leaks: downgrade them
                if name == "Private key":
                    fake = not _has_key_body(lines, lineno - 1)
                else:
                    fake = _looks_fake(m.group(0))
                confidence = "low" if (in_test or fake) else "high"
                findings.append(SecretFinding(str(rel), lineno, name, confidence, in_test))
            for pattern, name in GENERIC_PATTERNS:
                # Generic assignments in comments are documentation examples, not secrets
                if name in seen or _COMMENT_LINE_RE.match(line):
                    continue
                m = re.search(pattern, line, re.IGNORECASE)
                if m and not _is_placeholder(m.group(1)):
                    seen.add(name)
                    findings.append(SecretFinding(str(rel), lineno, name, "low", in_test))
    return findings


def check_security(repo_path: str) -> CheckResult:
    path = Path(repo_path)
    all_findings = find_secrets(path)
    critical = [f for f in all_findings if f.confidence == "high"]
    suspicious = [f for f in all_findings if f.confidence == "low" and not f.in_test]
    ignored_test = [f for f in all_findings if f.confidence == "low" and f.in_test]

    # Dependabot on GitHub, Renovate on GitLab (or GitHub)
    has_dependabot = (
        (path / ".github" / "dependabot.yml").exists()
        or (path / ".github" / "dependabot.yaml").exists()
        or (path / "renovate.json").exists()
        or (path / ".renovaterc").exists()
        or (path / ".renovaterc.json").exists()
    )
    has_codeowners = any(
        p.exists()
        for p in [
            path / ".github" / "CODEOWNERS",
            path / "CODEOWNERS",
            path / "docs" / "CODEOWNERS",
            path / ".gitlab" / "CODEOWNERS",
        ]
    )
    has_security_policy = (path / "SECURITY.md").exists() or (path / ".github" / "SECURITY.md").exists()

    details = [
        f"High-confidence secrets (tokens, keys): {len(critical)}",
        f"Possible hardcoded credentials to verify: {len(suspicious)}",
        f"Dependency bot (Dependabot/Renovate): {'yes' if has_dependabot else 'no'}",
        f"CODEOWNERS: {'yes' if has_codeowners else 'no'}",
        f"Security policy: {'yes' if has_security_policy else 'no'}",
    ]
    for f in (critical + suspicious)[:5]:
        tag = "" if f.confidence == "high" else " (heuristic, please verify)"
        details.append(f"  {f.kind} in {f.path}:{f.line}{tag}")
    if ignored_test:
        files = sorted({f.path for f in ignored_test})
        details.append(
            f"Ignored {len(ignored_test)} credential-like value(s) in test code (keys, tokens or passwords), "
            "assumed to be test fixtures: " + ", ".join(files[:3]) + (" ..." if len(files) > 3 else "")
        )

    if critical:
        return CheckResult(
            name="Security",
            status=CheckStatus.FAIL,
            message=f"CRITICAL: {len(critical)} high-confidence secret(s) found in repository",
            details=details,
            recommendations=[
                "Remove the hardcoded secrets and purge them from git history",
                "Rotate the exposed credentials: they must be considered compromised",
                "Use environment variables or a secret manager instead",
            ],
            rsqkit_url="https://everse.software/RSQKit/research_software_security",
            category="security",
        )

    score = sum([has_dependabot, has_codeowners, has_security_policy])
    recs = []
    if suspicious:
        status = CheckStatus.WARN
        msg = f"{len(suspicious)} possible hardcoded credential(s) to verify"
        recs.append(
            "Check the flagged values: if they are real credentials, move them to environment variables "
            "or a secret manager; if they are placeholders, consider marking them as such"
        )
    elif score >= 2:
        status = CheckStatus.PASS
        msg = "Good security practices"
    elif score >= 1:
        status = CheckStatus.WARN
        msg = "Partial security configuration"
    else:
        status = CheckStatus.WARN
        msg = "No security tools or policies found"

    if not has_dependabot:
        recs.append(
            "Add Dependabot (.github/dependabot.yml) or Renovate (renovate.json) for dependency vulnerability scanning"
        )
    if not has_codeowners:
        recs.append("Add a CODEOWNERS file for review accountability")
    if not has_security_policy:
        recs.append("Add a SECURITY.md with vulnerability reporting instructions")

    return CheckResult(
        name="Security",
        status=status,
        message=msg,
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/research_software_security",
        category="security",
    )
