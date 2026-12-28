import json
from datetime import datetime, timezone
from types import SimpleNamespace

from shahid_index.watchdog import (
    WATCHDOG_MARKER,
    actions_page_url,
    apply_watchdog_result,
    evaluate_run_freshness,
    format_hours,
    hours_since,
    latest_successful_updated_at,
    main,
    opened_by_watchdog,
    stale_issue_body,
)


NOW = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)


def test_hours_since_parses_github_timestamps():
    hours = hours_since("2026-12-26T12:00:00Z", now=NOW)
    assert hours == 48.0


def test_freshness_allows_exactly_forty_eight_hours():
    result = evaluate_run_freshness("2026-12-26T12:00:00Z", now=NOW)
    assert result["stale"] is False
    assert result["hours"] == 48.0
    assert result["has_successful_run"] is True


def test_freshness_flags_runs_older_than_forty_eight_hours():
    result = evaluate_run_freshness("2026-12-26T11:00:00Z", now=NOW)
    assert result["stale"] is True
    assert result["hours"] == 49.0


def test_freshness_flags_missing_successful_run():
    result = evaluate_run_freshness(None, now=NOW)
    assert result["stale"] is True
    assert result["hours"] is None
    assert result["has_successful_run"] is False


def test_latest_successful_updated_at_reads_gh_json():
    assert latest_successful_updated_at([{"updatedAt": "2026-12-28T01:28:47Z"}]) == "2026-12-28T01:28:47Z"
    assert latest_successful_updated_at([]) is None
    assert latest_successful_updated_at(None) is None


def test_watchdog_marker_is_required_to_claim_an_issue():
    assert opened_by_watchdog("Index health alert", f"body\n{WATCHDOG_MARKER}") is True
    assert opened_by_watchdog("Index health alert", "The daily update workflow failed.") is False


def test_stale_issue_body_includes_hours_and_actions_link():
    freshness = evaluate_run_freshness("2026-12-26T00:00:00Z", now=NOW)
    body = stale_issue_body(
        freshness,
        actions_url=actions_page_url("hfip/Shahid-artwork-index"),
        include_marker=True,
    )
    assert "Hours since last successful run: 60" in body
    assert "https://github.com/hfip/Shahid-artwork-index/actions/workflows/update-index.yml" in body
    assert WATCHDOG_MARKER in body


def test_format_hours_for_missing_and_short_ages():
    assert format_hours(None) == "none"
    assert format_hours(4.0) == "4"
    assert format_hours(4.5) == "4.5"


class FakeGh:
    def __init__(self, issues=None, labels=None):
        self.issues = list(issues or [])
        self.labels = list(labels or [{"name": "index-health"}])
        self.calls: list[list[str]] = []

    def __call__(self, command, check=True, text=True, capture_output=True):
        args = list(command[1:])
        self.calls.append(args)
        stdout = ""
        if args[:2] == ["label", "list"]:
            stdout = json.dumps(self.labels)
        elif args[:2] == ["issue", "list"]:
            stdout = json.dumps(self.issues)
        elif args[:2] == ["issue", "create"]:
            stdout = "https://github.com/hfip/Shahid-artwork-index/issues/12"
        return SimpleNamespace(stdout=stdout, returncode=0)


def test_stale_watchdog_opens_marked_issue_when_none_exist():
    runner = FakeGh()
    freshness = evaluate_run_freshness(None, now=NOW)
    status = apply_watchdog_result(
        freshness,
        actions_url=actions_page_url("hfip/Shahid-artwork-index"),
        runner=runner,
    )
    assert "issues/12" in status
    create = next(call for call in runner.calls if call[:2] == ["issue", "create"])
    body = create[create.index("--body") + 1]
    assert WATCHDOG_MARKER in body
    assert "Hours since last successful run: none" in body


def test_stale_watchdog_comments_on_existing_issue_without_duplicates():
    runner = FakeGh(
        issues=[{"number": 4, "title": "Index health alert", "body": "The daily update workflow failed."}]
    )
    freshness = evaluate_run_freshness("2026-12-25T12:00:00Z", now=NOW)
    status = apply_watchdog_result(
        freshness,
        actions_url=actions_page_url("hfip/Shahid-artwork-index"),
        runner=runner,
    )
    assert status == "Commented on existing health issue #4."
    assert not any(call[:2] == ["issue", "create"] for call in runner.calls)
    comment = next(call for call in runner.calls if call[:2] == ["issue", "comment"])
    body = comment[comment.index("--body") + 1]
    assert WATCHDOG_MARKER not in body
    assert "Hours since last successful run: 72" in body


def test_fresh_watchdog_closes_only_its_own_issue():
    runner = FakeGh(
        issues=[
            {
                "number": 8,
                "title": "Index health alert",
                "body": f"Index health alert\n\n{WATCHDOG_MARKER}\n",
            }
        ]
    )
    freshness = evaluate_run_freshness("2026-12-28T10:00:00Z", now=NOW)
    status = apply_watchdog_result(
        freshness,
        actions_url=actions_page_url("hfip/Shahid-artwork-index"),
        runner=runner,
    )
    assert status == "Closed watchdog health issue #8."
    assert ["issue", "close", "8"] in runner.calls


def test_fresh_watchdog_leaves_unrelated_health_issue_open():
    runner = FakeGh(
        issues=[{"number": 5, "title": "Index health alert", "body": "The daily update workflow failed."}]
    )
    freshness = evaluate_run_freshness("2026-12-28T10:00:00Z", now=NOW)
    status = apply_watchdog_result(
        freshness,
        actions_url=actions_page_url("hfip/Shahid-artwork-index"),
        runner=runner,
    )
    assert "leaving issues unchanged" in status
    assert not any(call[:2] == ["issue", "close"] for call in runner.calls)
    assert not any(call[:2] == ["issue", "comment"] for call in runner.calls)


def test_watchdog_cli_dry_run_json(capsys):
    code = main(
        [
            "--dry-run",
            "--json",
            "--updated-at",
            "2026-12-26T11:00:00Z",
            "--now",
            "2026-12-28T12:00:00Z",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["stale"] is True
    assert payload["hours"] == 49.0
