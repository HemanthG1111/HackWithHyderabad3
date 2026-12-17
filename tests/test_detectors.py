from backend.data.seed import PR_FIXTURES, SEED_MEMORIES
from backend.detectors.parser import changed_line_chunks, parse_unified_diff
from backend.detectors.rules import detect


def test_seed_data_has_timeline_and_language_coverage() -> None:
    assert len(SEED_MEMORIES) >= 25
    assert len(PR_FIXTURES) >= 12
    dates = {item["date"] for item in SEED_MEMORIES}
    assert "2025-01-17" in dates
    assert "2025-11-24" in dates
    assert any("web/src/" in fixture["diff"] for fixture in PR_FIXTURES)
    assert any("api/" in fixture["diff"] for fixture in PR_FIXTURES)


def test_parser_tracks_added_line_numbers_and_chunks_large_files() -> None:
    diff = """diff --git a/src/job.ts b/src/job.ts
--- a/src/job.ts
+++ b/src/job.ts
@@ -8,2 +8,4 @@
 kept()
-removed()
+first()
+second()
"""
    parsed = parse_unified_diff(diff)
    assert parsed[0].additions == [(9, "first()"), (10, "second()")]
    assert changed_line_chunks(parsed[0], limit=1) == [[(9, "first()")], [(10, "second()")]]


def test_detectors_cover_typescript_timeouts_and_retry_loops() -> None:
    preset = next(item for item in PR_FIXTURES if item["id"] == "pr-109")
    file = parse_unified_diff(preset["diff"])[0]
    assert any(issue.rule_id == "unbounded-retry" for issue in detect(file))

    fetch = parse_unified_diff(PR_FIXTURES[7]["diff"])[0]
    assert any(issue.rule_id == "http-timeout" for issue in detect(fetch))


def test_detector_does_not_flag_bounded_http_calls_or_non_code_diffs() -> None:
    safe = """diff --git a/src/client.py b/src/client.py
--- a/src/client.py
+++ b/src/client.py
@@ -1,1 +1,1 @@
+requests.get(url, timeout=5)
"""
    assert detect(parse_unified_diff(safe)[0]) == []

    documentation = """diff --git a/docs/runbook.md b/docs/runbook.md
--- a/docs/runbook.md
+++ b/docs/runbook.md
@@ -1,1 +1,1 @@
+requests.get(url)
"""
    assert detect(parse_unified_diff(documentation)[0]) == []


def test_empty_and_non_code_diff_are_safe() -> None:
    assert parse_unified_diff("") == []
    assert parse_unified_diff("plain text") == []
