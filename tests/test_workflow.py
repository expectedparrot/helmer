import copy
import json

import pytest
from conftest import bundle
from pydantic import ValidationError

from helmer import workflow
from helmer.analysis import quantile, summarize
from helmer.models import Study
from helmer.store import HelmerError


def finish_round(state, data=None):
    workflow.ingest(state, data or bundle(state))
    workflow.close_round(state)
    workflow.release_feedback(state)


def test_exact_statistics_and_two_round_stop(state):
    finish_round(state)
    summary = state["rounds"][0]["summaries"]["capacity"]
    assert summary["median"] == 300
    assert (summary["q1"], summary["q3"], summary["iqr"]) == (225, 395, 170)
    assert summary["agreement_fraction"] == 0
    assert summary["outside_agreement_count"] == 4
    assert summary["consensus"] is False
    assert state["stop_reason"] is None
    workflow.open_round(state)
    finish_round(state, bundle(state, (260, 280, 300, 340), (7, 8, 8, 9)))
    summary = state["rounds"][1]["summaries"]["capacity"]
    assert (summary["median"], summary["iqr"], summary["agreement_fraction"]) == (290, 35, 1)
    assert summary["stability"] == {"paired_n": 4, "median_absolute_change": 70,
                                     "maximum_absolute_change": 160, "stable": False, "lost_since_prior": 0}
    assert state["stop_reason"] == "consensus"
    with pytest.raises(HelmerError, match="stopped"):
        workflow.open_round(state)


def test_stable_disagreement_stops_at_max_rounds(state):
    for number in range(1, 4):
        if number > 1:
            workflow.open_round(state)
        finish_round(state)
    assert state["stop_reason"] == "max_rounds"
    assert state["rounds"][-1]["summaries"]["capacity"]["stability"]["stable"] is True
    assert state["rounds"][-1]["summaries"]["capacity"]["consensus"] is False


def test_consensus_cannot_stop_after_first_round(state):
    finish_round(state, bundle(state, (300,) * 4, (8,) * 4))
    assert state["stop_reason"] is None


def test_feedback_is_required_and_round_is_immutable(state):
    with pytest.raises(HelmerError, match="release feedback"):
        workflow.open_round(state)
    with pytest.raises(HelmerError, match="after closing"):
        workflow.release_feedback(state)
    workflow.ingest(state, bundle(state))
    workflow.close_round(state)
    with pytest.raises(HelmerError, match="release feedback"):
        workflow.open_round(state)
    with pytest.raises(HelmerError, match="open round"):
        workflow.ingest(state, bundle(state))
    workflow.release_feedback(state)
    with pytest.raises(HelmerError, match="once"):
        workflow.release_feedback(state)


def test_quorum_per_item_no_imputation(state):
    data = bundle(state)
    data["responses"] = data["responses"][:5]
    workflow.ingest(state, data)
    with pytest.raises(HelmerError, match="priority"):
        workflow.close_round(state)
    assert state["rounds"][0]["status"] == "open"
    assert len(workflow.coverage(state)["missing"]) == 3
    remainder = bundle(state)
    remainder["responses"] = remainder["responses"][5:6]
    workflow.ingest(state, remainder)
    workflow.close_round(state)
    assert state["rounds"][0]["summaries"]["priority"]["n"] == 3
    assert len(workflow.coverage(state)["missing"]) == 2


def test_response_rate_separate_from_count(state):
    state["study"]["protocol"]["min_response_rate"] = 1
    workflow.ingest(state, bundle(state, experts={"e1", "e2", "e3"}))
    with pytest.raises(HelmerError, match="Quorum"):
        workflow.close_round(state)


def test_dropout_uses_matched_experts(state):
    finish_round(state, bundle(state, experts={"e1", "e2", "e3"}))
    workflow.open_round(state)
    finish_round(state, bundle(state, experts={"e2", "e3", "e4"}))
    stats = summarize(state, 2)["capacity"]["stability"]
    assert stats["paired_n"] == 2
    assert stats["lost_since_prior"] == 1
    assert stats["stable"] is None


def test_import_atomic_duplicates_and_conflicts(state):
    data = bundle(state)
    workflow.ingest(state, data)
    assert workflow.ingest(state, data)["duplicates"] == 8
    assert len(state["rounds"][0]["responses"]) == 8
    altered = copy.deepcopy(data)
    altered["responses"][-1]["value"] = 1
    before = copy.deepcopy(state)
    with pytest.raises(HelmerError, match="Conflicting"):
        workflow.ingest(state, altered)
    assert state == before


@pytest.mark.parametrize("field,value", [("source", "human"), ("round", 2), ("study_hash", "wrong")])
def test_wrong_provenance(state, field, value):
    data = bundle(state)
    data[field] = value
    with pytest.raises(HelmerError):
        workflow.ingest(state, data)
    assert not state["rounds"][0]["responses"]


@pytest.mark.parametrize("value", [True, "250", float("nan"), float("inf"), None, -1, 2001])
def test_invalid_numbers_rejected_atomically(state, value):
    data = bundle(state)
    data["responses"][-2]["value"] = value
    with pytest.raises((HelmerError, ValidationError)):
        workflow.ingest(state, data)
    assert not state["rounds"][0]["responses"]


def test_rating_requires_integer_and_rationale(state):
    data = bundle(state)
    data["responses"][1]["value"] = 7.5
    with pytest.raises(HelmerError, match="integers"):
        workflow.ingest(state, data)
    data["responses"][1]["value"] = 7
    data["responses"][1]["rationale"] = " "
    with pytest.raises(ValidationError):
        workflow.ingest(state, data)


def test_private_packets_and_public_feedback(state):
    finish_round(state)
    public = json.dumps(workflow.report(state))
    assert "Private rationale" not in public
    assert "Engineering pilot" not in public
    assert "expert_id" not in public
    workflow.open_round(state)
    own = workflow.packet(state, "e1")
    assert len(own["own_previous_responses"]) == 2
    assert {row["expert_id"] for row in own["own_previous_responses"]} == {"e1"}
    assert "Private rationale from e2" not in json.dumps(own)
    assert own["prior_feedback"] == state["rounds"][0]["feedback"]


def test_feedback_evidence_checked_and_references_not_published(state):
    workflow.ingest(state, bundle(state))
    workflow.close_round(state)
    notes = {"schema_version": "helmer.feedback-notes/1.0", "round": 1,
             "items": {"capacity": [{"text": "A concern persists.", "response_ids": ["r1/e1/priority"]}]}}
    with pytest.raises(HelmerError, match="does not match"):
        workflow.release_feedback(state, notes)
    notes["items"]["capacity"][0]["response_ids"] = ["r1/e1/capacity"]
    result = workflow.release_feedback(state, notes)
    assert result["feedback"]["items"]["capacity"]["notes"] == ["A concern persists."]
    assert "response_ids" not in json.dumps(result)
    assert "r1/e1/capacity" not in json.dumps(workflow.report(state))


def test_interim_reports_do_not_expose_unreleased_data(state):
    workflow.ingest(state, bundle(state))
    workflow.close_round(state)
    report = workflow.report(state)
    assert report["final"] is False
    assert report["rounds"] == []


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(unknown=True),
    lambda d: d.update(schema_version="helmer.study/99"),
    lambda d: d["experts"][0].update(id="../outside"),
    lambda d: d["experts"][1].update(id="e1"),
    lambda d: d["items"][0].update(lower=2000),
    lambda d: d["items"][1].update(lower=1.5),
    lambda d: d["protocol"].update(min_rounds=1),
    lambda d: d["protocol"].update(min_rounds=4),
    lambda d: d["protocol"].update(min_experts=5),
    lambda d: d["protocol"].update(agreement_fraction=0.5),
])
def test_invalid_studies(definition, mutate):
    mutate(definition)
    with pytest.raises(ValidationError):
        Study.model_validate(definition)


def test_quartiles_at_boundaries():
    assert quantile([1, 2, 3], 0.25) == 1.5
    assert quantile([1, 2, 3], 0.75) == 2.5
    assert quantile([4], 0.5) == 4
