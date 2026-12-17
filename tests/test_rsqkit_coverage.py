"""The 'Non-evaluated tasks' disclosure must match what the scan actually evaluates."""

from everse_scan.knowledge.rsqkit import RSQKIT_BASE, RSQKIT_TASK_PAGES, split_task_pages
from everse_scan.reporters.markdown import generate_markdown
from everse_scan.scanner import scan_repo

KNOWN_NON_TASK_PAGES = {"all_indicators", "spectrum_of_intensity_of_ai_usage", "ai_intensity_considerations", "tasks"}


def test_evaluated_tasks_not_listed_as_non_evaluated(tmp_path):
    """Regression #7: archiving, future proofing... were listed as not evaluated although checks exist."""
    (tmp_path / "README.md").write_text("# x\n")
    result = scan_repo(str(tmp_path))
    md = generate_markdown(result)
    section = md.split("### Non-evaluated Tasks")[1].split("---")[0]
    for c in result.checks:
        if c.rsqkit_url:
            assert f"({c.rsqkit_url})" not in section, c.name
    assert "35+" not in md


def test_every_check_url_is_a_real_rsqkit_page(tmp_path):
    """Check URLs must point to existing RSQKit task pages (no dead links)."""
    (tmp_path / "README.md").write_text("# x\n")
    page_ids = {pid for pid, _ in RSQKIT_TASK_PAGES} | KNOWN_NON_TASK_PAGES
    for c in scan_repo(str(tmp_path), use_integrations=False).checks:
        if c.rsqkit_url:
            assert c.rsqkit_url.startswith(RSQKIT_BASE + "/"), c.name
            assert c.rsqkit_url.rsplit("/", 1)[-1] in page_ids, (c.name, c.rsqkit_url)


def test_split_task_pages():
    evaluated, rest = split_task_pages({f"{RSQKIT_BASE}/archiving_software", "https://example.org/x"})
    assert [pid for pid, _ in evaluated] == ["archiving_software"]
    assert len(evaluated) + len(rest) == len(RSQKIT_TASK_PAGES)
