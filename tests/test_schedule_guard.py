import json
from datetime import datetime, timezone
from pathlib import Path

from shahid_index.schedule_guard import (
    evaluate_schedule_guard,
    ksa_day_start_utc,
    load_stats_last_updated,
    main,
    newest_timestamp,
    run_performed_data_update,
    timestamp_on_ksa_day,
)


# 21:30 UTC on 28 Dec is 00:30 Asia/Riyadh on 29 Dec.
NOW_AFTER_KSA_MIDNIGHT = datetime(2026, 12, 28, 21, 30, tzinfo=timezone.utc)


def test_ksa_day_starts_at_2100_utc_previous_calendar_day():
    start = ksa_day_start_utc(NOW_AFTER_KSA_MIDNIGHT)
    assert start == datetime(2026, 12, 28, 21, 0, tzinfo=timezone.utc)


def test_update_at_2105_utc_counts_for_next_ksa_day():
    assert timestamp_on_ksa_day("2026-12-28T21:05:00Z", now=NOW_AFTER_KSA_MIDNIGHT) is True


def test_update_at_2055_utc_does_not_count_for_next_ksa_day():
    assert timestamp_on_ksa_day("2026-12-28T20:55:00Z", now=NOW_AFTER_KSA_MIDNIGHT) is False


def test_update_exactly_at_ksa_midnight_counts():
    assert timestamp_on_ksa_day("2026-12-28T21:00:00Z", now=NOW_AFTER_KSA_MIDNIGHT) is True


def test_workflow_dispatch_never_skips_even_when_already_updated():
    result = evaluate_schedule_guard(
        event_name="workflow_dispatch",
        last_updated="2026-12-28T21:05:00Z",
        last_data_update_at="2026-12-28T21:10:00Z",
        now=NOW_AFTER_KSA_MIDNIGHT,
    )
    assert result["skip"] is False
    assert "always execute" in result["reason"]


def test_force_runs_scheduled_update_even_when_already_updated():
    result = evaluate_schedule_guard(
        event_name="schedule",
        force=True,
        last_updated="2026-12-28T21:05:00Z",
        now=NOW_AFTER_KSA_MIDNIGHT,
    )
    assert result["skip"] is False


def test_schedule_skips_when_stats_last_updated_is_on_current_ksa_day():
    result = evaluate_schedule_guard(
        event_name="schedule",
        last_updated="2026-12-28T21:05:00Z",
        now=NOW_AFTER_KSA_MIDNIGHT,
    )
    assert result["skip"] is True
    assert result["stats_updated_today"] is True


def test_schedule_runs_when_last_update_was_before_ksa_midnight():
    result = evaluate_schedule_guard(
        event_name="schedule",
        last_updated="2026-12-28T20:55:00Z",
        last_data_update_at="2026-12-28T20:55:00Z",
        now=NOW_AFTER_KSA_MIDNIGHT,
    )
    assert result["skip"] is False
    assert result["already_updated"] is False


def test_schedule_skips_when_indexer_run_succeeded_even_if_stats_are_old():
    result = evaluate_schedule_guard(
        event_name="schedule",
        last_updated="2026-12-27T21:40:00Z",
        last_data_update_at="2026-12-28T21:35:00Z",
        now=NOW_AFTER_KSA_MIDNIGHT,
    )
    assert result["skip"] is True
    assert result["run_updated_today"] is True
    assert result["stats_updated_today"] is False


def test_run_performed_data_update_requires_successful_indexer_step():
    updated = {
        "jobs": [
            {
                "name": "guard",
                "conclusion": "success",
                "steps": [
                    {"name": "Check whether today's update already ran", "conclusion": "success"},
                ],
            },
            {
                "name": "update",
                "conclusion": "success",
                "steps": [
                    {"name": "Run indexer", "conclusion": "success"},
                ],
            },
        ]
    }
    skipped = {
        "jobs": [
            {
                "name": "guard",
                "conclusion": "success",
                "steps": [
                    {"name": "Check whether today's update already ran", "conclusion": "success"},
                ],
            },
            {
                "name": "update",
                "conclusion": "skipped",
                "steps": [],
            },
        ]
    }
    smoke = {
        "jobs": [
            {
                "name": "guard",
                "conclusion": "success",
                "steps": [
                    {"name": "Check whether today's update already ran", "conclusion": "success"},
                ],
            },
            {
                "name": "update",
                "conclusion": "success",
                "steps": [
                    {"name": "Smoke check Shahid reachability", "conclusion": "success"},
                    {"name": "Run indexer", "conclusion": "skipped"},
                ],
            },
        ]
    }
    assert run_performed_data_update(updated) is True
    assert run_performed_data_update(skipped) is False
    assert run_performed_data_update(smoke) is False
    assert run_performed_data_update({}) is False


def test_newest_timestamp_picks_later_value():
    assert newest_timestamp("2026-12-28T20:55:00Z", "2026-12-28T21:05:00Z") == "2026-12-28T21:05:00Z"
    assert newest_timestamp(None, "2026-12-28T21:05:00Z") == "2026-12-28T21:05:00Z"
    assert newest_timestamp(None, None) is None


def test_load_stats_last_updated_reads_docs_copy(tmp_path: Path):
    stats = tmp_path / "stats.json"
    stats.write_text(json.dumps({"last_updated": "2026-12-28T21:05:00Z"}), encoding="utf-8")
    assert load_stats_last_updated(stats) == "2026-12-28T21:05:00Z"


def test_schedule_guard_cli_writes_skip_output(tmp_path: Path, monkeypatch, capsys):
    output = tmp_path / "github_output.txt"
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    code = main(
        [
            "--event-name",
            "schedule",
            "--last-updated",
            "2026-12-28T21:05:00Z",
            "--now",
            "2026-12-28T21:30:00Z",
            "--skip-github-lookup",
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["skip"] is True
    written = output.read_text(encoding="utf-8")
    assert "skip=true" in written
    assert "Skipped the scheduled indexer" in summary.read_text(encoding="utf-8")


def test_schedule_guard_cli_dispatch_does_not_skip(capsys):
    code = main(
        [
            "--event-name",
            "workflow_dispatch",
            "--last-updated",
            "2026-12-28T21:05:00Z",
            "--now",
            "2026-12-28T23:30:00Z",
            "--skip-github-lookup",
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["skip"] is False
