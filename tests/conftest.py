import json
from importlib.resources import files

import pytest

from helmer import workflow


@pytest.fixture
def definition():
    return json.loads(files("helmer").joinpath("data/example.json").read_text())


@pytest.fixture
def state(definition):
    state = {}
    workflow.initialize(state, definition)
    workflow.open_round(state)
    return state


def bundle(state, capacities=(180, 240, 360, 500), priorities=(5, 7, 8, 9), experts=None):
    rows = []
    for index, expert in enumerate(state["study"]["experts"]):
        if experts is not None and expert["id"] not in experts:
            continue
        for item, values in (("capacity", capacities), ("priority", priorities)):
            rows.append({"expert_id": expert["id"], "item_id": item, "value": values[index],
                         "rationale": f"Private rationale from {expert['id']} for {item}."})
    return {"schema_version": "helmer.responses/1.0", "study_hash": state["study_hash"],
            "round": len(state["rounds"]), "source": state["study"]["source"], "responses": rows}
