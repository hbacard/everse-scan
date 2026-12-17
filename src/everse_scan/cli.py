"""CLI entry point for everse-scan."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from everse_scan import __version__
from everse_scan.context.git_history import SHALLOW_NOTE
from everse_scan.reporters.adaptive import ROLES, generate_adaptive_markdown
from everse_scan.reporters.diff import (
    generate_diff_markdown,
    load_baseline,
    save_baseline,
)
from everse_scan.reporters.json import generate_json
from everse_scan.scanner import INTEGRATIONS, scan_repo

CLONE_TIMEOUT = 300  # seconds
_KNOWN_SUFFIXES = {".md", ".markdown", ".json"}


class CliError(Exception):
    """User-facing error: printed without a traceback."""


def output_path(output: str | None, default: str, suffix: str) -> Path:
    """Resolve the report path for one format.

    ``-o`` is a prefix: ``-o report`` writes ``report.md`` / ``report.json``.
    A path that already ends with a known report extension is used as is.
    """
    if not output:
        return Path(default)
    p = Path(output)
    if p.suffix.lower() in _KNOWN_SUFFIXES:
        if p.suffix.lower() in (".md", ".markdown") and suffix == ".md":
            return p
        if p.suffix.lower() == suffix:
            return p
        p = p.with_suffix("")
    return p.with_name(p.name + suffix)


def is_remote(repo: str) -> bool:
    return "://" in repo or (repo.startswith("git@") and ":" in repo)


def clone_repo(url: str, dest: Path) -> None:
    """Clone a remote repository, raising CliError with a readable message on failure."""
    # Full clone: history is needed for author, tag and commit checks, and a
    # blobless clone (--filter=blob:none) turned out much slower on checkout.
    cmd = ["git", "clone", "--quiet", url, str(dest)]
    try:
        # Never block on an interactive credentials prompt (private or missing repositories)
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CLONE_TIMEOUT,
            env=env,
        )
    except FileNotFoundError as exc:
        raise CliError("git is not installed or not on PATH; it is required to scan a remote repository") from exc
    except subprocess.TimeoutExpired as exc:
        raise CliError(f"cloning {url} took longer than {CLONE_TIMEOUT}s and was aborted") from exc
    except subprocess.CalledProcessError as exc:
        reason = (exc.stderr or "").strip().splitlines()
        hint = reason[-1] if reason else f"git exited with status {exc.returncode}"
        raise CliError(
            f"could not clone {url}: {hint}\n"
            "Check the URL, your network connection and that you have access to the repository."
        ) from exc


def _write(path: Path, content: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise CliError(f"cannot write report to {path}: {exc.strerror or exc}") from exc


def _parse_integrations(values: list[str] | None) -> set[str] | None:
    """--use absent -> None (no integrations); --use alone -> all; --use a b -> those."""
    if values is None:
        return None
    if not values:
        return set(INTEGRATIONS)
    names: set[str] = set()
    for v in values:
        for name in v.replace(",", " ").split():
            name = name.strip().lower()
            if name == "all":
                return set(INTEGRATIONS)
            if name not in INTEGRATIONS:
                raise CliError(f"unknown integration '{name}' (choose from: {', '.join(INTEGRATIONS)}, all)")
            names.add(name)
    return names


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="everse-scan",
        description="Scan a research software repository for EVERSE/RSQKit compliance.",
    )
    parser.add_argument(
        "repo",
        help="Path to the repository to scan (local path or git URL)",
    )
    parser.add_argument(
        "--format",
        choices=["json", "markdown", "both"],
        default="markdown",
        help="Output format (default: markdown)",
    )
    parser.add_argument(
        "--output",
        "-o",
        metavar="PREFIX",
        help=(
            "Output file prefix: '-o report' writes report.md / report.json "
            "(default: stdout for json, everse-scan-report.md for markdown)"
        ),
    )
    parser.add_argument(
        "--role",
        choices=ROLES,
        default="default",
        help="Adapt report tone and priorities to a role (default: balanced)",
    )
    parser.add_argument(
        "--save",
        metavar="BASELINE_FILE",
        help="Save the scan result as a baseline JSON file for later comparison",
    )
    parser.add_argument(
        "--diff",
        metavar="BASELINE_FILE",
        help="Compare current scan with a previously saved baseline and show progress",
    )
    parser.add_argument(
        "--use",
        nargs="*",
        default=None,
        metavar="INTEGRATION",
        help=f"Enable external integrations ({', '.join(INTEGRATIONS)}). Use without args for all.",
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"everse-scan {__version__}",
    )

    args = parser.parse_args(argv)
    try:
        return _run(args)
    except CliError as exc:
        print(f"everse-scan: error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("everse-scan: interrupted", file=sys.stderr)
        return 130


def _scan(repo: str, integrations: set[str] | None):
    if is_remote(repo):
        repo_name = repo.rstrip("/").split("/")[-1].split(":")[-1].removesuffix(".git") or "repo"
        tmp_dir = Path(tempfile.mkdtemp(prefix="everse-scan-"))
        try:
            clone_path = tmp_dir / repo_name
            print(f"Cloning {repo} ...", file=sys.stderr)
            clone_repo(repo, clone_path)
            return scan_repo(str(clone_path), integrations=integrations)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    path = Path(repo)
    if not path.exists():
        raise CliError(f"repository path '{repo}' does not exist")
    if not path.is_dir():
        raise CliError(f"repository path '{repo}' is not a directory")
    return scan_repo(str(path), integrations=integrations)


def _run(args: argparse.Namespace) -> int:
    integrations = _parse_integrations(args.use)

    # Validate the baseline before spending time on the scan
    if args.diff and not Path(args.diff).exists():
        raise CliError(f"baseline file '{args.diff}' not found")

    result = _scan(args.repo, integrations)
    if result.shallow_clone:
        print(f"Warning: {SHALLOW_NOTE}", file=sys.stderr)

    # Save baseline if requested
    if args.save:
        save_baseline(result, args.save)
        print(f"Baseline saved to {args.save}", file=sys.stderr)

    summary = f"\nSummary: {result.passed}/{result.total} passed, {result.warned} warned, {result.failed} failed"

    # Diff mode: compare with baseline and show progress report
    if args.diff:
        try:
            baseline = load_baseline(args.diff)
        except (OSError, ValueError) as exc:
            raise CliError(f"cannot read baseline '{args.diff}': {exc}") from exc
        diff_output = generate_diff_markdown(baseline, result)
        if args.output:
            path = output_path(args.output, "", ".md")
            _write(path, diff_output)
            print(f"Diff report saved to {path}", file=sys.stderr)
        else:
            print(diff_output)

        base_summary = baseline.get("summary", {})
        delta = result.passed - base_summary.get("passed", 0)
        print(
            f"\nProgress: {result.passed}/{result.total} "
            f"(was {base_summary.get('passed', 0)}/{base_summary.get('total', 0)}), "
            f"delta {delta:+d}",
            file=sys.stderr,
        )
        return 0

    if args.format == "json":
        output = generate_json(result)
        if args.output:
            path = output_path(args.output, "", ".json")
            _write(path, output)
            print(f"Report saved to {path}", file=sys.stderr)
        else:
            print(output)
    elif args.format == "markdown":
        path = output_path(args.output, "everse-scan-report.md", ".md")
        _write(path, generate_adaptive_markdown(result, args.role))
        print(f"Report saved to {path}", file=sys.stderr)
        print(summary, file=sys.stderr)
    elif args.format == "both":
        json_path = output_path(args.output, "everse-scan-report.json", ".json")
        md_path = output_path(args.output, "everse-scan-report.md", ".md")
        _write(json_path, generate_json(result))
        _write(md_path, generate_adaptive_markdown(result, args.role))
        print(f"JSON report saved to {json_path}", file=sys.stderr)
        print(f"Markdown report saved to {md_path}", file=sys.stderr)
        print(summary, file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
