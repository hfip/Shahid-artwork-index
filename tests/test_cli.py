from shahid_index.cli import build_parser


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
    args = parser.parse_args(["--mode", "daily", "--no-episodes"])
    assert args.with_episodes is False
    args = parser.parse_args(["--mode", "backfill", "--max-titles", "0", "--workers", "6"])
    assert args.max_titles == 0
    assert args.workers == 6
