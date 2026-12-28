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
