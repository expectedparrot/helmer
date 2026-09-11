import pytest
from conftest import bundle
from pydantic import ValidationError

from helmer import workflow
from helmer.models import Study


def test_small_panel_requires_explicit_pilot(definition):
    definition["experts"] = definition["experts"][:1]
    definition["protocol"].update(min_experts=1, max_rounds=2)
    with pytest.raises(ValidationError, match="panel mode"):
        Study.model_validate(definition)
    definition["mode"] = "pilot"
    state = {}
    workflow.initialize(state, definition)
    for number in (1, 2):
        workflow.open_round(state)
        workflow.ingest(state, bundle(state, (300,), (8,)))
        workflow.close_round(state)
        released = workflow.release_feedback(state)
        assert not released["feedback"]["items"]["capacity"]["statistics"]["consensus"]
        assert state["stop_reason"] == (None if number == 1 else "pilot_complete")
    report = workflow.report(state)
    assert report["mode"] == "pilot"
    assert any("cannot establish panel consensus" in text for text in report["limitations"])


def test_panel_still_requires_minimum_three_even_with_large_roster(definition):
    definition["protocol"]["min_experts"] = 1
    with pytest.raises(ValidationError, match="panel mode"):
        Study.model_validate(definition)
