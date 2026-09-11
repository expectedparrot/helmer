import json

import pytest
from conftest import bundle

edsl = pytest.importorskip("edsl")

from edsl import Jobs, Model, Results  # noqa: E402
from edsl.results import Result  # noqa: E402

from helmer import fielding, workflow  # noqa: E402
from helmer.store import HelmerError  # noqa: E402


def result_for(jobs, **overrides):
    values = dict(agent=jobs.agents[0], scenario=jobs.scenarios[0], model=Model("test"), iteration=0,
                  answer={"value_capacity": 300, "rationale_capacity": "Capacity rationale.",
                          "value_priority": 8, "rationale_priority": "Priority rationale."})
    values.update(overrides)
    return Result(**values)


def test_native_jobs_round_trip_and_no_models(tmp_path, state):
    manifest = fielding.build(state, tmp_path / "round-1")
    assert manifest["expected_answer_count"] == 16
    assert len(manifest["assignments"]) == 4
    for assignment in manifest["assignments"]:
        loaded = Jobs.git.load(assignment["jobs"])
        assert len(loaded.models) == 0
        assert len(loaded.agents) == len(loaded.scenarios) == 1
        assert loaded.scenarios[0]["expert_id"] == assignment["expert_id"]
        assert loaded.survey.question_names == ["value_capacity", "rationale_capacity", "value_priority", "rationale_priority"]
    with pytest.raises(HelmerError, match="overwrite"):
        fielding.build(state, tmp_path / "round-1")


def test_native_results_import(tmp_path, state):
    jobs = fielding.build_jobs(state, "e1")
    results = Results(survey=jobs.survey, data=[result_for(jobs)])
    path = tmp_path / "results.ep"
    results.git.save(path)
    data, provenance = fielding.normalize(state, path, "synthetic")
    outcome = workflow.ingest(state, data, provenance)
    assert outcome["added"] == 2
    assert len(provenance["sha256"]) == 64
    assert provenance["rows"][0]["model"]["model"] == "test"


def test_second_round_jobs_do_not_leak_other_experts(state):
    workflow.ingest(state, bundle(state))
    workflow.close_round(state)
    workflow.release_feedback(state)
    workflow.open_round(state)
    jobs = fielding.build_jobs(state, "e1")
    serialized = json.dumps(jobs.to_dict())
    assert "Private rationale from e1" in serialized
    assert "Private rationale from e2" not in serialized
    assert "Policy pilot" not in serialized


def test_human_prompts_show_prose_without_internal_metadata(state):
    from jinja2 import Template

    jobs = fielding.build_jobs(state, "e1")
    rendered = Template(jobs.survey.questions[0].question_text).render(**jobs.scenarios[0])
    assert state["study"]["items"][0]["text"] in rendered
    assert state["study"]["context"] in rendered
    assert "study_hash" not in rendered
    assert "packet_json" not in rendered
    assert "consensus_iqr" not in rendered


@pytest.mark.parametrize("alter", ["round", "study_hash", "packet_hash", "expert_id", "iteration", "missing"])
def test_bad_results_rejected(tmp_path, state, alter):
    jobs = fielding.build_jobs(state, "e1")
    if alter in {"round", "study_hash", "packet_hash", "expert_id"}:
        jobs.scenarios[0][alter] = 99 if alter == "round" else "wrong"
    result = result_for(jobs, iteration=1) if alter == "iteration" else result_for(jobs)
    if alter == "missing":
        result.answer.pop("value_capacity")
    path = tmp_path / "bad.ep"
    Results(survey=jobs.survey, data=[result]).git.save(path)
    with pytest.raises((HelmerError, ValueError)):
        data, provenance = fielding.normalize(state, path, "synthetic")
        workflow.ingest(state, data, provenance)
