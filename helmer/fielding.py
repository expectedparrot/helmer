"""Native EDSL exchange. This module never executes a model or contacts panelists."""

from __future__ import annotations

import contextlib
import hashlib
import json
import sys
from pathlib import Path

from . import __version__
from .store import HelmerError, digest, write_new
from .workflow import get_round, packet


def imports():
    try:
        from edsl import Agent, AgentList, Jobs, QuestionFreeText, QuestionNumerical, Results, Scenario, Survey
    except ImportError as exc:
        raise HelmerError("missing_dependency", "Install helmer[fielding] to use native EDSL artifacts") from exc
    return Agent, AgentList, Jobs, QuestionFreeText, QuestionNumerical, Results, Scenario, Survey


def build_jobs(state, expert_id):
    Agent, AgentList, Jobs, QuestionFreeText, QuestionNumerical, _, Scenario, Survey = imports()
    participant_packet = packet(state, expert_id)
    expert = next(e for e in state["study"]["experts"] if e["id"] == expert_id)
    scenario = Scenario({
        "study_hash": state["study_hash"], "round": participant_packet["round"], "expert_id": expert_id,
        "packet_hash": digest(participant_packet), "packet_json": json.dumps(participant_packet, sort_keys=True),
    })
    questions = []
    for item in state["study"]["items"]:
        prompt = [f"Round {participant_packet['round']}: {state['study']['question']}", state["study"]["context"]]
        if state["study"].get("mode") == "pilot":
            prompt.append("This is a workflow pilot, not a full expert-panel study.")
        prompt.extend([participant_packet["instructions"], item["text"],
                       f"Answer in {item['unit']}, from {item['lower']:g} to {item['upper']:g}."])
        feedback = participant_packet["prior_feedback"]
        if feedback:
            previous = feedback["items"][item["id"]]
            stats = previous["statistics"]
            label = "Prior pilot responses" if state["study"].get("mode") == "pilot" else "Prior panel responses"
            prompt.append(f"{label}: {stats['n']} response(s); median {stats['median']:g}; "
                          f"middle half {stats['q1']:g} to {stats['q3']:g}; "
                          f"range {stats['minimum']:g} to {stats['maximum']:g}.")
            prompt.extend(previous["notes"])
        for prior in participant_packet["own_previous_responses"]:
            if prior["item_id"] == item["id"]:
                prompt.append(f"Your previous answer: {prior['value']:g}. Your explanation: {prior['rationale']}")
        scenario[f"prompt_{item['id']}"] = "\n\n".join(part for part in prompt if part)
        questions.extend([
            QuestionNumerical(
                question_name=f"value_{item['id']}",
                question_text="{{ prompt_" + item["id"] + " }}"
                + (" Use an integer rating." if item["kind"] == "rating" else ""),
                min_value=item["lower"], max_value=item["upper"],
            ),
            QuestionFreeText(
                question_name=f"rationale_{item['id']}",
                question_text="Briefly explain your estimate. Which mechanisms, evidence, and assumptions matter most? "
                              "What would change your view? If this is a later round, explain why you revised or "
                              "retained your answer. Do not include identifying details.",
            ),
        ])
    survey = Survey(questions)
    survey.set_full_memory_mode()
    traits = {"expert_id": expert_id}
    if state["study"]["source"] == "synthetic":
        traits.update(expertise=expert["expertise"], source="synthetic")
    # One expert per Jobs object: a cross product must never expose another person's prior responses.
    return Jobs(survey=survey).by(AgentList([Agent(name=expert_id, traits=traits)])).by(scenario)


def build(state, output: Path):
    if get_round(state)["status"] != "open":
        raise HelmerError("round_closed", "Build instruments for the open round")
    imports()
    output = output.resolve()
    if output.exists():
        raise HelmerError("already_exists", f"Refusing to overwrite {output}")
    output.mkdir(parents=True)
    assignments = []
    _, _, Jobs, _, _, _, _, _ = imports()
    with contextlib.redirect_stdout(sys.stderr):
        for expert in state["study"]["experts"]:
            expert_id = expert["id"]
            jobs = build_jobs(state, expert_id)
            path = output / f"{expert_id}.jobs.ep"
            saved = jobs.git.save(path, message="Build Helmer Delphi round instrument")
            loaded = Jobs.git.load(path)
            if loaded.survey.question_names != jobs.survey.question_names or len(loaded.models) != 0:
                raise HelmerError("artifact_verification_failed", f"EDSL round-trip failed: {path}")
            assignments.append({"expert_id": expert_id, "jobs": str(path), "commit": saved.get("commit"),
                                "packet_hash": digest(packet(state, expert_id)),
                                "results": str(output / f"{expert_id}.results.ep")})
    manifest = {"schema_version": "helmer.fielding/1.0", "package_version": __version__,
                "study_hash": state["study_hash"], "round": get_round(state)["number"],
                "source": state["study"]["source"], "assignments": assignments,
                "question_count_per_expert": 2 * len(state["study"]["items"]),
                "expected_answer_count": 2 * len(state["study"]["items"]) * len(assignments),
                "models": [], "execution": "external", "contains_private_assignments": True}
    write_new(output / "manifest.json", manifest)
    return {"manifest": str(output / "manifest.json"), **manifest}


def normalize(state, path: Path, source: str):
    _, _, _, _, _, Results, _, _ = imports()
    if path.suffix != ".ep":
        raise HelmerError("invalid_artifact", "Results must be a native .ep package")
    try:
        with contextlib.redirect_stdout(sys.stderr):
            results = Results.git.load(path)
    except Exception as exc:
        raise HelmerError("invalid_artifact", f"Cannot load EDSL Results: {path}") from exc
    current = get_round(state)
    rows = []
    provenance_rows = []
    for index, result in enumerate(results):
        data = result.to_dict(add_edsl_version=False)
        scenario = data.get("scenario", {})
        expert_id = scenario.get("expert_id")
        if (
            scenario.get("study_hash") != state["study_hash"]
            or scenario.get("round") != current["number"]
            or scenario.get("packet_hash") != digest(packet(state, expert_id))
            or data.get("agent", {}).get("traits", {}).get("expert_id") != expert_id
        ):
            raise HelmerError("response_mismatch", f"Results row {index} does not match the current expert packet")
        if data.get("iteration", 0) != 0:
            raise HelmerError("invalid_iteration", "Each expert supplies one response; repeated model iterations are not experts")
        answer = data.get("answer", {})
        for item in state["study"]["items"]:
            rows.append({"expert_id": expert_id, "item_id": item["id"],
                         "value": answer.get(f"value_{item['id']}"),
                         "rationale": answer.get(f"rationale_{item['id']}")})
        provenance_rows.append({"row": index, "model": data.get("model"), "iteration": data.get("iteration", 0)})
    bundle = {"schema_version": "helmer.responses/1.0", "study_hash": state["study_hash"],
              "round": current["number"], "source": source, "responses": rows}
    provenance = {"format": "edsl.Results", "path": str(path.resolve()),
                  "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "rows": provenance_rows}
    return bundle, provenance
