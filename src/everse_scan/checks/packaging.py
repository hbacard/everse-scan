"""Check: Packaging configuration."""

from __future__ import annotations

import json
import re
from pathlib import Path

from everse_scan.models import CheckResult, CheckStatus


def _check_pyproject(path: Path) -> dict[str, object]:
    info: dict[str, object] = {
        "has_build_system": False,
        "has_name": False,
        "has_version": False,
        "has_scripts": False,
        "deps": 0,
    }
    pp = path / "pyproject.toml"
    if pp.exists():
        content = pp.read_text(errors="ignore")
        info["has_build_system"] = "[build-system]" in content
        info["has_name"] = "name" in content.split("[project]", 1)[-1] if "[project]" in content else False
        info["has_version"] = "version" in content.split("[project]", 1)[-1] if "[project]" in content else False
        info["has_scripts"] = "[project.scripts]" in content
        info["deps"] = content.count("=") if "dependencies" in content else 0
    return info


def _check_package_json(path: Path) -> dict[str, object]:
    info: dict[str, object] = {"has_name": False, "has_version": False, "has_main": False, "has_bin": False}
    pj = path / "package.json"
    if pj.exists():
        try:
            data = json.loads(pj.read_text(errors="ignore"))
            info["has_name"] = bool(data.get("name"))
            info["has_version"] = bool(data.get("version"))
            info["has_main"] = bool(data.get("main") or data.get("exports"))
            info["has_bin"] = bool(data.get("bin"))
        except json.JSONDecodeError:
            pass
    return info


def check_packaging(repo_path: str, language: str | None = None) -> CheckResult:
    path = Path(repo_path)

    packaging_found = []
    details = []
    recs = []
    score = 0

    if language == "Python" or language is None:
        pp_info = _check_pyproject(path)
        if (path / "pyproject.toml").exists():
            packaging_found.append("pyproject.toml")
            score += sum([pp_info["has_build_system"], pp_info["has_name"], pp_info["has_version"]])
            details.append(
                f"pyproject.toml: build-system={pp_info['has_build_system']}, "
                f"name={pp_info['has_name']}, version={pp_info['has_version']}, "
                f"scripts={pp_info['has_scripts']}"
            )
        if (path / "setup.py").exists():
            packaging_found.append("setup.py")
            score += 1
            details.append("setup.py: present (consider migrating to pyproject.toml)")
        if (path / "Dockerfile").exists():
            packaging_found.append("Dockerfile")
            score += 1
            details.append("Dockerfile: present")

    if language == "JavaScript/TypeScript" or language is None:
        pj_info = _check_package_json(path)
        if (path / "package.json").exists():
            packaging_found.append("package.json")
            score += sum([pj_info["has_name"], pj_info["has_version"], pj_info["has_main"]])
            details.append(
                f"package.json: name={pj_info['has_name']}, "
                f"version={pj_info['has_version']}, main={pj_info['has_main']}"
            )

    if language in ("R", None) and (path / "DESCRIPTION").exists():
        packaging_found.append("DESCRIPTION")
        score += 2
        details.append("DESCRIPTION: present")

    if language in ("Julia", None) and (path / "Project.toml").exists():
        packaging_found.append("Project.toml")
        score += 2
        details.append("Project.toml: present")

    if language in ("Rust", None) and (path / "Cargo.toml").exists():
        cargo = (path / "Cargo.toml").read_text(errors="ignore")
        packaging_found.append("Cargo.toml")
        is_workspace = "[workspace" in cargo
        has_name = bool(re.search(r"^\s*name\s*=", cargo, re.MULTILINE))
        has_version = bool(re.search(r"^\s*version\s*=", cargo, re.MULTILINE))
        if is_workspace and not has_version:
            # Workspace without shared [workspace.package] version: members carry their own metadata
            members = sorted(path.glob("*/Cargo.toml")) + sorted(path.glob("crates/*/Cargo.toml"))
            member_text = [m.read_text(errors="ignore") for m in members[:50]]
            has_version = bool(member_text) and all(
                re.search(r"^\s*version(\.workspace)?\s*=", t, re.MULTILINE) for t in member_text if "[package]" in t
            )
        # A workspace manifest declares shared metadata in [workspace.package]; crates declare their own names
        score += 1 + has_version + (has_name or is_workspace)
        details.append(
            f"Cargo.toml: {'workspace' if is_workspace else 'crate'}, name={has_name or is_workspace}, version={has_version}"
        )

    if language in ("Go", None) and (path / "go.mod").exists():
        gomod = (path / "go.mod").read_text(errors="ignore")
        packaging_found.append("go.mod")
        has_module = bool(re.search(r"^module\s+\S+", gomod, re.MULTILINE))
        has_go = bool(re.search(r"^go\s+\d", gomod, re.MULTILINE))
        # Go modules are versioned through git tags, go.mod carries the module path and toolchain
        score += 1 + has_module + has_go
        details.append(f"go.mod: module path={has_module}, go version={has_go} (versions come from git tags)")

    if language in ("Java", "Kotlin", "Scala", None):
        from everse_scan.checks.jvm import gradle_coordinates, is_gradle, is_maven, maven_coordinates

        if is_maven(path):
            coords = maven_coordinates(path)
            packaging_found.append("pom.xml")
            score += 1 + coords["artifact"] + coords["version"]
            details.append(
                f"pom.xml: groupId={coords['group']}, artifactId={coords['artifact']}, version={coords['version']}"
            )
        if is_gradle(path):
            coords = gradle_coordinates(path)
            packaging_found.append("Gradle build")
            score += 1 + coords["group"] + coords["version"]
            details.append(f"Gradle: group={coords['group']}, name={coords['artifact']}, version={coords['version']}")

    if language in ("C#", "F#", None):
        projects = sorted(path.glob("*.?sproj")) + sorted(path.glob("src/*/*.?sproj"))
        props = path / "Directory.Build.props"
        if projects or props.exists():
            text = "\n".join(p.read_text(errors="ignore") for p in projects[:50])
            text += props.read_text(errors="ignore") if props.exists() else ""
            found = [p.name for p in projects[:3]] + (["Directory.Build.props"] if props.exists() else [])
            packaging_found.append(", ".join(found) + (" ..." if len(projects) > 3 else ""))
            has_id = "<PackageId>" in text or "<AssemblyName>" in text or "<RootNamespace>" in text
            has_version = bool(re.search(r"<(Version|VersionPrefix|PackageVersion)>", text))
            score += 1 + has_id + has_version
            details.append(f".NET projects: {len(projects)} found, package id={has_id}, version={has_version}")

    if language in ("C/C++", None):
        from everse_scan.checks.native import packaging_info

        native_found, native_score, native_details = packaging_info(path)
        if native_found:
            packaging_found.extend(native_found[:3])
            score += native_score
            details.extend(native_details)
            if native_score < 3:
                recs.append("Declare a project version and install rules (e.g. project(... VERSION x.y) + install())")

    if not packaging_found:
        return CheckResult(
            name="Packaging",
            status=CheckStatus.FAIL,
            message="No packaging configuration found",
            details=[
                "No pyproject.toml, package.json, Cargo.toml, go.mod, *.csproj, DESCRIPTION, or other packaging file"
            ],
            recommendations=["Create a packaging file appropriate for your language"],
            rsqkit_url="https://everse.software/RSQKit/packaging_software",
            category="quality",
        )

    if score >= 3:
        status = CheckStatus.PASS
        msg = f"Packaging well configured ({', '.join(packaging_found)})"
    elif score >= 1:
        status = CheckStatus.WARN
        msg = f"Packaging present but incomplete ({', '.join(packaging_found)})"
        recs.append("Add missing packaging metadata (name, version, dependencies)")
    else:
        status = CheckStatus.WARN
        msg = f"Packaging file present but minimal ({', '.join(packaging_found)})"

    if (path / "setup.py").exists() and not (path / "pyproject.toml").exists():
        recs.append("Migrate from setup.py to pyproject.toml (modern Python standard)")

    return CheckResult(
        name="Packaging",
        status=status,
        message=msg,
        details=details,
        recommendations=recs,
        rsqkit_url="https://everse.software/RSQKit/packaging_software",
        category="quality",
    )
