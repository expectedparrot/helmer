# Working on Helmer

Helmer is a Python 3.11+ package for a modified quantitative Delphi workflow.
Read README.md for scope, `helmer guide` for workflow behavior, and
docs/schemas.md for public input contracts.

## Development

Install with `python -m pip install -e '.[dev,fielding]'`. Run `pytest -q`,
`ruff check .`, and `python -m build` for changes affecting the package.
EDSL tests exercise native save/load with no inference. The deterministic
example is `python examples/battery_pilot.py --output-dir NEW_DIRECTORY`.

The command line is Click-based and emits a single JSON envelope per ordinary
command. Help may be text. Keep library logic outside command handlers.

## Invariants

- Freeze the study, panel, source, and thresholds on import.
- Do not treat synthetic responses as human expert evidence.
- Every response belongs to one study, round, expert, and item.
- Do not silently coerce strings, repair answers, impute missing cells,
  overwrite conflicts, or reopen closed rounds.
- Enforce count and response-rate quorum independently for every item.
- Release feedback before opening the next round.
- Each expert's packet may contain only their own prior responses and the
  common released feedback. Never form a cross product of expert packets.
- Compute statistics deterministically. Preserve disagreement and attrition;
  consensus, stability, and accuracy are different concepts.
- Shared reports omit roster entries, raw rationales, and evidence IDs.
  Facilitators must review optional feedback prose for identifying details.
- Keep state mutations under Store.update so exceptions cannot commit a
  partial transition. Do not hand-edit study snapshots.
- EDSL objects use native git-backed `.ep` save/load. Generated Jobs remain
  model-free. Helmer does not execute inference, send messages, or host surveys.

Preserve source bundles, generated artifacts, source declarations, hashes,
model metadata, and original Results packages. Treat `.helmer/`, fielding
manifests, and private response reviews as organizer-private data.
