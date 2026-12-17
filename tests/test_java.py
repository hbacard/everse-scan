"""Java support (Maven/Gradle): regressions found on commons-lang, guava, ImageJ and JabRef."""

from pathlib import Path

from everse_scan.checks.packaging import check_packaging
from everse_scan.checks.readable_code import check_readable_code
from everse_scan.checks.static_analysis import check_static_analysis
from everse_scan.checks.tests import check_tests
from everse_scan.models import CheckStatus

POM = """<project>
  <parent><groupId>org.apache.commons</groupId><artifactId>commons-parent</artifactId><version>1</version></parent>
  <artifactId>commons-lang3</artifactId>
  <version>3.21.0-SNAPSHOT</version>
  <dependencies>
    <dependency><groupId>org.junit.jupiter</groupId><artifactId>junit-jupiter</artifactId></dependency>
  </dependencies>
  <build><plugins>
    <plugin><artifactId>maven-checkstyle-plugin</artifactId></plugin>
    <plugin><groupId>com.github.spotbugs</groupId><artifactId>spotbugs-maven-plugin</artifactId></plugin>
    <plugin><artifactId>jacoco-maven-plugin</artifactId></plugin>
  </plugins></build>
</project>
"""


def _write(repo: Path, rel: str, content: str = "") -> None:
    f = repo / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content)


def _maven(tmp_path):
    _write(tmp_path, "pom.xml", POM)
    _write(tmp_path, "src/main/java/org/x/StringUtils.java", "class StringUtils {}")
    _write(tmp_path, "src/test/java/org/x/StringUtilsTest.java", "class StringUtilsTest {}")
    return tmp_path


def test_maven_tests_and_coverage(tmp_path):
    result = check_tests(str(_maven(tmp_path)), "Java")
    assert result.status == CheckStatus.PASS
    assert "JUnit 5" in result.message
    assert any("JaCoCo" in d for d in result.details)


def test_maven_packaging(tmp_path):
    """Regression: 'No packaging configuration found' for every Maven project."""
    result = check_packaging(str(_maven(tmp_path)), "Java")
    assert result.status == CheckStatus.PASS
    assert "pom.xml" in result.message


def test_maven_plugins_are_linters(tmp_path):
    result = check_static_analysis(str(_maven(tmp_path)), "Java")
    assert "Checkstyle" in result.message and "SpotBugs" in result.message
    assert any("Spotless" in r for r in result.recommendations)


def test_gradle_multimodule(tmp_path):
    """JabRef: Gradle Kotlin DSL, coordinates declared in a module, plugins in build-logic."""
    _write(tmp_path, "settings.gradle.kts", 'rootProject.name = "jabref"\ninclude("jablib")\n')
    _write(tmp_path, "build.gradle.kts", 'plugins { id("org.openrewrite.rewrite") }\n')
    _write(tmp_path, "jablib/build.gradle.kts", 'group = "org.jabref"\nversion = "6.0"\n')
    _write(
        tmp_path,
        "build-logic/src/main/kotlin/org.jabref.gradle.feature.checkstyle.gradle.kts",
        'plugins { checkstyle }\ndependencies { testImplementation("org.junit.jupiter:junit-jupiter") }\n'
        "spotless { java { googleJavaFormat() } }\n",
    )
    _write(tmp_path, "jablib/src/test/java/org/jabref/BibEntryTest.java", "class BibEntryTest {}")
    assert check_packaging(str(tmp_path), "Java").status == CheckStatus.PASS
    assert "JUnit 5" in check_tests(str(tmp_path), "Java").message
    assert check_static_analysis(str(tmp_path), "Java").status == CheckStatus.PASS
    assert "Spotless" in check_readable_code(str(tmp_path), "Java").message


def test_junit4(tmp_path):
    _write(
        tmp_path,
        "pom.xml",
        "<project><artifactId>ij</artifactId><version>1</version><dependencies>"
        "<dependency><groupId>junit</groupId><artifactId>junit</artifactId></dependency></dependencies></project>",
    )
    _write(tmp_path, "tests/ij/ImagePlusTest.java", "")
    assert "JUnit 4" in check_tests(str(tmp_path), "Java").message
