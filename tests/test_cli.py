import json

import pytest
from click.testing import CliRunner
from conftest import bundle

from helmer import workflow
from helmer.cli import main
from helmer.store import HelmerError, Store, write_new


def invoke(root, *args, ok=True):
    result = CliRunner().invoke(main, ["--project-dir", str(root), *args])
    assert result.exit_code == (0 if ok else 2), (result.output, result.exception)
    data = json.loads(result.output)
    assert set(data) == {"status", "command", "data", "warnings", "errors", "next_steps"}
    return data


def test_cli_full_workflow(tmp_path, definition):
    spec = tmp_path / "spec.json"
    write_new(spec, definition)
    root = tmp_path / "project with spaces"
    assert invoke(root, "next")["data"]["stage"] == "define"
    assert not root.exists()
    invoke(root, "study", "validate", str(spec))
    invoke(root, "study", "import", str(spec))
    for number in (1, 2):
        guidance = invoke(root, "next")["data"]
        assert guidance["action"]["argv"] == ["helmer", "--project-dir", str(root), "round", "open"]
        invoke(root, "round", "open")
        state = Store(root).load()
        data = bundle(state, (300,) * 4, (8,) * 4)
        path = tmp_path / f"r{number}.json"
        write_new(path, data)
        invoke(root, "responses", "import", str(path))
        assert invoke(root, "next")["data"]["stage"] == "ready_to_close"
        invoke(root, "round", "close")
        invoke(root, "round", "release")
    invoke(root, "validate")
    assert invoke(root, "next")["data"]["stage"] == "complete"
    report_path = tmp_path / "report.md"
    invoke(root, "report", "--format", "markdown", "--output", str(report_path))
    assert "synthetic workflow pilot" in report_path.read_text()
    assert "Stopping reason: consensus" in report_path.read_text()
    assert invoke(root, "report", "--output", str(report_path), ok=False)["errors"][0]["code"] == "already_exists"
    assert invoke(root, "round", "open", ok=False)["errors"][0]["code"] == "study_complete"


@pytest.mark.parametrize("args", [["nonsense"], ["round", "packet"], ["study", "import", "missing.json"], ["--bad"]])
def test_parse_errors_are_json(tmp_path, args):
    assert invoke(tmp_path, *args, ok=False)["status"] == "error"


def test_commands_outside_project_fail_cleanly(tmp_path):
    data = invoke(tmp_path, "status", ok=False)
    assert data["errors"][0]["code"] == "not_initialized"


def test_invalid_bundle_does_not_initialize(tmp_path):
    path = tmp_path / "bad.json"
    write_new(path, {"title": "Incomplete"})
    invoke(tmp_path, "study", "import", str(path), ok=False)
    assert not (tmp_path / ".helmer").exists()


def test_state_durable_immutable_and_hash_checked(tmp_path, definition):
    store = Store(tmp_path)
    store.update("study.imported", lambda s: workflow.initialize(s, definition), initialize=True)
    first_path = store.events / "00000001.json"
    original = first_path.read_bytes()
    store.update("round.opened", workflow.open_round)
    assert first_path.read_bytes() == original
    assert Store(tmp_path).load()["rounds"][0]["number"] == 1
    with pytest.raises(HelmerError, match="already exists"):
        store.update("study.imported", lambda s: workflow.initialize(s, definition), initialize=True)
    # Corrupt a historical event and verify that even latest-state reads refuse it.
    first_path.write_text(original.decode().replace("Battery deployment", "Changed deployment"))
    with pytest.raises(HelmerError, match="Invalid event chain"):
        store.load()


def test_failed_operation_does_not_commit(tmp_path, definition):
    store = Store(tmp_path)
    store.update("study.imported", lambda s: workflow.initialize(s, definition), initialize=True)
    store.update("round.opened", workflow.open_round)
    with pytest.raises(HelmerError):
        store.update("round.closed", workflow.close_round)
    assert len(store.history()) == 2
    assert store.load()["rounds"][0]["status"] == "open"


def test_bundled_guide_and_example(tmp_path):
    assert "Consensus and stopping" in invoke(tmp_path, "guide")["data"]["guide"]
    assert invoke(tmp_path, "study", "example")["data"]["specification"]["source"] == "synthetic"
    assert invoke(tmp_path, "version")["data"]["version"] == "0.1.0"
