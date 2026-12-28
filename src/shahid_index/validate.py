from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from shahid_index.config import repo_root

SCHEMA_FILES = {
    "catalog": "catalog.schema.json",
    "stats": "stats.schema.json",
    "recent": "recent.schema.json",
    "title": "title.schema.json",
}
MAX_REPORTED_ERRORS = 20
PAGES_SCHEMA_BASE = "https://hfip.github.io/Shahid-artwork-index/schema"


class ValidationError(RuntimeError):
    """Raised when exported index files fail schema or sanity checks."""


def schema_dir(root: Path | None = None) -> Path:
    return (root or repo_root()) / "schema"


def load_schema(name: str, root: Path | None = None) -> dict[str, Any]:
    path = schema_dir(root) / SCHEMA_FILES[name]
    return json.loads(path.read_text(encoding="utf-8"))


def _validator(name: str, root: Path | None = None):
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise ValidationError(
            "jsonschema is required for --mode validate. Install with: pip install jsonschema"
        ) from exc
    schema = load_schema(name, root)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValidationError(f"Missing file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON in {path}: {exc}") from exc


def _format_error(path: Path, error: Any) -> str:
    location = ".".join(str(part) for part in error.absolute_path)
    where = f"{path}:{location}" if location else str(path)
    return f"{where}: {error.message}"


def _collect_schema_errors(validator: Any, payload: Any, path: Path, limit: int) -> list[str]:
    errors: list[str] = []
    for error in validator.iter_errors(payload):
        errors.append(_format_error(path, error))
        if len(errors) >= limit:
            break
    return errors


def _as_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def sanity_check_dataset(
    *,
    catalog: dict[str, Any],
    stats: dict[str, Any],
    recent: dict[str, Any],
    titles: list[dict[str, Any]],
    title_paths: list[Path],
) -> list[str]:
    errors: list[str] = []
    catalog_titles = list(catalog.get("titles") or [])
    catalog_ids = [item.get("id") for item in catalog_titles]
    title_ids = [item.get("id") for item in titles]

    duplicate_catalog = sorted({item_id for item_id in catalog_ids if catalog_ids.count(item_id) > 1})
    if duplicate_catalog:
        errors.append(f"catalog.json has duplicate ids: {duplicate_catalog[:10]}")

    duplicate_titles = sorted({item_id for item_id in title_ids if title_ids.count(item_id) > 1})
    if duplicate_titles:
        errors.append(f"titles/*.json has duplicate ids: {duplicate_titles[:10]}")

    if catalog.get("count") != len(catalog_titles):
        errors.append(
            f"catalog.json count {catalog.get('count')} does not match titles array length {len(catalog_titles)}"
        )
    if len(catalog_titles) != len(titles):
        errors.append(
            f"catalog.json lists {len(catalog_titles)} titles but data/titles has {len(titles)} files"
        )
    if stats.get("total_titles") != len(catalog_titles):
        errors.append(
            f"stats.total_titles {stats.get('total_titles')} does not match catalog count {len(catalog_titles)}"
        )

    catalog_id_set = set(catalog_ids)
    title_id_set = set(title_ids)
    missing_files = sorted(catalog_id_set - title_id_set)
    extra_files = sorted(title_id_set - catalog_id_set)
    if missing_files:
        errors.append(f"catalog ids missing title files: {missing_files[:10]}")
    if extra_files:
        errors.append(f"title files missing from catalog: {extra_files[:10]}")

    for path, record in zip(title_paths, titles, strict=True):
        expected = path.stem
        actual = record.get("id")
        if str(actual) != expected:
            errors.append(f"{path}: filename id {expected} does not match record id {actual}")

    available = sum(1 for item in catalog_titles if item.get("available") is True)
    unavailable = sum(1 for item in catalog_titles if item.get("available") is False)
    movies = sum(1 for item in catalog_titles if item.get("type") == "MOVIE")
    series = sum(1 for item in catalog_titles if item.get("type") == "SERIES")
    programs = sum(1 for item in catalog_titles if item.get("type") == "PROGRAM")
    episodes = sum(_as_int(item.get("episode_count")) for item in catalog_titles)
    originals = sum(1 for item in catalog_titles if item.get("shahid_original") is True)
    posters = sum(1 for item in catalog_titles if item.get("has_poster") is True)
    logos = sum(1 for item in catalog_titles if item.get("has_logo") is True)
    backdrops = sum(1 for item in catalog_titles if item.get("has_backdrop") is True)
    matched = sum(1 for item in catalog_titles if item.get("tmdb_matched") is True)

    expected_stats = {
        "available_titles": available,
        "unavailable_titles": unavailable,
        "movies": movies,
        "series": series,
        "programs": programs,
        "episodes": episodes,
        "shahid_originals": originals,
        "poster_coverage": posters,
        "logo_coverage": logos,
        "backdrop_coverage": backdrops,
        "tmdb_matched": matched,
    }
    for key, expected in expected_stats.items():
        if stats.get(key) != expected:
            errors.append(f"stats.{key} {stats.get(key)} does not match catalog value {expected}")

    if stats.get("available_titles", 0) + stats.get("unavailable_titles", 0) != stats.get("total_titles"):
        errors.append("stats available_titles + unavailable_titles does not equal total_titles")
    if (
        stats.get("movies", 0) + stats.get("series", 0) + stats.get("programs", 0)
        != stats.get("total_titles")
    ):
        errors.append("stats movies + series + programs does not equal total_titles")

    recent_items = list(recent.get("items") or [])
    if recent.get("count") != len(recent_items):
        errors.append(
            f"recent.json count {recent.get('count')} does not match items length {len(recent_items)}"
        )
    return errors


def validate_dataset(root: Path | None = None, *, data_dir: Path | None = None) -> dict[str, Any]:
    base = (root or repo_root()).resolve()
    data = (data_dir or (base / "data")).resolve()
    titles_dir = data / "titles"
    errors: list[str] = []

    catalog_path = data / "catalog.json"
    stats_path = data / "stats.json"
    recent_path = data / "recent.json"
    catalog = _load_json(catalog_path)
    stats = _load_json(stats_path)
    recent = _load_json(recent_path)

    remaining = MAX_REPORTED_ERRORS
    for name, payload, path in (
        ("catalog", catalog, catalog_path),
        ("stats", stats, stats_path),
        ("recent", recent, recent_path),
    ):
        found = _collect_schema_errors(_validator(name, base), payload, path, remaining)
        errors.extend(found)
        remaining = max(0, MAX_REPORTED_ERRORS - len(errors))

    title_validator = _validator("title", base)
    discovered_paths = sorted(titles_dir.glob("*.json")) if titles_dir.exists() else []
    titles: list[dict[str, Any]] = []
    title_paths: list[Path] = []
    if not discovered_paths:
        errors.append(f"No title files found in {titles_dir}")
    for path in discovered_paths:
        try:
            record = _load_json(path)
        except ValidationError as exc:
            errors.append(str(exc))
            continue
        if not isinstance(record, dict):
            errors.append(f"{path}: title record must be an object")
            continue
        titles.append(record)
        title_paths.append(path)
        if remaining > 0:
            found = _collect_schema_errors(title_validator, record, path, remaining)
            errors.extend(found)
            remaining = max(0, MAX_REPORTED_ERRORS - len(errors))

    if isinstance(catalog, dict) and isinstance(stats, dict) and isinstance(recent, dict):
        errors.extend(
            sanity_check_dataset(
                catalog=catalog,
                stats=stats,
                recent=recent,
                titles=titles,
                title_paths=title_paths,
            )
        )

    unique_errors = list(dict.fromkeys(errors))
    return {
        "ok": not unique_errors,
        "error_count": len(unique_errors),
        "errors": unique_errors[:MAX_REPORTED_ERRORS],
        "titles": len(titles),
        "schema_base": PAGES_SCHEMA_BASE,
    }


def write_step_summary(result: dict[str, Any]) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    lines = ["## Index validation", ""]
    if result.get("ok"):
        lines.append(f"Validated {result.get('titles', 0)} title files against the JSON Schemas.")
    else:
        lines.append("Validation failed. Data was not committed.")
        lines.append("")
        for error in result.get("errors") or []:
            lines.append(f"- `{error}`")
        extra = int(result.get("error_count") or 0) - len(result.get("errors") or [])
        if extra > 0:
            lines.append(f"- …and {extra} more")
    lines.append("")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate exported Shahid index JSON files.")
    parser.add_argument("--root", type=Path, default=None, help="Repository root")
    parser.add_argument("--data-dir", type=Path, default=None, help="Directory that holds catalog JSON")
    parser.add_argument("--json", action="store_true", help="Print the validation result as JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = validate_dataset(args.root, data_dir=args.data_dir)
    except ValidationError as exc:
        result = {"ok": False, "error_count": 1, "errors": [str(exc)], "titles": 0}
    write_step_summary(result)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["ok"]:
        print(f"Validation passed for {result.get('titles', 0)} titles.")
    else:
        print("Validation failed:")
        for error in result.get("errors") or []:
            print(f"- {error}")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
