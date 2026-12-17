"""Go, Rust and C# support (regressions found by scanning GitHub trending repositories)."""

from pathlib import Path

from everse_scan.checks.packaging import check_packaging
from everse_scan.checks.readable_code import check_readable_code
from everse_scan.checks.static_analysis import check_static_analysis
from everse_scan.checks.tests import check_tests
from everse_scan.languages.detector import detect_languages
from everse_scan.models import CheckStatus


def _write(repo: Path, rel: str, content: str = "") -> None:
    f = repo / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content)


class TestGo:
    """gofiber/fiber (230 *_test.go files) was reported as 'No test files found' and 'No packaging'."""

    def _repo(self, tmp_path):
        _write(
            tmp_path, "go.mod", "module github.com/org/app\n\ngo 1.25\n\nrequire github.com/stretchr/testify v1.9.0\n"
        )
        _write(tmp_path, "app.go", "package app\n")
        _write(tmp_path, "app_test.go", "package app\n")
        _write(tmp_path, "internal/x/x_test.go", "package x\n")
        return tmp_path

    def test_language(self, tmp_path):
        assert detect_languages(str(self._repo(tmp_path))).primary == "Go"

    def test_tests(self, tmp_path):
        result = check_tests(str(self._repo(tmp_path)), "Go")
        assert result.status == CheckStatus.PASS
        assert "go test (testify)" in result.message
        assert "Test files found: 2" in result.details

    def test_packaging(self, tmp_path):
        result = check_packaging(str(self._repo(tmp_path)), "Go")
        assert result.status == CheckStatus.PASS
        assert "go.mod" in result.message

    def test_golangci_formatters(self, tmp_path):
        """trivy declares gofmt in .golangci.yaml (v2 'formatters:' section)."""
        repo = self._repo(tmp_path)
        _write(repo, ".golangci.yaml", "version: '2'\nformatters:\n  enable:\n    - gofmt\n")
        result = check_static_analysis(str(repo), "Go")
        assert result.status == CheckStatus.PASS
        assert "golangci-lint" in result.message and "gofmt" in result.message


class TestRust:
    def _repo(self, tmp_path):
        _write(
            tmp_path,
            "Cargo.toml",
            '[workspace]\nmembers = ["crates/*"]\n\n[workspace.package]\nversion = "0.10.1"\n',
        )
        _write(
            tmp_path,
            "crates/core/src/lib.rs",
            "pub fn f() {}\n#[cfg(test)]\nmod tests {\n    #[test]\n    fn t() {}\n}\n",
        )
        _write(tmp_path, "crates/core/src/util.rs", "pub fn g() {}\n")
        _write(tmp_path, "crates/core/tests/integration.rs", "#[test]\nfn it() {}\n")
        return tmp_path

    def test_inline_and_integration_tests(self, tmp_path):
        result = check_tests(str(self._repo(tmp_path)), "Rust")
        assert result.status == CheckStatus.PASS
        assert "cargo test" in result.message
        assert "Test files found: 2" in result.details

    def test_workspace_packaging(self, tmp_path):
        assert check_packaging(str(self._repo(tmp_path)), "Rust").status == CheckStatus.PASS

    def test_cargo_fmt_and_clippy_in_ci(self, tmp_path):
        repo = self._repo(tmp_path)
        _write(
            repo,
            ".github/workflows/ci.yml",
            "steps:\n  - run: cargo fmt --check\n  - run: cargo clippy -- -D warnings\n",
        )
        assert check_static_analysis(str(repo), "Rust").status == CheckStatus.PASS
        assert "rustfmt" in check_readable_code(str(repo), "Rust").message


class TestCSharp:
    """Zaneris/passenger (4000+ .cs files) was detected as Python, with no tests and no packaging."""

    def _repo(self, tmp_path):
        _write(tmp_path, "App.slnx", "<Solution/>\n")
        _write(
            tmp_path,
            "Directory.Build.props",
            "<Project><PropertyGroup><Version>1.2.0</Version></PropertyGroup></Project>",
        )
        _write(
            tmp_path,
            "src/App/App.csproj",
            "<Project><PropertyGroup><RootNamespace>App</RootNamespace></PropertyGroup></Project>",
        )
        _write(tmp_path, "src/App/Program.cs", "class P {}\n")
        _write(tmp_path, "tests/App.Tests/App.Tests.csproj", '<PackageReference Include="xunit" Version="2.9.0" />')
        _write(tmp_path, "tests/App.Tests/ParserTests.cs", "public class ParserTests {}\n")
        _write(tmp_path, "scripts/build.py", "print(1)\n")
        return tmp_path

    def test_language(self, tmp_path):
        info = detect_languages(str(self._repo(tmp_path)))
        assert info.primary == "C#"

    def test_tests(self, tmp_path):
        result = check_tests(str(self._repo(tmp_path)), "C#")
        assert result.status == CheckStatus.PASS
        assert "xUnit" in result.message

    def test_packaging(self, tmp_path):
        assert check_packaging(str(self._repo(tmp_path)), "C#").status == CheckStatus.PASS


def test_marginal_languages_dropped(tmp_path):
    for i in range(200):
        _write(tmp_path, f"src/m{i}.rs", "")
    _write(tmp_path, "Casks/tool.rb", "")
    info = detect_languages(str(tmp_path))
    assert info.languages == ["Rust"]


def test_formatting_message_never_empty(tmp_path):
    """'Partial formatting config ()' was shown when only .editorconfig existed."""
    _write(tmp_path, ".editorconfig", "root = true\n")
    result = check_readable_code(str(tmp_path), "Python")
    assert "()" not in result.message
    assert ".editorconfig" in result.message


def test_js_framework_word_boundary(tmp_path):
    _write(tmp_path, "package.json", '{"description": "available for java users", "devDependencies": {}}')
    _write(tmp_path, "src/a.test.js", "")
    assert check_tests(str(tmp_path), "JavaScript/TypeScript").status == CheckStatus.WARN


def test_yaml_workflows_are_read(tmp_path):
    """Regression (commaai/openpilot): workflows named *.yaml were ignored by the CI/CD check."""
    from everse_scan.checks.cicd import check_cicd

    _write(
        tmp_path,
        ".github/workflows/tests.yaml",
        "jobs:\n  t:\n    steps:\n      - run: scripts/lint.sh\n      - run: pytest\n",
    )
    result = check_cicd(str(tmp_path))
    assert "Test job: yes" in result.details
    assert "Lint job: yes" in result.details


def test_docs_contributing_and_releases_md(tmp_path):
    """Regression (commaai/openpilot): docs/CONTRIBUTING.md and RELEASES.md were not found."""
    from everse_scan.checks.extended import check_changelog, check_contribution_guide

    _write(tmp_path, "docs/CONTRIBUTING.md", "# Contributing\n")
    _write(tmp_path, "RELEASES.md", "# Version 0.9\n- change\n")
    assert check_contribution_guide(str(tmp_path)).status == CheckStatus.PASS
    assert check_changelog(str(tmp_path)).status == CheckStatus.PASS


def test_csproj_mentions_only_inform_dotnet_tools(tmp_path):
    """Zaneris/passenger bundles Prettier as an app asset in a .csproj: not a formatter of the project."""
    _write(tmp_path, "Passenger.slnx", "<Solution/>")
    _write(
        tmp_path,
        "src/App/App.csproj",
        "<Project><PropertyGroup><AnalysisLevel>latest</AnalysisLevel></PropertyGroup>"
        '<None Include="Web/prettier.cjs" /></Project>',
    )
    result = check_static_analysis(str(tmp_path), "C#")
    assert ".NET analyzers" in result.message
    assert "prettier" not in result.message
