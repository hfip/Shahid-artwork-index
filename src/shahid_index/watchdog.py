from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Sequence

from shahid_index.schedule_guard import (
    load_stats_last_updated,
    newest_timestamp,
    run_performed_data_update,
)

LABEL = "index-health"
LABEL_COLOR = "B60205"
LABEL_DESCRIPTION = "Daily index workflow or catalog health alert"
WATCHDOG_MARKER = "<!-- shahid-index-watchdog -->"
WATCHDOG_COMMENT_MARKER = "<!-- shahid-index-watchdog-comment -->"
ISSUE_TITLE = "Index health alert"
STALE_AFTER_HOURS = 48.0
STALE_COMMENT_AFTER_HOURS = 24.0
WORKFLOW_FILE = "update-index.yml"

GhRunner = Callable[..., subprocess.CompletedProcess[str]]


def parse_github_time(value: str) -> datetime:
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def hours_since(updated_at: str | None, *, now: datetime | None = None) -> float | None:
    if not updated_at:
        return None
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    elapsed = current.astimezone(timezone.utc) - parse_github_time(updated_at)
    return max(elapsed.total_seconds() / 3600.0, 0.0)


def evaluate_run_freshness(
    updated_at: str | None,
    *,
    now: datetime | None = None,
    stale_after_hours: float = STALE_AFTER_HOURS,
) -> dict[str, Any]:
    hours = hours_since(updated_at, now=now)
    stale = hours is None or hours > float(stale_after_hours)
    return {
        "stale": stale,
        "hours": None if hours is None else round(hours, 1),
        "updated_at": updated_at,
        "stale_after_hours": float(stale_after_hours),
        "has_successful_run": bool(updated_at),
        "has_data_update": bool(updated_at),
    }


def opened_by_watchdog(title: str | None = None, body: str | None = None) -> bool:
    return WATCHDOG_MARKER in f"{title or ''}\n{body or ''}"


def is_watchdog_comment(body: str | None = None) -> bool:
    text = body or ""
    return WATCHDOG_MARKER in text or WATCHDOG_COMMENT_MARKER in text


def format_hours(hours: float | None) -> str:
    if hours is None:
        return "none"
    if hours >= 10:
        return str(int(round(hours)))
    text = f"{hours:.1f}"
    return text[:-2] if text.endswith(".0") else text


def actions_page_url(repository: str, server_url: str = "https://github.com") -> str:
    repo = repository.strip().strip("/")
    base = server_url.rstrip("/")
    return f"{base}/{repo}/actions/workflows/{WORKFLOW_FILE}"


def latest_successful_updated_at(runs: Sequence[Mapping[str, Any]] | None) -> str | None:
    if not runs:
        return None
    value = runs[0].get("updatedAt") or runs[0].get("updated_at")
    if not value:
        return None
    return str(value)


def stale_issue_body(
    freshness: Mapping[str, Any],
    *,
    actions_url: str,
    include_marker: bool,
) -> str:
    hours = freshness.get("hours")
    updated_at = freshness.get("updated_at")
    if freshness.get("has_data_update") or freshness.get("has_successful_run"):
        reason = (
            "The last successful data update is more than "
            f"{int(freshness.get('stale_after_hours') or STALE_AFTER_HOURS)} hours old."
        )
        hours_line = f"Hours since last data update: {format_hours(hours if isinstance(hours, (int, float)) else None)}"
        run_line = f"Last data update: `{updated_at}`"
    else:
        reason = "There is no successful data update from `update-index.yml`."
        hours_line = "Hours since last data update: none"
        run_line = "Last data update: none"

    lines = [
        "Index health alert",
        "",
    ]
    if include_marker:
        lines.extend([WATCHDOG_MARKER, ""])
    else:
        lines.extend([WATCHDOG_COMMENT_MARKER, ""])
    lines.extend(
        [
            f"- {reason}",
            f"- {hours_line}",
            f"- {run_line}",
            f"- Actions: {actions_url}",
        ]
    )
    return "\n".join(lines)


def recovery_comment(freshness: Mapping[str, Any], *, actions_url: str) -> str:
    hours = freshness.get("hours")
    return "\n".join(
        [
            "The last successful data update is fresh again. Closing this watchdog alert.",
            "",
            WATCHDOG_MARKER,
            "",
            f"- Hours since last data update: {format_hours(hours if isinstance(hours, (int, float)) else None)}",
            f"- Last data update: `{freshness.get('updated_at')}`",
            f"- Actions: {actions_url}",
        ]
    )


def _gh(runner: GhRunner, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return runner(["gh", *args], check=check, text=True, capture_output=True)


def default_gh_runner(command: Sequence[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(list(command), **kwargs)


def ensure_label(runner: GhRunner = default_gh_runner) -> None:
    listed = _gh(runner, "label", "list", "--json", "name", "--limit", "100")
    names = {item.get("name") for item in json.loads(listed.stdout or "[]")}
    if LABEL not in names:
        _gh(
            runner,
            "label",
            "create",
            LABEL,
            "--color",
            LABEL_COLOR,
            "--description",
            LABEL_DESCRIPTION,
        )


def open_health_issue(runner: GhRunner = default_gh_runner) -> dict[str, Any] | None:
    listed = _gh(
        runner,
        "issue",
        "list",
        "--label",
        LABEL,
        "--state",
        "open",
        "--json",
        "number,title,body,createdAt",
        "--limit",
        "20",
    )
    issues = json.loads(listed.stdout or "[]")
    if not issues:
        return None
    issue = issues[0]
    return {
        "number": int(issue["number"]),
        "title": issue.get("title") or "",
        "body": issue.get("body") or "",
        "created_at": issue.get("createdAt") or issue.get("created_at"),
    }


def issue_view(issue_number: int, runner: GhRunner = default_gh_runner) -> dict[str, Any]:
    viewed = _gh(runner, "issue", "view", str(issue_number), "--json", "comments,createdAt")
    payload = json.loads(viewed.stdout or "{}")
    return payload if isinstance(payload, dict) else {}


def issue_comments(issue_number: int, runner: GhRunner = default_gh_runner) -> list[dict[str, Any]]:
    comments = issue_view(issue_number, runner).get("comments")
    return comments if isinstance(comments, list) else []


def latest_watchdog_notice_at(
    issue: Mapping[str, Any],
    comments: Sequence[Mapping[str, Any]] | None,
) -> str | None:
    latest: str | None = None
    latest_dt: datetime | None = None
    for comment in comments or []:
        if not is_watchdog_comment(str(comment.get("body") or "")):
            continue
        created = comment.get("createdAt") or comment.get("created_at")
        if not created:
            continue
        parsed = parse_github_time(str(created))
        if latest_dt is None or parsed > latest_dt:
            latest = str(created)
            latest_dt = parsed
    if latest:
        return latest
    created_at = issue.get("created_at") or issue.get("createdAt")
    return str(created_at) if created_at else None


def should_comment_on_stale_issue(
    issue: Mapping[str, Any],
    comments: Sequence[Mapping[str, Any]] | None,
    *,
    now: datetime | None = None,
    min_age_hours: float = STALE_COMMENT_AFTER_HOURS,
) -> bool:
    hours = hours_since(latest_watchdog_notice_at(issue, comments), now=now)
    if hours is None:
        return True
    return hours >= float(min_age_hours)


def list_successful_runs(
    runner: GhRunner = default_gh_runner,
    *,
    limit: int = 30,
) -> list[dict[str, Any]]:
    listed = _gh(
        runner,
        "run",
        "list",
        "--workflow",
        WORKFLOW_FILE,
        "--status",
        "success",
        "--limit",
        str(limit),
        "--json",
        "databaseId,updatedAt,createdAt,event,displayTitle",
    )
    payload = json.loads(listed.stdout or "[]")
    return payload if isinstance(payload, list) else []


def view_run_jobs(run_id: int | str, runner: GhRunner = default_gh_runner) -> dict[str, Any]:
    viewed = _gh(runner, "run", "view", str(run_id), "--json", "jobs")
    payload = json.loads(viewed.stdout or "{}")
    return payload if isinstance(payload, dict) else {}


def latest_actual_data_update_at(
    runs: Sequence[Mapping[str, Any]] | None,
    *,
    runner: GhRunner = default_gh_runner,
) -> str | None:
    """Return the newest successful run that actually executed the indexer.

    Skipped schedule slots and smoke-only dispatches succeed without updating
    data, so they must not refresh the 48-hour watchdog clock.
    """
    for run in runs or []:
        run_id = run.get("databaseId") or run.get("database_id") or run.get("id")
        updated_at = run.get("updatedAt") or run.get("updated_at")
        if not run_id or not updated_at:
            continue
        try:
            jobs_payload = view_run_jobs(run_id, runner)
        except Exception:
            continue
        if run_performed_data_update(jobs_payload):
            return str(updated_at)
    return None


def resolve_last_data_update_at(
    *,
    runner: GhRunner = default_gh_runner,
    stats_path: str | None = None,
    last_updated: str | None = None,
) -> str | None:
    stats_updated = last_updated if last_updated is not None else load_stats_last_updated(stats_path)
    run_updated = latest_actual_data_update_at(list_successful_runs(runner), runner=runner)
    return newest_timestamp(stats_updated, run_updated)


def apply_watchdog_result(
    freshness: Mapping[str, Any],
    *,
    actions_url: str,
    runner: GhRunner = default_gh_runner,
    now: datetime | None = None,
) -> str:
    """Open, comment, or close the index-health issue. Returns a status line."""
    ensure_label(runner)
    issue = open_health_issue(runner)

    if freshness.get("stale"):
        owned = bool(issue) and opened_by_watchdog(issue.get("title"), issue.get("body"))
        body = stale_issue_body(freshness, actions_url=actions_url, include_marker=not issue or owned)
        if issue:
            viewed = issue_view(int(issue["number"]), runner)
            if not issue.get("created_at"):
                issue["created_at"] = viewed.get("createdAt") or viewed.get("created_at")
            comments = viewed.get("comments") if isinstance(viewed.get("comments"), list) else []
            if not should_comment_on_stale_issue(issue, comments, now=now):
                return (
                    f"Skipped stale comment on health issue #{issue['number']}; "
                    f"last watchdog notice is newer than {int(STALE_COMMENT_AFTER_HOURS)} hours."
                )
            _gh(runner, "issue", "comment", str(issue["number"]), "--body", body)
            return f"Commented on existing health issue #{issue['number']}."
        created = _gh(
            runner,
            "issue",
            "create",
            "--title",
            ISSUE_TITLE,
            "--label",
            LABEL,
            "--body",
            body,
        )
        return created.stdout.strip() or "Opened a new health issue."

    if issue and opened_by_watchdog(issue.get("title"), issue.get("body")):
        _gh(
            runner,
            "issue",
            "comment",
            str(issue["number"]),
            "--body",
            recovery_comment(freshness, actions_url=actions_url),
        )
        _gh(runner, "issue", "close", str(issue["number"]))
        return f"Closed watchdog health issue #{issue['number']}."

    return "Last successful data update is fresh; leaving issues unchanged."


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Alert when the index has not had a successful data update recently.")
    parser.add_argument(
        "--updated-at",
        default=None,
        help="Override the last data-update timestamp. Used by tests.",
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
        "--now",
        default=None,
        help="Override the current UTC time as ISO-8601. Used by tests.",
    )
    parser.add_argument(
        "--stale-after-hours",
        type=float,
        default=STALE_AFTER_HOURS,
        help="Hours after which a successful run is considered stale.",
    )
    parser.add_argument("--json", action="store_true", help="Print the freshness result as JSON")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Evaluate freshness without opening or closing issues.",
    )
    return parser


def main(argv: list[str] | None = None, runner: GhRunner = default_gh_runner) -> int:
    args = build_parser().parse_args(argv)
    now = parse_github_time(args.now) if args.now else None
    updated_at = args.updated_at
    if updated_at is None:
        updated_at = resolve_last_data_update_at(
            runner=runner,
            stats_path=args.stats,
            last_updated=args.last_updated,
        )

    freshness = evaluate_run_freshness(
        updated_at,
        now=now,
        stale_after_hours=args.stale_after_hours,
    )
    repository = os.environ.get("GITHUB_REPOSITORY") or "hfip/Shahid-artwork-index"
    server_url = os.environ.get("GITHUB_SERVER_URL") or "https://github.com"
    actions_url = actions_page_url(repository, server_url)

    if args.json:
        payload = dict(freshness)
        payload["actions_url"] = actions_url
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif freshness["stale"]:
        if freshness["has_successful_run"]:
            print(
                "Last successful data update is stale: "
                f"{format_hours(freshness['hours'])} hours ago."
            )
        else:
            print("No successful data update was found.")
        print(f"Actions: {actions_url}")
    else:
        print(
            "Last successful data update is fresh: "
            f"{format_hours(freshness['hours'])} hours ago."
        )

    if args.dry_run:
        return 1 if freshness["stale"] else 0

    status = apply_watchdog_result(freshness, actions_url=actions_url, runner=runner, now=now)
    print(status)
    return 1 if freshness["stale"] else 0


if __name__ == "__main__":
    sys.exit(main())
