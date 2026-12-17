# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.6.0] - 2026-12-17

### Added

- Language support beyond Python, validated on 23 real repositories (GitHub
  trending, C/C++, Rust, Java):
  - **Go**: `*_test.go`, `go test`/testify, `go.mod` packaging, golangci-lint,
    gofmt, pkg.go.dev.
  - **Rust**: integration and inline `#[cfg(test)]` tests, Cargo workspaces,
    clippy, rustfmt, docs.rs.
  - **C/C++**: test sources under `test(s)/`, Google Test, Catch2, doctest,
    clar, CTest, Meson, Bazel, Automake `make check`, custom harnesses;
    packaging from CMake, Meson, Autotools, Bazel modules, vcpkg/Conan.
  - **Java/Kotlin**: Maven and Gradle (modules, build-logic, version
    catalog), JUnit 4/5, TestNG, JaCoCo, Checkstyle, SpotBugs, PMD, Error
    Prone, Spotless.
  - **C#**: language detection, xUnit/NUnit/MSTest, .NET projects, analyzers.
- Shared tooling detection (`checks/tooling.py`): linters and formatters are
  found through config files and through CI, Makefile, task runners and hooks.

- Community & collaboration files: `CODEOWNERS`, pull request template, issue
  templates, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`.
- Continuous integration workflow (`.github/workflows/ci.yml`) running tests,
  linting, and build checks on Python 3.12–3.13.
- Security & secret management: `SECURITY.md` and a pre-commit configuration
  with gitleaks.
- Reproducibility & sustainability documentation: `Dockerfile`,
  `REPRODUCIBILITY.md`, `DMP.md`, `SUSTAINABILITY.md`.
- Developer experience: `.editorconfig`, `docs/api.md`.
- Metadata: `.zenodo.json`, DOI identifier in `CITATION.cff` and `codemeta.json`.

### Changed

- GitLab-hosted repositories are now fully supported, not just GitHub ones:
  - CI/CD: `.gitlab-ci.yml` content is analyzed for test/lint/matrix jobs, and
    Renovate is recognized as the GitLab dependency-update bot.
  - Remote URL scans use a full clone, so commit counts and release tags are
    accurate for GitHub and GitLab.
  - Collaboration & security: GitLab merge-request and issue templates
    (`.gitlab/merge_request_templates/`, `.gitlab/issue_templates/`) and
    CODEOWNERS (root/`docs/`/`.gitlab/`) are detected.
  - Layout conventions: `doc/`, `documentation/`, `documentations/` count as a
    docs directory; C++/CMake layouts (`source/`, `GTest/`, `example`) are
    recognized; `.cxx`/`.cc` test files detected with Google Test/CTest.
  - Generated/build/IDE output (`doxygen/`, `cmake-build-*`, `.idea`) is
    excluded from language, structure, test, security and docstring scans, so a
    C++ project with doxygen HTML is no longer misdetected as JavaScript.
  - `CeCILL` (and `CeCILL-B`) license text is now recognized in `LICENCE.txt`.
- Scan report reflects these fixes: verified on a real GitLab C++ repository
  (1598 commits) with language detection, license, tests and structure corrected.

### Fixed

Fixes from user feedback after a scan of lowFAT (Django app):

- **Security**: dummy credentials in test code (e.g. a test login with
  `password="12345!!"`) no longer raise a critical alert. Only high-confidence
  formats (tokens, private keys) are critical; generic `password=`/`api_key=`
  matches are ignored in test code and placeholders, and reported as warnings
  to verify (with `file:line`) elsewhere.
- **Tests**: the Django test runner (`manage.py test`, `django.test`),
  pytest-django, nose2 and unittest are detected, also from tox, nox,
  Makefile, requirements and CI configuration; Django `tests.py` files count;
  coverage is detected from tox/CI/`.coveragerc`.
- **README**: standard linked badges (`[![...](...)](...)`) are detected
  (Markdown, reST, HTML); installation/usage are detected from section
  headings; a README that links to a hosted documentation site is no longer
  failed for missing installation/usage sections.
- **Report consistency**: no more recommendations for things a check reports
  as present (`.env` in `.gitignore`, `.gitignore`); a pinned
  `requirements.txt` counts as a lockfile everywhere.
- **Action plan**: the default report now uses the effort × impact model
  (as the researcher/RSE views already did); "Add an Installation section" is
  a quick win, not long term. Only failures can be critical.
- **Non-evaluated tasks**: computed from the RSQKit task pages instead of a
  hard-coded list that named evaluated tasks; no more "36 of the 35+".
- **RSQKit links**: fixed links to non-existent pages
  (`software_project_structure`, `software_maintenance`).
- **Tier / lifecycle**: shallow clones (CI default) are detected; history
  signals are not used without full history, so large projects are no longer
  classified as "Script (tier 1)" with a wrong justification.
- **CLI**: `-o PREFIX` writes `PREFIX.md` / `PREFIX.json` as documented; clone
  failures print a readable error instead of a traceback and never wait for a
  credentials prompt; `--use NAME` enables only the named integration(s) and
  rejects unknown names.
- **Python**: the `<3.14` cap was removed; tested on 3.12, 3.13 and 3.14.
- **Robustness**: non-UTF-8 git history no longer crashes the scan (JabRef);
  a failing check is reported instead of aborting the scan.
- **License**: any `LICENSE*`/`COPYING*` file, SPDX expressions from manifests,
  correct identification of GPL/LGPL/AGPL versions, linking exceptions,
  multi-license choices, curl and public-domain licenses.
- **Structure / documentation / CI**: idiomatic layouts per ecosystem (Maven,
  multi-module, Go, colocated tests); only real documentation comments count;
  lint jobs detected through real tools; fixtures and property names in code
  are no longer reported as secrets.

## [0.5.0] - 2026-11-11

### Added

- `CITATION.cff` and `codemeta.json` with complete metadata and ORCID.
- Dependabot configuration for `pip` and `github-actions` dependencies.

### Changed

- License switched to MIT to match `pyproject.toml` and the README.
- README restructured as product-style documentation (pdm/uv install options,
  roles, diff example, development section, detailed architecture).
- All French content translated to English.
- Python badge updated to the supported range (3.12–3.13).

### Fixed

- Citation check parser (`CITATION.cff` fields).
- Report header fields rendered as markdown list items.
- Undefined name in one check; code formatted with ruff.

## [0.1.0] - 2026-09-18

### Added (development milestones, seeded from git history)

- **M1** — opencode skill V1: 10 determinizable checks, multi-language detection,
  Markdown report, AI intensity profile reader.
- **M2** — skill improvements: three-tier detection, lifecycle detection,
  per-language tool recommendations, quality dimensions, contextual remediation
  chains.
- **M3** — Python CLI core: 17 deterministic checks, multi-language + tier +
  lifecycle detection, JSON + Markdown reporters, `src/everse_scan/` architecture.
- **M4** — adaptive role-based reports (`--role`), re-scan with baseline diff
  (`--save`/`--diff`), 2D effort × impact prioritization.
- **M5** — FAIR integrations (howfairis, cffconvert, codemeta validator), 19
  extended checks (35+ RSQKit tasks), `--use` flag, RSQKit knowledge base.
- **M6** — funder compliance: funder detection (Horizon Europe, NSF, Wellcome,
  DFG, ANR, UKRI, Helmholtz), requirement profiles, funder compliance section.

[Unreleased]: https://github.com/hbacard/everse-scan/compare/v0.6.0...HEAD
[0.6.0]: https://github.com/hbacard/everse-scan/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/hbacard/everse-scan/releases/tag/v0.5.0
