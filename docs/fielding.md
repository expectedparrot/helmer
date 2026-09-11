# EDSL exchange

Install `python -m pip install -e '.[fielding]'`. Helmer core runs without EDSL.

After opening a round:

```bash
helmer --project-dir study field build fielding/round-1
ep inspect fielding/round-1/e1.jobs.ep
```

The private fielding directory contains one model-free native `Jobs` package
per expert and a `manifest.json`. Every Jobs object contains a survey, exactly
one agent, and exactly one scenario. The scenario includes the current
questionnaire, common anonymous feedback, and that expert's own prior answers.
It contains neither other experts' raw responses nor their roster entries.
The manifest reports question and answer counts and records native object
commits. Helmer saves and reloads each package before reporting success.

For synthetic pilots, select model and execution settings explicitly through
EDSL. `ep run --help` documents available controls. Execution is a separate
action and can cost money. Helmer never calls a model. For human studies,
EDSL handles hosting and delivery; this version does not automate those steps.
Keep instrument scenario and agent metadata intact in returned Results. A
collector that drops those fields needs an explicit mapping back to a manual
response bundle before Helmer can accept its responses.

Import returned native Results with the appropriate declared source:

```bash
helmer --project-dir study field import fielding/round-1/e1.results.ep --source synthetic
helmer --project-dir study status
```

Import validates the study hash, round, expert ID, packet hash, response bounds,
rating integrality, and rationales. The source must match the study. Repeated
model iterations are rejected; models and iterations are not extra experts.
Model metadata, package SHA-256, source path, and normalized response bundles
are retained in project history. Preserve the original `.ep` files as well.
The source declaration does not itself prove that responses came from people.

The question names are `value_ITEM_ID` and `rationale_ITEM_ID`. Native Results
must preserve numeric answers as numbers. Missing or malformed answers cause
the import to fail; they are not silently repaired.

Generate another fielding directory after opening the next round. Old Results
cannot be ingested into a later round. Different experts' packets must never
be combined into an agent-by-scenario cross product, which would expose private
prior responses and collect the wrong assignments.
