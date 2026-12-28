from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Mapping

TITLE_DROP_THRESHOLD = 0.05


def _as_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def load_stats_file(path: Path | str | None) -> dict[str, Any]:
    if not path:
        return {}
    stats_path = Path(path)
    if not stats_path.exists():
        return {}
    try:
        payload = json.loads(stats_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def evaluate_index_health(
    previous_stats: Mapping[str, Any] | None,
    current_stats: Mapping[str, Any] | None,
    *,
    titles_saved: int | None = None,
    drop_threshold: float = TITLE_DROP_THRESHOLD,
) -> dict[str, Any]:
    """Return whether the published catalog still looks intact.

    A run is unhealthy when titles fall by more than ``drop_threshold`` versus
    the previous ``stats.json``, or when the run saved 0 titles after a catalog
    already existed.
    """
    previous = previous_stats or {}
    current = current_stats or {}
    previous_total = _as_int(previous.get("total_titles"))
    current_total = _as_int(current.get("total_titles"))
    saved = current_total if titles_saved is None else _as_int(titles_saved)
    reasons: list[str] = []

    if previous_total > 0 and saved == 0:
        reasons.append(
            f"The run saved 0 titles, but the previous catalog had {previous_total} titles."
        )
    if previous_total > 0:
        minimum = previous_total * (1.0 - float(drop_threshold))
        if current_total < minimum:
            drop_pct = ((previous_total - current_total) / previous_total) * 100
            reasons.append(
                "Total titles dropped from "
                f"{previous_total} to {current_total} "
                f"({drop_pct:.1f}% decline; threshold is {float(drop_threshold) * 100:.0f}%)."
            )

    return {
        "healthy": not reasons,
        "reasons": reasons,
        "previous_total_titles": previous_total,
        "current_total_titles": current_total,
        "titles_saved": saved,
        "drop_threshold": float(drop_threshold),
    }


def write_step_summary(result: dict[str, Any]) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    lines = ["## Index health", ""]
    if result.get("healthy"):
        lines.append("Catalog health check passed.")
    else:
        lines.append("Catalog health check failed. Data was not committed or published.")
        lines.append("")
        for reason in result.get("reasons") or []:
            lines.append(f"- {reason}")
    lines.append("")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Check Shahid index catalog health.")
    parser.add_argument("--previous", required=True, help="Path to the previous stats.json")
    parser.add_argument("--current", required=True, help="Path to the current stats.json")
    parser.add_argument(
        "--titles-saved",
        type=int,
        default=None,
        help="Titles saved by this run. Defaults to current total_titles.",
    )
    parser.add_argument("--json", action="store_true", help="Print the health result as JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = evaluate_index_health(
        load_stats_file(args.previous),
        load_stats_file(args.current),
        titles_saved=args.titles_saved,
    )
    write_step_summary(result)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["healthy"]:
        print("Index health check passed.")
    else:
        print("Index health check failed:")
        for reason in result["reasons"]:
            print(f"- {reason}")
    return 0 if result["healthy"] else 1


if __name__ == "__main__":
    sys.exit(main())
