"""Non-interactive CLI with one JSON envelope for results and errors."""

from __future__ import annotations

import importlib.util
import json
from importlib.resources import files
from pathlib import Path

import click
from pydantic import ValidationError

from . import __version__, fielding, workflow
from .models import Study
from .store import HelmerError, Store, digest, read_json, write_new


def emit(data=None, *, errors=None, command=None, next_steps=None):
    context = click.get_current_context(silent=True)
    command = command or (context.command_path if context else "helmer")
    click.echo(json.dumps({"status": "error" if errors else "ok", "command": command,
                           "data": data or {}, "warnings": [], "errors": errors or [],
                           "next_steps": next_steps or []}, indent=2, allow_nan=False))


class JSONGroup(click.Group):
    def main(self, *args, **kwargs):
        standalone = kwargs.pop("standalone_mode", True)
        try:
            return super().main(*args, standalone_mode=False, **kwargs)
        except (HelmerError, ValidationError, click.ClickException, OSError, ValueError) as exc:
            code = exc.code if isinstance(exc, HelmerError) else "invalid_input"
            if isinstance(exc, OSError):
                code = "io_error"
            emit(errors=[{"code": code, "message": str(exc)}], command="helmer")
            if standalone:
                raise SystemExit(2) from exc
            raise click.exceptions.Exit(2) from exc


@click.group(cls=JSONGroup)
@click.option("--project-dir", type=click.Path(path_type=Path, file_okay=False), default=Path("."), show_default=True)
@click.pass_context
def main(ctx, project_dir):
    """Run a Delphi expert elicitation study. Outputs JSON by default."""
    ctx.info_name = "helmer"
    ctx.obj = Store(project_dir)


@main.command()
def version():
    """Show the installed package version."""
    emit({"version": __version__})


@main.command()
def capabilities():
    """Inspect local capabilities without contacting external services."""
    emit({"numeric_elicitation": True, "integer_ratings": True, "human_response_import": True,
          "synthetic_pilots": True, "edsl_installed": importlib.util.find_spec("edsl") is not None,
          "hosted_collection": "external via EDSL", "model_execution": "external via ep run"})


@main.command()
def guide():
    """Read the complete local workflow and external execution boundaries."""
    emit({"guide": files("helmer").joinpath("docs_content/workflow.md").read_text()})


@main.group()
def study():
    """Define a study, its expert panel, items, and stopping rules."""


@study.command("example")
@click.option("--output", type=click.Path(path_type=Path, dir_okay=False))
def study_example(output):
    """Return an editable, explicitly synthetic example specification."""
    specification = json.loads(files("helmer").joinpath("data/example.json").read_text())
    if output:
        write_new(output, specification)
    emit({"specification": specification, "path": str(output.resolve()) if output else None})


@study.command("validate")
@click.argument("path", type=click.Path(exists=True, path_type=Path, dir_okay=False))
def study_validate(path):
    """Validate a definition without creating a project."""
    definition = Study.model_validate(read_json(path)).model_dump()
    emit({"valid": True, "study_hash": digest(definition), "specification": definition})


@study.command("import")
@click.argument("path", type=click.Path(exists=True, path_type=Path, dir_okay=False))
@click.pass_obj
def study_import(store, path):
    """Initialize a new project from a complete JSON definition."""
    data = read_json(path)
    Study.model_validate(data)
    emit(store.update("study.imported", lambda state: workflow.initialize(state, data), initialize=True))


@study.command("show")
@click.pass_obj
def study_show(store):
    """Inspect the frozen definition (organizer-private)."""
    state = store.load()
    emit({"study": state["study"], "study_hash": state["study_hash"]})


@main.command()
@click.pass_obj
def status(store):
    """Show round position and missing response cells (organizer-private)."""
    state = store.load()
    emit({"study_hash": state["study_hash"], "source": state["study"]["source"],
          "rounds": [{"number": r["number"], "status": r["status"]} for r in state["rounds"]],
          "stop_reason": state["stop_reason"], "coverage": workflow.coverage(state) if state["rounds"] else None})


@main.command("next")
@click.pass_obj
def next_command(store):
    """Return the next action based on persisted state."""
    prefix = ["helmer", "--project-dir", str(store.root)]
    try:
        state = store.load()
    except HelmerError as exc:
        if exc.code != "not_initialized":
            raise
        emit({"stage": "define", "action": {"argv": prefix + ["study", "example"], "mutates": False},
              "input_requirements": "Edit the example with the user, then use study import PATH."})
        return
    requirements = None
    if state["stop_reason"]:
        stage, action, mutates = "complete", ["report"], False
    elif not state["rounds"] or workflow.get_round(state)["status"] == "released":
        stage, action, mutates = "ready_for_round", ["round", "open"], True
    elif workflow.get_round(state)["status"] == "closed":
        stage, action, mutates = "review_feedback", ["round", "release"], True
        requirements = "Review statistics and rationales, then use round release with optional evidence-backed notes."
    else:
        summaries = workflow.summarize(state, len(state["rounds"]))
        if all(s["quorum_met"] for s in summaries.values()):
            stage, action, mutates = "ready_to_close", ["round", "close"], True
        else:
            stage, action, mutates = "collect", ["status"], False
            requirements = "Use round packet EXPERT_ID or field build OUTPUT, collect responses, and use responses import PATH."
    emit({"stage": stage, "action": {"argv": prefix + action, "mutates": mutates, "may_spend_money": False},
          "input_requirements": requirements, "study_hash": state["study_hash"]}, next_steps=[prefix + action])


@main.group("round")
def rounds():
    """Open, collect, close, review, and release a Delphi round."""


@rounds.command("open")
@click.pass_obj
def round_open(store):
    """Open the next round with the previous round's released feedback."""
    emit(store.update("round.opened", workflow.open_round))


@rounds.command("packet")
@click.argument("expert_id")
@click.option("--output", type=click.Path(path_type=Path, dir_okay=False))
@click.pass_obj
def round_packet(store, expert_id, output):
    """Build one expert's questionnaire; share only with that expert."""
    data = workflow.packet(store.load(), expert_id)
    if output:
        write_new(output, data)
    emit(data)


@rounds.command("close")
@click.pass_obj
def round_close(store):
    """Freeze responses and compute statistics, requiring per-item quorum."""
    emit(store.update("round.closed", workflow.close_round))


@rounds.command("review")
@click.pass_obj
def round_review(store):
    """Inspect private evidence before preparing anonymous feedback notes."""
    state = store.load()
    current = workflow.get_round(state)
    emit({"round": current["number"], "status": current["status"], "private": True,
          "responses": current["responses"], "summaries": workflow.summarize(state, current["number"])})


@rounds.command("release")
@click.option("--notes", type=click.Path(exists=True, path_type=Path, dir_okay=False))
@click.pass_obj
def round_release(store, notes):
    """Release aggregate feedback, optionally including reviewed anonymous notes."""
    data = read_json(notes) if notes else None
    emit(store.update("feedback.released", lambda state: workflow.release_feedback(state, data)))


@main.group()
def responses():
    """Import validated responses or prepare an empty response template."""


@responses.command("template")
@click.option("--output", type=click.Path(path_type=Path, dir_okay=False))
@click.pass_obj
def response_template(store, output):
    """Return missing response cells; replace null values and empty rationales."""
    state = store.load()
    data = {"schema_version": "helmer.responses/1.0", "study_hash": state["study_hash"],
            "round": workflow.get_round(state)["number"], "source": state["study"]["source"],
            "responses": [{**key, "value": None, "rationale": ""} for key in workflow.coverage(state)["missing"]]}
    if output:
        write_new(output, data)
    emit(data)


@responses.command("import")
@click.argument("path", type=click.Path(exists=True, path_type=Path, dir_okay=False))
@click.pass_obj
def response_import(store, path):
    """Import a JSON bundle atomically, preserving original input and provenance."""
    data = read_json(path)
    emit(store.update("responses.imported", lambda state: workflow.ingest(state, data, {"path": str(path.resolve())})))


@main.group()
def field():
    """Exchange native EDSL instruments and Results; execution stays external."""


@field.command("build")
@click.argument("output", type=click.Path(path_type=Path, file_okay=False))
@click.pass_obj
def field_build(store, output):
    """Build a private, model-free Jobs package for each expert."""
    def operation(state):
        manifest = fielding.build(state, output)
        workflow.get_round(state).setdefault("fielding", []).append(manifest)
        return manifest
    emit(store.update("fielding.built", operation))


@field.command("import")
@click.argument("path", type=click.Path(exists=True, path_type=Path, dir_okay=False))
@click.option("--source", required=True, type=click.Choice(["human", "synthetic"]))
@click.pass_obj
def field_import(store, path, source):
    """Import native Results for a matching expert, instrument, and round."""
    def operation(state):
        bundle, provenance = fielding.normalize(state, path, source)
        return workflow.ingest(state, bundle, provenance)
    emit(store.update("fielding.results_imported", operation))


@main.command()
@click.option("--output", type=click.Path(path_type=Path, dir_okay=False))
@click.option("--format", "output_format", type=click.Choice(["json", "markdown"]), default="json")
@click.pass_obj
def report(store, output, output_format):
    """Return a shareable report of released rounds, excluding expert identities."""
    data = workflow.report(store.load())
    if output_format == "markdown":
        content = render_markdown(data)
    else:
        content = data
    if output:
        write_new(output, content, raw=output_format == "markdown")
    emit({"report": content, "output": str(output.resolve()) if output else None})


def render_markdown(data):
    lines = [f"# {data['title']}", "", data["question"], "",
             f"Source: **{data['source']}**. Status: {'final' if data['final'] else 'interim'}.", "",
             f"Stopping reason: {data['stop_reason'] or 'study in progress'}.", ""]
    if data.get("mode") == "pilot":
        lines.extend(["Workflow pilot only; these responses do not establish expert-panel consensus.", ""])
    if data["source"] == "synthetic":
        lines.extend(["This is a synthetic workflow pilot, not human expert evidence.", ""])
    definitions = {item["id"]: item for item in data["items"]}
    for current in data["rounds"]:
        lines.extend([f"## Round {current['round']}", "",
                      "| Item | n | Median | IQR | Agreement | Outside band | Consensus |",
                      "| --- | ---: | ---: | ---: | ---: | ---: | --- |"])
        for key, feedback in current["items"].items():
            stats = feedback["statistics"]
            lines.append(f"| {key} | {stats['n']} | {stats['median']:g} | {stats['iqr']:g} | "
                         f"{stats['agreement_fraction']:.0%} | {stats['outside_agreement_count']} | "
                         f"{'yes' if stats['consensus'] else 'no'} |")
        lines.append("")
        for key, feedback in current["items"].items():
            item = definitions[key]
            lines.extend([f"**{key}**: {item['text']} ({item['unit']}).", ""])
            stats = feedback["statistics"]
            lines.extend([f"Coverage: {stats['n']}/{stats['panel_size']}; range: "
                          f"{stats['minimum']:g}–{stats['maximum']:g}. Agreement band: median ± "
                          f"{item['agreement_tolerance']:g}; IQR threshold: {item['consensus_iqr']:g}.", ""])
            stability = stats["stability"]
            if stability["paired_n"]:
                lines.extend([f"Paired responses: {stability['paired_n']}; median absolute change: "
                              f"{stability['median_absolute_change']:g}; maximum absolute change: "
                              f"{stability['maximum_absolute_change']:g}; stable: {stability['stable']}; "
                              f"lost since prior round: {stability['lost_since_prior']}.", ""])
            for note in feedback["notes"]:
                lines.extend([note, ""])
    lines.extend(["## Limitations", "", *[f"- {line}" for line in data["limitations"]], ""])
    return "\n".join(lines)


@main.command()
@click.pass_obj
def validate(store):
    """Verify the event hash chain and recompute closed-round summaries."""
    history = store.history()
    state = store.load()
    Study.model_validate(state["study"])
    if digest(state["study"]) != state["study_hash"]:
        raise HelmerError("corrupt_study", "Definition does not match the frozen study hash")
    for current in state["rounds"]:
        if current["status"] != "open" and workflow.summarize(state, current["number"]) != current["summaries"]:
            raise HelmerError("invalid_summary", f"Round {current['number']} summaries do not match responses")
    emit({"valid": True, "events": len(history), "head_hash": history[-1]["hash"], "study_hash": state["study_hash"]})
