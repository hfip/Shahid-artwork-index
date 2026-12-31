from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "update-index.yml"
HEALTH_GATE = "steps.health.outcome == 'success'"


def _workflow_text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def _job_block(text: str, job_id: str) -> str:
    marker = f"\n  {job_id}:\n"
    start = text.find(marker)
    assert start != -1, f"missing job {job_id}"
    rest = text[start + 1 :]
    next_job = None
    for line in rest.splitlines()[1:]:
        if line.startswith("  ") and not line.startswith("    ") and line.endswith(":"):
            next_job = line
            break
    if next_job is None:
        return rest
    end = rest.find(f"\n{next_job}\n")
    return rest if end == -1 else rest[:end]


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
    steps = _workflow_steps(_workflow_text())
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
    assert "steps.health.outcome" in _workflow_text()
    assert report["if"] == "${{ always() }}"


def test_workflow_keeps_primary_cron_and_adds_backup_slots():
    text = _workflow_text()
    assert 'cron: "30 21 * * *"' in text
    assert 'cron: "30 23 * * *"' in text
    assert 'cron: "30 2 * * *"' in text
    assert "concurrency:" in text
    assert "group: update-index" in text
    assert "--time-budget-minutes 75" in text


def test_schedule_guard_runs_in_a_separate_job_outside_the_concurrency_group():
    text = _workflow_text()
    guard = _job_block(text, "guard")
    update = _job_block(text, "update")
    steps = _workflow_steps(text)
    guard_step = steps["Check whether today's update already ran"]
    indexer = steps["Run indexer"]
    smoke = steps["Smoke check Shahid reachability"]
    validate = steps["Validate exported index"]
    commit = steps["Commit meaningful catalog changes"]

    assert "\nconcurrency:\n" not in text
    assert "concurrency:" not in guard
    assert "needs:" not in guard
    assert "outputs:" in guard
    assert "skip: ${{ steps.guard.outputs.skip }}" in guard
    assert guard_step["id"] == "guard"
    assert "python -m shahid_index.schedule_guard" in guard
    assert "FORCE: ${{ github.event.inputs.force }}" in guard

    assert "needs: guard" in update
    assert "needs.guard.outputs.skip != 'true'" in update
    assert "concurrency:" in update
    assert "group: update-index" in update
    assert "cancel-in-progress: false" in update
    assert "queue:" not in text
    assert "github.event.inputs.mode != 'smoke'" in indexer["if"]
    assert "steps.guard.outputs.skip" not in indexer["if"]
    assert "if:" not in smoke
    assert "github.event.inputs.mode != 'smoke'" in validate["if"]
    assert "github.event.inputs.mode != 'smoke'" in commit["if"]
    assert "workflow_dispatch:" in text
    assert "force:" in text


def test_skipped_schedule_guard_does_not_start_the_update_job():
    text = _workflow_text()
    update = _job_block(text, "update")
    assert "if: ${{ needs.guard.outputs.skip != 'true' }}" in update
    assert "Check whether today's update already ran" not in update


def test_release_upload_retries_with_backoff_and_size_check():
    text = _workflow_text()
    publish = text.split("- name: Publish SQLite release asset", 1)[1]
    publish = publish.split("- name: Report index health", 1)[0]
    assert "for attempt in 1 2 3; do" in publish
    assert "gh release upload data-latest data/shahid.sqlite.gz --clobber" in publish
    assert "gh release create data-latest" in publish
    assert "sleep $((attempt * 5))" in publish
    assert "remote_size" in publish
    assert "local_size" in publish


def test_commit_push_rebase_prefers_indexer_generated_data():
    text = _workflow_text()
    assert "git pull --rebase -X theirs origin main" in text
    assert "for attempt in 1 2 3 4 5; do" in text
    assert "git rebase --abort" in text
    assert "group: update-index" in text
