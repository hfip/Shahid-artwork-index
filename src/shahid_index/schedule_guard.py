from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping
from zoneinfo import ZoneInfo

KSA_TZ = ZoneInfo("Asia/Riyadh")
DEFAULT_STATS_PATHS = ("docs/data/stats.json", "data/stats.json")
INDEXER_STEP_NAME = "Run indexer"


def parse_timestamp(value: str) -> datetime:
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def as_utc(now: datetime | None = None) -> datetime:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc)


def ksa_day_start_utc(now: datetime | None = None) -> datetime:
    """Return the UTC instant when the current Asia/Riyadh calendar day began.

    A KSA day starts at 00:00 Asia/Riyadh, which is 21:00 UTC on the previous
    calendar day. Saudi Arabia does not observe daylight saving time.
    """
    local = as_utc(now).astimezone(KSA_TZ)
    start_local = datetime(local.year, local.month, local.day, tzinfo=KSA_TZ)
    return start_local.astimezone(timezone.utc)


def ksa_day_end_utc(now: datetime | None = None) -> datetime:
    return ksa_day_start_utc(now) + timedelta(days=1)


def timestamp_on_ksa_day(value: str | None, *, now: datetime | None = None) -> bool:
    if not value:
        return False
    try:
        parsed = parse_timestamp(str(value))
    except (TypeError, ValueError):
        return False
    start = ksa_day_start_utc(now)
    return start <= parsed < ksa_day_end_utc(now)


def newest_timestamp(*values: str | None) -> str | None:
    latest: str | None = None
    latest_dt: datetime | None = None
    for value in values:
        if not value:
            continue
        try:
            parsed = parse_timestamp(str(value))
        except (TypeError, ValueError):
            continue
        if latest_dt is None or parsed > latest_dt:
            latest = str(value)
            latest_dt = parsed
    return latest


def load_stats_last_updated(path: Path | str | None = None) -> str | None:
    candidates: list[Path]
    if path:
        candidates = [Path(path)]
    else:
        candidates = [Path(item) for item in DEFAULT_STATS_PATHS]
    for stats_path in candidates:
        if not stats_path.exists():
            continue
        try:
            payload = json.loads(stats_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        value = payload.get("last_updated") or payload.get("generated_at")
        if value:
            return str(value)
    return None


def run_performed_data_update(jobs_payload: Mapping[str, Any] | list[Any] | None) -> bool:
    """Return True when a successful run actually executed the indexer.

    Skip-guard successes leave the update job skipped, and smoke-only runs leave
    the indexer step skipped, so they are not treated as data updates.
    """
    if isinstance(jobs_payload, Mapping):
        jobs = jobs_payload.get("jobs")
    else:
        jobs = jobs_payload
    if not isinstance(jobs, list):
        return False
    for job in jobs:
        if not isinstance(job, Mapping):
            continue
        job_conclusion = str(job.get("conclusion") or "").lower()
        if job_conclusion in {"skipped", "cancelled", "failure", "canceled"}:
            continue
        steps = job.get("steps")
        if not isinstance(steps, list):
            continue
        for step in steps:
            if not isinstance(step, Mapping):
                continue
            if str(step.get("name") or "") != INDEXER_STEP_NAME:
                continue
            conclusion = str(step.get("conclusion") or "").lower()
            if conclusion == "success":
                return True
    return False


def truthy_flag(value: str | bool | None) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    return text in {"1", "true", "yes", "on"}


def evaluate_schedule_guard(
    *,
    event_name: str | None,
    force: bool = False,
    last_updated: str | None = None,
    last_data_update_at: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    current = as_utc(now)
    day_start = ksa_day_start_utc(current)
    event = (event_name or "").strip() or "workflow_dispatch"
    stats_today = timestamp_on_ksa_day(last_updated, now=current)
    run_today = timestamp_on_ksa_day(last_data_update_at, now=current)
    already_updated = stats_today or run_today

    result = {
        "skip": False,
        "event_name": event,
        "force": bool(force),
        "already_updated": already_updated,
        "stats_updated_today": stats_today,
        "run_updated_today": run_today,
        "last_updated": last_updated,
        "last_data_update_at": last_data_update_at,
        "ksa_day_start": day_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "now": current.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reason": "",
    }

    if event != "schedule":
        result["reason"] = "Manual workflow_dispatch runs always execute."
        return result
    if force:
        result["reason"] = "Force was requested; running the scheduled update."
        return result
    if already_updated:
        sources: list[str] = []
        if stats_today:
            sources.append(f"docs/data/stats.json last_updated `{last_updated}`")
        if run_today:
            sources.append(f"last successful data update `{last_data_update_at}`")
        result["skip"] = True
        result["reason"] = (
            "A successful data update already happened for the current Asia/Riyadh day "
            f"(started {result['ksa_day_start']}). " + "; ".join(sources) + "."
        )
        return result

    result["reason"] = (
        "No successful data update was found for the current Asia/Riyadh day "
        f"(started {result['ksa_day_start']}); running the indexer."
    )
    return result


def write_github_output(result: Mapping[str, Any]) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if not path:
        return
    skip = "true" if result.get("skip") else "false"
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(f"skip={skip}\n")
        handle.write(f"reason={result.get('reason') or ''}\n")


def write_step_summary(result: Mapping[str, Any]) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    lines = ["## Daily update guard", ""]
    if result.get("skip"):
        lines.append("Skipped the scheduled indexer because today's data update already succeeded.")
    else:
        lines.append("Continuing with the index update.")
    lines.append("")
    lines.append(str(result.get("reason") or ""))
    lines.append("")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Skip a scheduled update when the current Asia/Riyadh day already has a data update."
    )
    parser.add_argument(
        "--event-name",
        default=None,
        help="GitHub event name. Defaults to GITHUB_EVENT_NAME.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Run even when a successful data update already happened today.",
    )
    parser.add_argument(
        "--stats",
        default=None,
        help="Path to stats.json. Defaults to docs/data/stats.json, then data/stats.json.",
    )
    parser.add_argument(
        "--last-updated",
        default=None,
        help="Override stats last_updated. Used by tests.",
    )
    parser.add_argument(
        "--last-data-update-at",
        default=None,
        help="Override the last successful indexer run timestamp. Used by tests.",
    )
    parser.add_argument(
        "--now",
        default=None,
        help="Override the current UTC time as ISO-8601. Used by tests.",
    )
    parser.add_argument(
        "--skip-github-lookup",
        action="store_true",
        help="Do not query the GitHub API for previous update-index runs.",
    )
    parser.add_argument("--json", action="store_true", help="Print the guard result as JSON")
    return parser


def lookup_last_data_update_at() -> str | None:
    from shahid_index.watchdog import default_gh_runner, latest_actual_data_update_at, list_successful_runs

    try:
        runs = list_successful_runs(default_gh_runner)
        return latest_actual_data_update_at(runs, runner=default_gh_runner)
    except Exception as exc:  # pragma: no cover - defensive against gh/network failures
        print(f"GitHub run lookup failed; falling back to stats.json only: {exc}", file=sys.stderr)
        return None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    now = parse_timestamp(args.now) if args.now else None
    event_name = args.event_name or os.environ.get("GITHUB_EVENT_NAME") or ""
    force = bool(args.force) or truthy_flag(os.environ.get("FORCE"))
    last_updated = args.last_updated
    if last_updated is None:
        last_updated = load_stats_last_updated(args.stats)

    last_data_update_at = args.last_data_update_at
    if last_data_update_at is None and not args.skip_github_lookup:
        last_data_update_at = lookup_last_data_update_at()

    result = evaluate_schedule_guard(
        event_name=event_name,
        force=force,
        last_updated=last_updated,
        last_data_update_at=last_data_update_at,
        now=now,
    )
    write_github_output(result)
    write_step_summary(result)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["skip"]:
        print(result["reason"])
    else:
        print(result["reason"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
