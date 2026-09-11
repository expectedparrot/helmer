"""Complete deterministic synthetic pilot. No model calls or participant contact."""

from __future__ import annotations

import argparse
import json
from importlib.resources import files
from pathlib import Path

from helmer import workflow
from helmer.cli import render_markdown
from helmer.store import Store, write_new


def run(output: Path):
    output = output.resolve()
    if output.exists():
        raise ValueError(f"Output already exists: {output}")
    definition = json.loads(files("helmer").joinpath("data/example.json").read_text())
    write_new(output / "study.json", definition)
    store = Store(output)
    store.update("study.imported", lambda state: workflow.initialize(state, definition), initialize=True)
    rounds = [([180, 240, 360, 500], [5, 7, 8, 9]), ([260, 280, 300, 340], [7, 8, 8, 9])]
    capacity_reasons = [
        ["Interconnection queues constrain deployment.", "Policy support allows gradual expansion.",
         "Falling costs could accelerate financing.", "Grid demand could support rapid deployment."],
        ["I revised upward after considering cost declines, while retaining concern about queues.",
         "I revised upward because deployment incentives could overcome some constraints.",
         "I revised downward after considering the interconnection constraints.",
         "I retain the high-end view because grid demand may accelerate projects."],
    ]
    for number, (capacities, priorities) in enumerate(rounds, 1):
        store.update("round.opened", workflow.open_round)
        state = store.load()
        rows = []
        for index, expert in enumerate(definition["experts"]):
            write_new(output / f"round-{number}" / f"{expert['id']}-packet.json", workflow.packet(state, expert["id"]))
            rows.extend([
                {"expert_id": expert["id"], "item_id": "capacity", "value": capacities[index],
                 "rationale": capacity_reasons[number - 1][index]},
                {"expert_id": expert["id"], "item_id": "priority", "value": priorities[index],
                 "rationale": "Synthetic pilot rationale: interconnection reform can reduce deployment delays."},
            ])
        bundle = {"schema_version": "helmer.responses/1.0", "study_hash": state["study_hash"],
                  "round": number, "source": "synthetic", "responses": rows}
        write_new(output / f"round-{number}" / "responses.json", bundle)
        store.update("responses.imported", lambda state: workflow.ingest(state, bundle, {"source": "fixed pilot fixture"}))
        store.update("round.closed", workflow.close_round)
        note_text = (
            "Estimates differ over interconnection constraints, financing, and demand-driven acceleration."
            if number == 1 else "The high-end view persists because grid demand could accelerate project completion."
        )
        notes = {"schema_version": "helmer.feedback-notes/1.0", "round": number,
                 "items": {"capacity": [{"text": note_text,
                                         "response_ids": [f"r{number}/e1/capacity", f"r{number}/e4/capacity"]}]}}
        write_new(output / f"round-{number}" / "feedback-notes.json", notes)
        store.update("feedback.released", lambda state: workflow.release_feedback(state, notes))
    result = workflow.report(store.load())
    write_new(output / "report.json", result)
    write_new(output / "report.md", render_markdown(result), raw=True)
    return {"project": str(output), "report": str(output / "report.md"), "stop_reason": result["stop_reason"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.output_dir), indent=2))
