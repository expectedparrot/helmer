# helmer

Helmer is a CLI for Delphi expert elicitation. It reads a study definition,
panel roster, and repeated expert responses; preserves the history of each
round; and produces anonymous feedback and reports of agreement, stability,
and remaining disagreement. It supports numerical estimates and integer rating
scales through a Python API and a JSON-first command line.

<p align="center">
  <img src="docs/assets/helmer-artwork.png" width="800" alt="Helmer artwork: an Expected Parrot wearing a laurel wreath above the oracle's tripod at Delphi, inside expectation brackets">
</p>

Named for Olaf Helmer, one of the developers of the Delphi method.

Run `helmer guide` for the workflow and `helmer next` in the project directory for the next step. The [workflow guide](helmer/docs_content/workflow.md) is also available before installation.

## Start here

Install the command-line tool from GitHub:

```bash
uv tool install 'git+https://github.com/expectedparrot/helmer.git'
helmer guide
```

Or install from a local checkout:

```bash
python -m pip install -e '.[dev]'
helmer version
helmer guide
helmer next
```

Python 3.11+ on macOS or Linux is required. Install `.[fielding]` to build and
import native EDSL packages. The core workflow requires no account or model.

Copy into a coding agent:

```text
Help me run a Delphi study using Helmer in this checkout.
Install the local package with python -m pip install -e . and run helmer guide.
Help define the research question, eligible expert panel, questions, units,
response bounds, consensus thresholds, and stopping rules. Use helmer study
example as a starting point; its responses and panel are explicitly synthetic.
Set source to human only for a study collecting actual human responses.
Use helmer --project-dir STUDY_DIRECTORY next after each stage.
Keep project state, expert assignments, and raw rationales private. Share each
packet only with its intended expert. Review feedback notes for identifying
details and retain dissent. Preserve all source and generated artifacts.
Helmer prepares EDSL jobs; execution and human hosting happen externally.
Do not contact panelists or run paid inference without my authorization.
Continue through repeated rounds and save the final report.
```

## A complete local example

```bash
python examples/battery_pilot.py --output-dir /tmp/helmer-battery-pilot
helmer --project-dir /tmp/helmer-battery-pilot validate
helmer --project-dir /tmp/helmer-battery-pilot report --format markdown
```

The example uses fixed, labeled synthetic responses, completes two rounds, and
saves `report.json` and `report.md`. It does not call a model or recruit anyone.
See the [worked tutorial](docs/tutorial.md) for the inputs, calculations, and
command-by-command workflow, and the [input reference](docs/schemas.md) for JSON
formats.

## Workflow and outputs

```text
study import → round open → responses import → round close → round release
                    ↑                                            |
                    └──────── repeat with prior feedback ─────────┘
                                             → report
```

- Define and freeze the panel, items, and protocol before collecting responses.
- Collect independent estimates and rationales, manually or through EDSL.
- Close a round only when every item reaches its declared response quorum.
- Review evidence and release aggregate feedback, optionally adding anonymous
  notes supported by response references.
- Give each expert the same group feedback and their own previous responses.
- Stop after the minimum number of rounds if all items meet the consensus
  criteria, or at the maximum number of rounds with disagreement recorded.

State lives in `.helmer/events/` as atomic snapshots linked by content hashes.
Imports retain the original bundles, duplicates, and source metadata. Reports
exclude expert identifiers and unreleased raw rationales. `helmer validate`
checks history integrity and recomputes closed-round statistics.

## Method and current scope

This first version implements a **modified, quantitative Delphi** with items
defined before round one. Open-ended item discovery, rankings, real-time
Delphi, automated recruitment, and hosted collection are outside this version.
The package generates model-free EDSL Jobs per expert and imports native Results;
EDSL handles external execution and hosting. See [fielding](docs/fielding.md).

Consensus means the panel meets the prespecified dispersion and agreement
thresholds. It is not evidence of accuracy. Stability is computed from matched
experts across rounds and does not trigger stopping by itself. Synthetic
personas are useful for piloting the workflow; their agreement is not human
expert consensus. Roster quality and selection remain the organizer's judgment.

Explicit `pilot` mode supports one or two test participants without declaring
panel consensus. For a person playing multiple roles, assign a distinct expert
ID to each role so that each keeps its own response history.

The method follows the anonymity, iteration, controlled feedback, and statistical
summary principles described in [RAND's Delphi methodological guidance](https://www.rand.org/content/dam/rand/pubs/tools/TLA3000/TLA3082-1/RAND_TLA3082-1.pdf).
The package's specific consensus rules are explicit design choices, not a
universal Delphi standard.

## Development

```bash
pytest -q
ruff check .
python -m build
```

EDSL integration tests run when EDSL is installed and require no inference or
credentials. Public Python inputs are exported from `helmer`; transitions are
in `helmer.workflow` and durable project operations in `helmer.store.Store`.
