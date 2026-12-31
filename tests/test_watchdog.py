import json
from datetime import datetime, timezone
from types import SimpleNamespace

from shahid_index.watchdog import (
    WATCHDOG_COMMENT_MARKER,
    WATCHDOG_MARKER,
    actions_page_url,
    apply_watchdog_result,
    evaluate_run_freshness,
    format_hours,
    hours_since,
    is_watchdog_comment,
    latest_actual_data_update_at,
    latest_successful_updated_at,
    main,
    opened_by_watchdog,
    resolve_last_data_update_at,
    should_comment_on_stale_issue,
    stale_issue_body,
)


INDEXER_SUCCESS_JOBS = {
    "jobs": [
        {
            "name": "guard",
            "conclusion": "success",
            "steps": [{"name": "Check whether today's update already ran", "conclusion": "success"}],
        },
        {
            "name": "update",
            "conclusion": "success",
            "steps": [{"name": "Run indexer", "conclusion": "success"}],
        },
    ]
}
SKIPPED_INDEXER_JOBS = {
    "jobs": [
        {
            "name": "guard",
            "conclusion": "success",
            "steps": [{"name": "Check whether today's update already ran", "conclusion": "success"}],
        },
        {
            "name": "update",
            "conclusion": "skipped",
            "steps": [],
        },
    ]
}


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


def test_watchdog_comment_marker_is_detected():
    assert is_watchdog_comment(f"stale\n{WATCHDOG_COMMENT_MARKER}") is True
    assert is_watchdog_comment(f"stale\n{WATCHDOG_MARKER}") is True
    assert is_watchdog_comment("The daily update workflow failed.") is False


def test_stale_issue_body_includes_hours_and_actions_link():
    freshness = evaluate_run_freshness("2026-12-26T00:00:00Z", now=NOW)
    body = stale_issue_body(
        freshness,
        actions_url=actions_page_url("hfip/Shahid-artwork-index"),
        include_marker=True,
    )
    assert "Hours since last data update: 60" in body
    assert "https://github.com/hfip/Shahid-artwork-index/actions/workflows/update-index.yml" in body
    assert WATCHDOG_MARKER in body


def test_format_hours_for_missing_and_short_ages():
    assert format_hours(None) == "none"
    assert format_hours(4.0) == "4"
    assert format_hours(4.5) == "4.5"


def test_stale_comment_waits_twenty_four_hours_after_issue_creation():
    issue = {"created_at": "2026-12-28T00:00:00Z"}
    assert should_comment_on_stale_issue(issue, [], now=NOW) is False
    older = {"created_at": "2026-12-27T12:00:00Z"}
    assert should_comment_on_stale_issue(older, [], now=NOW) is True


def test_stale_comment_uses_latest_watchdog_comment_age():
    issue = {"created_at": "2026-12-20T12:00:00Z"}
    recent = [{"body": f"still stale\n{WATCHDOG_COMMENT_MARKER}", "createdAt": "2026-12-28T06:00:00Z"}]
    aged = [{"body": f"still stale\n{WATCHDOG_MARKER}", "createdAt": "2026-12-27T12:00:00Z"}]
    unrelated = [{"body": "The daily update workflow failed.", "createdAt": "2026-12-28T11:00:00Z"}]
    assert should_comment_on_stale_issue(issue, recent, now=NOW) is False
    assert should_comment_on_stale_issue(issue, aged, now=NOW) is True
    assert should_comment_on_stale_issue(issue, unrelated, now=NOW) is True


class FakeGh:
    def __init__(self, issues=None, labels=None, comments=None, runs=None, created_at=None, run_jobs=None):
        self.issues = list(issues or [])
        self.labels = list(labels or [{"name": "index-health"}])
        self.comments = list(comments or [])
        self.runs = list(runs or [])
        self.created_at = created_at
        self.run_jobs = dict(run_jobs or {})
        self.calls: list[list[str]] = []

    def __call__(self, command, check=True, text=True, capture_output=True):
        args = list(command[1:])
        self.calls.append(args)
        stdout = ""
        if args[:2] == ["label", "list"]:
            stdout = json.dumps(self.labels)
        elif args[:2] == ["issue", "list"]:
            stdout = json.dumps(self.issues)
        elif args[:2] == ["issue", "view"]:
            stdout = json.dumps({"comments": self.comments, "createdAt": self.created_at})
        elif args[:2] == ["issue", "create"]:
            stdout = "https://github.com/hfip/Shahid-artwork-index/issues/12"
        elif args[:2] == ["run", "list"]:
            stdout = json.dumps(self.runs)
        elif args[:2] == ["run", "view"]:
            stdout = json.dumps(self.run_jobs.get(str(args[2]), {"jobs": []}))
        return SimpleNamespace(stdout=stdout, returncode=0)


def test_stale_watchdog_opens_marked_issue_when_none_exist():
    runner = FakeGh()
    freshness = evaluate_run_freshness(None, now=NOW)
    status = apply_watchdog_result(
        freshness,
        actions_url=actions_page_url("hfip/Shahid-artwork-index"),
        runner=runner,
        now=NOW,
    )
    assert "issues/12" in status
    create = next(call for call in runner.calls if call[:2] == ["issue", "create"])
    body = create[create.index("--body") + 1]
    assert WATCHDOG_MARKER in body
    assert "Hours since last data update: none" in body


def test_stale_watchdog_comments_on_existing_issue_without_duplicates():
    runner = FakeGh(
        issues=[
            {
                "number": 4,
                "title": "Index health alert",
                "body": "The daily update workflow failed.",
                "createdAt": "2026-12-26T12:00:00Z",
            }
        ],
        created_at="2026-12-26T12:00:00Z",
    )
    freshness = evaluate_run_freshness("2026-12-25T12:00:00Z", now=NOW)
    status = apply_watchdog_result(
        freshness,
        actions_url=actions_page_url("hfip/Shahid-artwork-index"),
        runner=runner,
        now=NOW,
    )
    assert status == "Commented on existing health issue #4."
    assert not any(call[:2] == ["issue", "create"] for call in runner.calls)
    comment = next(call for call in runner.calls if call[:2] == ["issue", "comment"])
    body = comment[comment.index("--body") + 1]
    assert WATCHDOG_MARKER not in body
    assert WATCHDOG_COMMENT_MARKER in body
    assert "Hours since last data update: 72" in body


def test_stale_watchdog_skips_comment_when_last_notice_is_recent():
    runner = FakeGh(
        issues=[
            {
                "number": 4,
                "title": "Index health alert",
                "body": f"Index health alert\n\n{WATCHDOG_MARKER}\n",
                "createdAt": "2026-12-26T12:00:00Z",
            }
        ],
        comments=[
            {
                "body": f"still stale\n{WATCHDOG_COMMENT_MARKER}",
                "createdAt": "2026-12-28T06:00:00Z",
            }
        ],
        created_at="2026-12-26T12:00:00Z",
    )
    freshness = evaluate_run_freshness("2026-12-25T12:00:00Z", now=NOW)
    status = apply_watchdog_result(
        freshness,
        actions_url=actions_page_url("hfip/Shahid-artwork-index"),
        runner=runner,
        now=NOW,
    )
    assert "Skipped stale comment on health issue #4" in status
    assert not any(call[:2] == ["issue", "comment"] for call in runner.calls)


def test_stale_watchdog_comments_again_after_twenty_four_hours():
    runner = FakeGh(
        issues=[
            {
                "number": 4,
                "title": "Index health alert",
                "body": f"Index health alert\n\n{WATCHDOG_MARKER}\n",
                "createdAt": "2026-12-26T12:00:00Z",
            }
        ],
        comments=[
            {
                "body": f"still stale\n{WATCHDOG_COMMENT_MARKER}",
                "createdAt": "2026-12-27T12:00:00Z",
            }
        ],
        created_at="2026-12-26T12:00:00Z",
    )
    freshness = evaluate_run_freshness("2026-12-25T12:00:00Z", now=NOW)
    status = apply_watchdog_result(
        freshness,
        actions_url=actions_page_url("hfip/Shahid-artwork-index"),
        runner=runner,
        now=NOW,
    )
    assert status == "Commented on existing health issue #4."
    assert any(call[:2] == ["issue", "comment"] for call in runner.calls)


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
        now=NOW,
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
        now=NOW,
    )
    assert "leaving issues unchanged" in status
    assert not any(call[:2] == ["issue", "close"] for call in runner.calls)
    assert not any(call[:2] == ["issue", "comment"] for call in runner.calls)


def test_latest_actual_data_update_ignores_skipped_and_smoke_runs():
    runner = FakeGh(
        runs=[
            {"databaseId": 3, "updatedAt": "2026-12-28T11:00:00Z"},
            {"databaseId": 2, "updatedAt": "2026-12-28T10:00:00Z"},
            {"databaseId": 1, "updatedAt": "2026-12-26T10:00:00Z"},
        ],
        run_jobs={
            "3": SKIPPED_INDEXER_JOBS,
            "2": SKIPPED_INDEXER_JOBS,
            "1": INDEXER_SUCCESS_JOBS,
        },
    )
    updated_at = latest_actual_data_update_at(runner.runs, runner=runner)
    assert updated_at == "2026-12-26T10:00:00Z"


def test_resolve_last_data_update_uses_newer_stats_timestamp():
    runner = FakeGh(
        runs=[{"databaseId": 9, "updatedAt": "2026-12-26T10:00:00Z"}],
        run_jobs={"9": INDEXER_SUCCESS_JOBS},
    )
    updated_at = resolve_last_data_update_at(
        runner=runner,
        last_updated="2026-12-28T01:28:18Z",
    )
    assert updated_at == "2026-12-28T01:28:18Z"


def test_skipped_success_does_not_hide_stale_data_update(capsys):
    runner = FakeGh(
        runs=[
            {"databaseId": 4, "updatedAt": "2026-12-28T11:00:00Z"},
            {"databaseId": 1, "updatedAt": "2026-12-26T10:00:00Z"},
        ],
        run_jobs={
            "4": SKIPPED_INDEXER_JOBS,
            "1": INDEXER_SUCCESS_JOBS,
        },
    )
    code = main(
        [
            "--dry-run",
            "--json",
            "--now",
            "2026-12-28T12:00:00Z",
            "--last-updated",
            "2026-12-26T10:05:00Z",
        ],
        runner=runner,
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["stale"] is True
    assert payload["updated_at"] == "2026-12-26T10:05:00Z"


def test_fingerprint_skip_commit_still_counts_as_data_update(capsys):
    runner = FakeGh(
        runs=[{"databaseId": 8, "updatedAt": "2026-12-28T10:00:00Z"}],
        run_jobs={"8": INDEXER_SUCCESS_JOBS},
    )
    code = main(
        [
            "--dry-run",
            "--json",
            "--now",
            "2026-12-28T12:00:00Z",
            "--last-updated",
            "2026-12-26T10:05:00Z",
        ],
        runner=runner,
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["stale"] is False
    assert payload["updated_at"] == "2026-12-28T10:00:00Z"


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


def test_watchdog_cli_dry_run_fetches_last_successful_run(capsys):
    runner = FakeGh(
        runs=[{"databaseId": 11, "updatedAt": "2026-12-28T10:00:00Z"}],
        run_jobs={"11": INDEXER_SUCCESS_JOBS},
    )
    code = main(
        [
            "--dry-run",
            "--json",
            "--now",
            "2026-12-28T12:00:00Z",
            "--last-updated",
            "2026-12-26T10:00:00Z",
        ],
        runner=runner,
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["stale"] is False
    assert payload["updated_at"] == "2026-12-28T10:00:00Z"
    assert any(call[:2] == ["run", "list"] for call in runner.calls)
    assert any(call[:2] == ["run", "view"] for call in runner.calls)
    assert not any(call[:2] == ["issue", "create"] for call in runner.calls)
    assert not any(call[:2] == ["issue", "comment"] for call in runner.calls)
    assert not any(call[:2] == ["issue", "close"] for call in runner.calls)
    assert not any(call[:2] == ["label", "list"] for call in runner.calls)
