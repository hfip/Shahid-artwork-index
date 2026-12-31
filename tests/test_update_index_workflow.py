from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "update-index.yml"
HEALTH_GATE = "steps.health.outcome == 'success'"


def _workflow_steps(text: str) -> dict[str, dict[str, str]]:
    steps: dict[str, dict[str, str]] = {}
    current: dict[str, str] | None = None
    for raw in text.splitlines():
        if raw.startswith("      - name: "):
            name = raw.split(":", 1)[1].strip()
            current = {}
            steps[name] = current
            continue
        if current is None:
            continue
        if raw.startswith("      - "):
            current = None
            continue
        stripped = raw.strip()
        if stripped.startswith("id: "):
            current["id"] = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("if: "):
            current["if"] = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("continue-on-error:"):
            current["continue-on-error"] = stripped.split(":", 1)[1].strip()
    return steps


def test_commit_and_release_require_successful_health_outcome():
    steps = _workflow_steps(WORKFLOW.read_text(encoding="utf-8"))
    health = steps["Check index health"]
    commit = steps["Commit meaningful catalog changes"]
    publish = steps["Publish SQLite release asset"]
    report = steps["Report index health"]

    assert health["id"] == "health"
    assert health["continue-on-error"] == "true"
    assert HEALTH_GATE in commit["if"]
    assert HEALTH_GATE in publish["if"]
    assert "steps.health.conclusion" not in commit["if"]
    assert "steps.health.conclusion" not in publish["if"]
    assert "steps.health.outcome" in WORKFLOW.read_text(encoding="utf-8")
    assert report["if"] == "${{ always() }}"


def test_workflow_keeps_primary_cron_and_adds_backup_slots():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert 'cron: "30 21 * * *"' in text
    assert 'cron: "30 23 * * *"' in text
    assert 'cron: "30 2 * * *"' in text
    assert "concurrency:" in text
    assert "group: update-index" in text
    assert "--time-budget-minutes 75" in text


def test_schedule_guard_skips_heavy_steps_without_failing_the_job():
    text = WORKFLOW.read_text(encoding="utf-8")
    steps = _workflow_steps(text)
    guard = steps["Check whether today's update already ran"]
    installer = steps["Run indexer"]
    smoke = steps["Smoke check Shahid reachability"]
    validate = steps["Validate exported index"]
    commit = steps["Commit meaningful catalog changes"]

    assert guard["id"] == "guard"
    assert "steps.guard.outputs.skip != 'true'" in installer["if"]
    assert "steps.guard.outputs.skip != 'true'" in smoke["if"]
    assert "steps.guard.outputs.skip != 'true'" in validate["if"]
    assert "steps.guard.outputs.skip != 'true'" in commit["if"]
    assert "python -m shahid_index.schedule_guard" in text
    assert "workflow_dispatch:" in text


def test_commit_push_rebase_prefers_indexer_generated_data():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "git pull --rebase -X theirs origin main" in text
    assert "for attempt in 1 2 3 4 5; do" in text
    assert "git rebase --abort" in text
    assert "group: update-index" in text
