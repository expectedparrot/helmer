"""Delphi state transitions and participant-specific feedback packets."""

from __future__ import annotations

from .analysis import summarize
from .models import FeedbackNotes, ResponseBundle, Study
from .store import HelmerError, digest


def initialize(state, data):
    study = Study.model_validate(data).model_dump()
    state.update(study=study, study_hash=digest(study), rounds=[], stop_reason=None)
    return {"study_hash": state["study_hash"], "study": study}


def get_round(state, number=None):
    if not state["rounds"]:
        raise HelmerError("no_round", "Open the first round")
    number = len(state["rounds"]) if number is None else number
    if number < 1 or number > len(state["rounds"]):
        raise HelmerError("unknown_round", f"Round {number} does not exist")
    return state["rounds"][number - 1]


def open_round(state):
    if state["stop_reason"]:
        raise HelmerError("study_complete", f"Study has stopped: {state['stop_reason']}")
    if state["rounds"] and get_round(state)["status"] != "released":
        raise HelmerError("feedback_required", "Close the current round and release feedback before opening another")
    number = len(state["rounds"]) + 1
    prior_hash = digest(get_round(state)["feedback"]) if state["rounds"] else None
    current = {"number": number, "status": "open", "prior_feedback_hash": prior_hash,
               "responses": {}, "imports": [], "feedback": None}
    state["rounds"].append(current)
    return {"round": number, "status": "open", "prior_feedback_hash": prior_hash}


def response_id(round_number, expert_id, item_id):
    return f"r{round_number}/{expert_id}/{item_id}"


def ingest(state, data, provenance=None):
    bundle = ResponseBundle.model_validate(data)
    current = get_round(state)
    if current["status"] != "open":
        raise HelmerError("round_closed", "Responses can only be added to the open round")
    if bundle.round != current["number"] or bundle.study_hash != state["study_hash"]:
        raise HelmerError("response_mismatch", "Response study_hash and round must match the current instrument")
    if bundle.source != state["study"]["source"]:
        raise HelmerError("source_mismatch", "Human and synthetic responses cannot be mixed within a study")
    experts = {e["id"] for e in state["study"]["experts"]}
    items = {i["id"]: i for i in state["study"]["items"]}
    pending = {}
    duplicates = 0
    for response in bundle.responses:
        if response.expert_id not in experts or response.item_id not in items:
            raise HelmerError("unknown_response_key", "Response identifies an unknown expert or item")
        item = items[response.item_id]
        if not item["lower"] <= response.value <= item["upper"]:
            raise HelmerError("out_of_bounds", f"{response.item_id}: value outside declared bounds")
        if item["kind"] == "rating" and not response.value.is_integer():
            raise HelmerError("invalid_rating", "Rating responses must be integers")
        key = response_id(bundle.round, response.expert_id, response.item_id)
        value = response.model_dump()
        existing = pending.get(key, current["responses"].get(key))
        if existing is not None:
            if existing != value:
                raise HelmerError("conflicting_response", f"Conflicting response for {key}; existing evidence is immutable")
            duplicates += 1
        else:
            pending[key] = value
    current["responses"].update(pending)
    record = {"bundle_hash": digest(data), "bundle": data, "added": len(pending), "duplicates": duplicates,
              "provenance": provenance}
    current["imports"].append(record)
    return {"added": len(pending), "duplicates": duplicates, "coverage": coverage(state)}


def coverage(state):
    current = get_round(state)
    missing = [
        {"expert_id": expert["id"], "item_id": item["id"]}
        for expert in state["study"]["experts"] for item in state["study"]["items"]
        if response_id(current["number"], expert["id"], item["id"]) not in current["responses"]
    ]
    return {"received": len(current["responses"]), "missing": missing,
            "expected": len(state["study"]["experts"]) * len(state["study"]["items"])}


def close_round(state):
    current = get_round(state)
    if current["status"] != "open":
        raise HelmerError("round_closed", "The current round is already closed")
    summaries = summarize(state, current["number"])
    missing_quorum = [key for key, value in summaries.items() if not value["quorum_met"]]
    if missing_quorum:
        raise HelmerError("insufficient_coverage", f"Quorum not met for: {', '.join(missing_quorum)}")
    current.update(status="closed", summaries=summaries)
    return {"round": current["number"], "summaries": summaries, "coverage": coverage(state)}


def release_feedback(state, data=None):
    current = get_round(state)
    if current["status"] != "closed":
        raise HelmerError("round_not_closed", "Feedback can only be released once, after closing the round")
    notes = FeedbackNotes.model_validate(data) if data is not None else None
    public_notes = {}
    if notes:
        if notes.round != current["number"]:
            raise HelmerError("feedback_mismatch", "Feedback notes belong to a different round")
        for item_id, entries in notes.items.items():
            if item_id not in current["summaries"]:
                raise HelmerError("unknown_item", f"Unknown feedback item: {item_id}")
            for entry in entries:
                for key in entry.response_ids:
                    row = current["responses"].get(key)
                    if row is None or row["item_id"] != item_id:
                        raise HelmerError("invalid_evidence", f"Feedback evidence does not match {item_id}: {key}")
            public_notes[item_id] = [entry.text for entry in entries]
    feedback = {"schema_version": "helmer.feedback/1.0", "study_hash": state["study_hash"],
                "round": current["number"], "source": state["study"]["source"],
                "mode": state["study"].get("mode", "panel"),
                "items": {key: {"statistics": value, "notes": public_notes.get(key, [])}
                          for key, value in current["summaries"].items()}}
    current.update(status="released", feedback=feedback, feedback_notes=data)
    protocol = state["study"]["protocol"]
    if current["number"] >= protocol["min_rounds"] and all(s["consensus"] for s in current["summaries"].values()):
        state["stop_reason"] = "consensus"
    elif current["number"] >= protocol["max_rounds"]:
        state["stop_reason"] = "pilot_complete" if state["study"].get("mode") == "pilot" else "max_rounds"
    return {"feedback": feedback, "stop_reason": state["stop_reason"]}


def packet(state, expert_id):
    current = get_round(state)
    if expert_id not in {e["id"] for e in state["study"]["experts"]}:
        raise HelmerError("unknown_expert", f"Unknown expert: {expert_id}")
    previous = get_round(state, current["number"] - 1) if current["number"] > 1 else None
    return {
        "schema_version": "helmer.packet/1.0", "study_hash": state["study_hash"],
        "round": current["number"], "source": state["study"]["source"], "expert_id": expert_id,
        "question": state["study"]["question"], "context": state["study"]["context"],
        "instructions": "Respond independently. Consider prior feedback, but retain disagreement when justified. "
                        "Give a rationale explaining your estimate and any revision. Do not identify yourself in free text.",
        "items": state["study"]["items"],
        "prior_feedback": previous["feedback"] if previous else None,
        "own_previous_responses": [r for r in previous["responses"].values() if r["expert_id"] == expert_id] if previous else [],
    }


def report(state):
    rounds = []
    for current in state["rounds"]:
        if current["status"] == "released":
            rounds.append(current["feedback"])
    final = bool(state["stop_reason"])
    return {"schema_version": "helmer.report/1.0", "title": state["study"]["title"],
            "question": state["study"]["question"], "source": state["study"]["source"],
            "mode": state["study"].get("mode", "panel"),
            "study_hash": state["study_hash"], "protocol": state["study"]["protocol"],
            "items": state["study"]["items"], "final": final, "stop_reason": state["stop_reason"],
            "rounds": rounds,
            "limitations": (["Pilot mode tests the workflow; it cannot establish panel consensus."]
                            if state["study"].get("mode") == "pilot" else [])
                            + ["Consensus measures agreement, not accuracy or external validity.",
                            "Quartiles describe panel dispersion, not a confidence interval.",
                            "Small panels and free text may permit inference of identity.",
                            "Synthetic responses are a workflow pilot, not evidence from human experts."]}
