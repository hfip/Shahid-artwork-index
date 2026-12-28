from shahid_index.cli import build_parser
from shahid_index.config import load_settings


def test_cli_modes_and_flags():
    parser = build_parser()
    args = parser.parse_args(["--mode", "smoke"])
    assert args.mode == "smoke"
    args = parser.parse_args(
        ["--mode", "backfill", "--max-titles", "40", "--with-episodes", "--tmdb"]
    )
    assert args.max_titles == 40
    assert args.with_episodes is True
    assert args.tmdb is True
    args = parser.parse_args(["--mode", "daily", "--no-episodes", "--no-tmdb"])
    assert args.with_episodes is False
    assert args.tmdb is False
    args = parser.parse_args(["--mode", "backfill"])
    assert args.tmdb is None
    args = parser.parse_args(["--mode", "backfill", "--max-titles", "0", "--workers", "6"])
    assert args.max_titles == 0
    assert args.workers == 6
    args = parser.parse_args(["--mode", "daily", "--time-budget-minutes", "75"])
    assert args.time_budget_minutes == 75
    args = parser.parse_args(["--mode", "validate"])
    assert args.mode == "validate"


def test_tmdb_toggle_requires_key_and_honors_no_tmdb(monkeypatch, tmp_path):
    monkeypatch.delenv("TMDB_API_KEY", raising=False)
    settings = load_settings(root=tmp_path)
    assert settings.tmdb_enabled is False
    monkeypatch.setenv("TMDB_API_KEY", "test-key")
    enabled = load_settings(root=tmp_path)
    assert enabled.tmdb_enabled is True
    requested = load_settings(root=tmp_path, tmdb=True)
    assert requested.tmdb_enabled is True
    disabled = load_settings(root=tmp_path, tmdb=False)
    assert disabled.tmdb_enabled is False
