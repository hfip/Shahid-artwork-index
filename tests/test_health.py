import json
from pathlib import Path

from shahid_index.health import evaluate_index_health, load_stats_file, main


def test_health_passes_when_catalog_is_stable():
    result = evaluate_index_health(
        {"total_titles": 1000},
        {"total_titles": 990},
        titles_saved=990,
    )
    assert result["healthy"] is True
    assert result["reasons"] == []


def test_health_flags_drop_over_five_percent():
    result = evaluate_index_health(
        {"total_titles": 1000},
        {"total_titles": 940},
        titles_saved=940,
    )
    assert result["healthy"] is False
    assert any("dropped from 1000 to 940" in reason for reason in result["reasons"])


def test_health_flags_zero_titles_saved_when_catalog_existed():
    result = evaluate_index_health(
        {"total_titles": 12},
        {"total_titles": 12},
        titles_saved=0,
    )
    assert result["healthy"] is False
    assert any("saved 0 titles" in reason for reason in result["reasons"])


def test_health_allows_empty_previous_catalog():
    result = evaluate_index_health({}, {"total_titles": 0}, titles_saved=0)
    assert result["healthy"] is True


def test_health_cli_reads_stats_files(tmp_path: Path, capsys):
    previous = tmp_path / "previous.json"
    current = tmp_path / "current.json"
    previous.write_text(json.dumps({"total_titles": 200}), encoding="utf-8")
    current.write_text(json.dumps({"total_titles": 100}), encoding="utf-8")
    assert load_stats_file(previous)["total_titles"] == 200
    assert main(["--previous", str(previous), "--current", str(current), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["healthy"] is False


def test_health_cli_writes_skipped_publish_summary(tmp_path: Path, monkeypatch):
    previous = tmp_path / "previous.json"
    current = tmp_path / "current.json"
    summary = tmp_path / "summary.md"
    previous.write_text(json.dumps({"total_titles": 200}), encoding="utf-8")
    current.write_text(json.dumps({"total_titles": 100}), encoding="utf-8")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert main(["--previous", str(previous), "--current", str(current), "--json"]) == 1
    text = summary.read_text(encoding="utf-8")
    assert "Catalog health check failed. Data was not committed or published." in text
    assert "dropped from 200 to 100" in text
