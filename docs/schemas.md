# Input formats

All inputs reject unknown fields, invalid identifiers, nonfinite numbers,
booleans used as numbers, out-of-range values, and unsupported schema versions.
Identifiers match `[a-z][a-z0-9_]{0,47}`. Text fields described as required must
be nonempty. The packaged example is the complete study specification.

## Study: `helmer.study/1.0`

Required: `title`, `question`, `panel_rationale`, `experts`, and `items`.
Optional: `context` (empty text), `source` (`human` by default), `protocol`.
`mode` defaults to `panel`. Explicit `pilot` mode permits one or two experts
with a matching `min_experts`, but never declares consensus. Pilots stop at
`max_rounds` with the reason `pilot_complete`. Multiple delivery addresses for
one person must not be counted as multiple experts.
Use an explicit `schema_version` as shown in `helmer study example`.

Experts have `id`, `name`, and `expertise`. Panel mode requires at least three
unique experts. These fields remain private to the organizer.

Items have `id`, `text`, `unit`, `lower`, `upper`, `consensus_iqr`,
`agreement_tolerance`, and `stability_tolerance`. `kind` is `numeric` (default)
or `rating`. Both bounds must be finite and lower < upper. Rating bounds and
responses must be integers; a rating scale spans at most 100 points. All
tolerances are nonnegative and use the item's units. For probabilities, use a
numeric item with bounds 0 and 1 and an explicit probability interpretation.

| Protocol field | Default | Meaning |
| --- | ---: | --- |
| min_rounds | 2 | Minimum rounds before consensus can stop collection |
| max_rounds | 3 | Round limit, even without consensus |
| min_experts | 3 | Minimum valid respondents per item |
| min_response_rate | 0.75 | Minimum respondents / original panel size per item |
| agreement_fraction | 0.75 | Required fraction within the item's median-centered agreement band |

Panel membership, questions, and thresholds cannot change after import. The
normalized definition determines `study_hash`. Keeping source JSON with the
project makes its original provenance easier to review.

## Responses: `helmer.responses/1.0`

```json
{
  "schema_version": "helmer.responses/1.0",
  "study_hash": "COPY_FROM_STUDY_OR_PACKET",
  "round": 1,
  "source": "human",
  "responses": [
    {"expert_id": "e1", "item_id": "capacity", "value": 240,
     "rationale": "Manufacturing expansion could support this deployment rate."}
  ]
}
```

The source must match the study. Rationales are required. Responses may arrive
in multiple partial bundles. A cell is identified by `(round, expert_id,
item_id)`. Identical repeats are idempotent at the response level and recorded
as duplicate imports; changed values or rationales are rejected. A failure
rejects the entire import. Missing cells remain missing. Use a new study to
correct an invalid original collection; v1 has no response amendment workflow.

## Feedback notes: `helmer.feedback-notes/1.0`

```json
{
  "schema_version": "helmer.feedback-notes/1.0",
  "round": 1,
  "items": {
    "capacity": [
      {"text": "A lower estimate reflects concern about interconnection delays.",
       "response_ids": ["r1/e1/capacity"]}
    ]
  }
}
```

Use `round review` to find actual evidence IDs. Every reference must identify
a response to the same item in this round. Notes and references remain in the
private event history. Only note text appears in feedback and reports; the
facilitator must check it for identifying details and faithful representation.
Without notes, feedback is purely statistical.

## Outputs

CLI output has `status`, `command`, `data`, `warnings`, `errors`, and `next_steps`.
Failures exit 2. `next` includes argv arrays, input requirements, and mutation
metadata. Help uses ordinary terminal text.

Study state is `.helmer/events/00000001.json`, etc. Each event has a schema
version, sequence, timestamp, event kind, previous hash, full state snapshot,
and content hash. Public artifacts use `helmer.packet/1.0`,
`helmer.feedback/1.0`, `helmer.fielding/1.0`, and `helmer.report/1.0`.
