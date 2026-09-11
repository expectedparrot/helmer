# A battery deployment Delphi pilot

This worked example uses fixed synthetic responses to make every step
reproducible. It is not an energy forecast. Run it from the checkout:

```bash
python -m pip install -e .
python examples/battery_pilot.py --output-dir /tmp/helmer-battery-pilot
```

The script preserves the study definition, imported responses, per-expert
packets, feedback notes, complete event history, and final JSON/Markdown reports.
It refuses to reuse an existing output directory.

## Define the study

The research question asks about installed utility-scale battery capacity in
2030 and the priority of interconnection reform. The four synthetic panel
members represent engineering, policy, markets, and grid operations. The panel
rationale makes clear that this is a workflow pilot.

Capacity is measured in GW with an IQR threshold of 50 and agreement tolerance
of 50. Priority is an integer rating from 1 to 9 with IQR and agreement
tolerances of 1. Consensus requires 75% agreement within each item's band and
at least three respondents covering 75% of the original panel. These are example
design choices to edit for the actual study; they are not universal thresholds.

## First round: independent estimates

| Expert | Capacity (GW) | Priority (1–9) |
| --- | ---: | ---: |
| e1 | 180 | 5 |
| e2 | 240 | 7 |
| e3 | 360 | 8 |
| e4 | 500 | 9 |

All experts see the same starting question and context. Each supplies an
estimate and a rationale. Capacity has median 300, Q1 225, Q3 395, and IQR
170. No capacity estimates lie within 50 of the median. Priority has median
7.5 and IQR 1.75; two of four respondents lie within its agreement band.
Neither item meets the consensus rule.

Closing the round freezes its responses. The facilitator reviews the private
rationales and releases numerical feedback plus notes about the competing
constraints. Notes cite real response IDs internally; participants receive
only the anonymous text. Raw rationales are not automatically published.

## Second round: feedback and revision

Each expert receives the first round's aggregate feedback and only their own
prior responses. The packet explicitly permits retaining disagreement.

| Expert | Capacity (GW) | Priority (1–9) |
| --- | ---: | ---: |
| e1 | 260 | 7 |
| e2 | 280 | 8 |
| e3 | 300 | 8 |
| e4 | 340 | 9 |

Capacity now has median 290, Q1 275, Q3 310, and IQR 35. All four estimates
are within 50 of the median (including 340, exactly on the boundary).
Priority has median 8, IQR 0.5, and all ratings within one point of the median.
Both meet the prespecified consensus criteria after the required two rounds.

The capacity range remains 260–340. Some experts revised substantially, so
consensus does not imply stability. Capacity's maximum individual change is
160 GW, above the stability tolerance of 20. Priority's maximum change is 2,
above its tolerance of 1. The report retains these diagnostics and an anonymous
note about the high-end capacity view.

## The equivalent CLI sequence

```bash
helmer study example --output study.json
helmer --project-dir battery study import study.json
helmer --project-dir battery round open
helmer --project-dir battery round packet e1 --output e1-round1.json
helmer --project-dir battery responses template --output round1-responses.json
```

Fill the response template with collected values and rationales. Its generated
study hash and round must be preserved. Then:

```bash
helmer --project-dir battery responses import round1-responses.json
helmer --project-dir battery round close
helmer --project-dir battery round review
helmer --project-dir battery round release
helmer --project-dir battery round open
```

Repeat packet collection and import for round two, then close and release it.
Use `round release --notes feedback-notes.json` to include reviewed qualitative
feedback in either round. Finally:

```bash
helmer --project-dir battery next
helmer --project-dir battery validate
helmer --project-dir battery report --output report.json
helmer --project-dir battery report --format markdown --output report.md
```

If the panel remains divided, collect another round up to the maximum. A
maximum-round stopping reason preserves the unresolved items. Low response
coverage blocks closing even in the final round; the round limit does not
waive data requirements.
