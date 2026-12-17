"""Check: LICENSE presence and type."""

from __future__ import annotations

import re
from pathlib import Path

from everse_scan.models import CheckResult, CheckStatus

# Exact names first; any LICENSE*/LICENCE*/COPYING*/UNLICENSE* file is also accepted (LICENSE.MIT, LICENSE-APACHE)
LICENSE_FILES = [
    "LICENSE",
    "LICENSE.md",
    "LICENSE.txt",
    "LICENSE.rst",
    "LICENCE",
    "LICENCE.md",
    "LICENCE.txt",
    "COPYING",
    "COPYING.md",
    "COPYING.txt",
    "UNLICENSE",
]
_LICENSE_NAME_RE = re.compile(r"^(licen[cs]e|copying|unlicense)([.\-_].*)?$", re.IGNORECASE)

# (SPDX id, regex). The license whose marker appears EARLIEST in the file is the project's license:
# bundled third-party notices are usually appended after it (e.g. libgit2's COPYING).
SPDX_RULES: list[tuple[str, str]] = [
    ("AGPL-3.0", r"GNU AFFERO GENERAL PUBLIC LICENSE|Affero General Public License,? v(ersion )?3|\bAGPLv?3"),
    ("LGPL-3.0", r"GNU LESSER GENERAL PUBLIC LICENSE\s+Version 3"),
    ("LGPL-2.1", r"GNU LESSER GENERAL PUBLIC LICENSE\s+Version 2\.1"),
    ("GPL-3.0", r"GNU GENERAL PUBLIC LICENSE\s+Version 3|\bGPLv3\b|GPL[- ]3\.0"),
    ("GPL-2.0", r"GNU GENERAL PUBLIC LICENSE\s+Version 2|version of the GPL[^.]*\bv2\b|\bGPLv2\b|GPL[- ]2\.0"),
    ("Apache-2.0", r"Apache License,?\s+Version 2\.0|Licensed under the Apache License"),
    ("MPL-2.0", r"Mozilla Public License,?\s+(v\.\s*|Version\s+)2\.0"),
    ("EUPL-1.2", r"European Union Public Licen[cs]e"),
    ("CeCILL", r"CeCILL"),
    ("BSL-1.0", r"Boost Software License"),
    ("SSPL-1.0", r"Server Side Public License"),
    ("RSALv2", r"Redis Source Available License"),
    ("curl", r"COPYRIGHT AND PERMISSION NOTICE(?=[\s\S]{0,400}(curl|Daniel Stenberg))"),
    ("MIT", r"MIT License|Permission is hereby granted, free of charge"),
    ("BSD", r"Redistribution and use in source and binary forms"),
    ("ISC", r"ISC License|Permission to use, copy, modify, and(/or)? distribute this software for any purpose"),
    ("Unlicense", r"This is free and unencumbered software released into the public domain"),
    ("CC0-1.0", r"CC0 1\.0|Creative Commons Zero"),
    ("Zlib", r"This software is provided 'as-is', without any express or implied"),
    ("Public domain", r"\bis in the public domain\b|dedicated to the public domain|not subject to copyright"),
]
_CHOICE_RE = re.compile(r"your choice|at your option|dual[- ]licen|tri[- ]licen|multi[- ]licen", re.IGNORECASE)

# Kept for backward compatibility
SPDX_PATTERNS = dict(SPDX_RULES)


def _bsd_variant(content: str) -> str:
    if re.search(r"advertising materials", content, re.IGNORECASE):
        return "BSD-4-Clause"
    if re.search(r"Neither the name|endorse or promote", content, re.IGNORECASE):
        return "BSD-3-Clause"
    return "BSD-2-Clause"


def _detect_spdx(content: str) -> str | None:
    """Identify the license of a license file; several licenses offered as a choice are joined with OR."""
    head = content[:20_000]
    explicit = re.search(r"SPDX-License-Identifier:\s*([A-Za-z0-9.+\- ()]+)", head)
    if explicit:
        return explicit.group(1).strip()
    hits: list[tuple[int, str]] = []
    for spdx, pattern in SPDX_RULES:
        m = re.search(pattern, head, re.IGNORECASE)
        if m:
            hits.append((m.start(), _bsd_variant(head) if spdx == "BSD" else spdx))
    if not hits:
        return None
    hits.sort()
    primary = hits[0][1]
    # Licenses offered as a choice at the top of the file (e.g. Redis: RSALv2 / SSPLv1 / AGPLv3)
    if _CHOICE_RE.search(head[:1500]):
        offered = []
        for pos, spdx in hits:
            if pos < 1500 and spdx not in offered:
                offered.append(spdx)
        if len(offered) > 1:
            return " OR ".join(offered)
    if primary.startswith("GPL") and re.search(r"LINKING EXCEPTION|linking exception", head[:3000]):
        return f"{primary} WITH linking exception"
    return primary


def _manifest_license(path: Path) -> tuple[str, str] | None:
    """SPDX expression declared in a package manifest, if any: (expression, file)."""
    probes = [
        ("Cargo.toml", r'^\s*license\s*=\s*"([^"]+)"'),
        ("package.json", r'"license"\s*:\s*"([^"]+)"'),
        ("pyproject.toml", r'^\s*license\s*=\s*(?:\{\s*text\s*=\s*)?"([^"]+)"'),
        ("DESCRIPTION", r"^License:\s*(.+)$"),
        ("pom.xml", r"<license>\s*<name>([^<]+)</name>"),
    ]
    for fname, pattern in probes:
        f = path / fname
        if f.is_file():
            m = re.search(pattern, f.read_text(errors="ignore"), re.MULTILINE)
            if m and m.group(1).strip():
                return m.group(1).strip(), fname
    return None


def find_license_file(path: Path) -> Path | None:
    for name in LICENSE_FILES:
        if (path / name).is_file():
            return path / name
    candidates = sorted(f for f in path.iterdir() if f.is_file() and _LICENSE_NAME_RE.match(f.name))
    return candidates[0] if candidates else None


def check_license(repo_path: str) -> CheckResult:
    path = Path(repo_path)
    license_file = find_license_file(path)
    manifest = _manifest_license(path)

    if license_file:
        content = license_file.read_text(errors="ignore")
        spdx = _detect_spdx(content)
        details = [f"File: {license_file.name}"]
        if manifest:
            details.append(f"Declared in {manifest[1]}: {manifest[0]}")
            # A manifest expression (e.g. 'Unlicense OR MIT') is more precise than text matching
            if spdx is None or " OR " in manifest[0] or " AND " in manifest[0]:
                spdx = manifest[0]
        if spdx:
            return CheckResult(
                name="LICENSE",
                status=CheckStatus.PASS,
                message=f"License file found: {license_file.name} ({spdx})",
                details=[f"SPDX identifier: {spdx}", *details],
                rsqkit_url="https://everse.software/RSQKit/licensing_software",
                category="fair",
            )
        return CheckResult(
            name="LICENSE",
            status=CheckStatus.WARN,
            message=f"License file found ({license_file.name}) but type not recognized",
            details=[f"File: {license_file.name}", "Could not identify SPDX license type"],
            recommendations=["Use a standard SPDX license (MIT, Apache-2.0, GPL-3.0, BSD-3-Clause)"],
            rsqkit_url="https://everse.software/RSQKit/licensing_software",
            category="fair",
        )

    # Check if license is mentioned in packaging files
    for pkg_file in ["pyproject.toml", "package.json", "setup.py"]:
        pkg_path = path / pkg_file
        if pkg_path.exists():
            content = pkg_path.read_text(errors="ignore").lower()
            if "license" in content:
                return CheckResult(
                    name="LICENSE",
                    status=CheckStatus.WARN,
                    message=f"License mentioned in {pkg_file} but no dedicated LICENSE file",
                    details=[f"Referenced in: {pkg_file}", "No dedicated LICENSE file at root"],
                    recommendations=["Add a dedicated LICENSE file at the repository root"],
                    rsqkit_url="https://everse.software/RSQKit/licensing_software",
                    category="fair",
                )

    return CheckResult(
        name="LICENSE",
        status=CheckStatus.FAIL,
        message="No license information found",
        details=["No LICENSE file, no license mention in packaging files"],
        recommendations=[
            "Without a license, the software is not legally reusable",
            "Add a LICENSE file (recommend MIT or Apache-2.0 for research software)",
        ],
        rsqkit_url="https://everse.software/RSQKit/licensing_software",
        category="fair",
    )
