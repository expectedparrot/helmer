# Running a Delphi study

Start with the decision the elicitation should inform. Establish the time
horizon, evidence supplied to everyone, and who qualifies for the expert panel.
Document why the panel covers relevant expertise. Ask for independent initial
judgments; do not invent human responses or use LLM personas as human evidence.
For a one- or two-person delivery test, set mode to `pilot` and explicitly set
min_experts to the actual number of people. Email aliases are not additional
experts. Pilot mode never declares consensus and stops at max_rounds with
pilot_complete. The default panel mode still requires at least three experts.

1. Run `helmer study example --output study.json`. Edit this specification with
   the organizer. It is synthetic by default. Choose source `human` for actual
   human collection, and define meaningful units, bounds, and thresholds.
2. Run `helmer study validate study.json`, then
   `helmer --project-dir study study import study.json`. The definition is frozen
   on import. Use a new project for a changed panel, question, or protocol.
3. Run `helmer --project-dir study round open`.
4. Use `round packet EXPERT_ID --output PACKET.json` for individual collection,
   or `field build OUTPUT_DIRECTORY` for native EDSL instruments. Roster and
   fielding artifacts are organizer-private; share each assignment only with
   its intended expert. The first round has no group feedback. Later packets
   contain the released prior feedback and only the recipient's own answers.
5. `responses template --output responses.json` prepares the missing cells.
   Fill values and rationales from actual collected responses. Remove cells
   still awaiting responses; do not impute them. Use `responses import PATH`.
   Partial imports can accumulate. Matching duplicates are counted and ignored;
   conflicting responses are rejected. Closed rounds cannot be edited.
6. Inspect `status` for coverage and missing cells. `round close` requires
   every item to meet both the minimum expert count and panel response rate.
   Closing freezes responses and computes deterministic statistics.
7. `round review` shows private responses with stable evidence IDs. To include
   qualitative feedback, prepare a helmer.feedback-notes/1.0 bundle with
   item-specific notes and response_ids. Review for identifying information,
   faithfully summarize differing reasons, and include material dissent.
   `round release --notes PATH` releases the statistics plus reviewed note text.
   `round release` releases only aggregate statistics. Raw rationales are never
   automatically exposed. Release is a local action; it does not send messages.
8. Run `next`, then open another round if indicated. Keep questions and scales
   unchanged. Experts may revise or retain their views with reasons.
9. After stopping, use `report --output report.json` and
   `report --format markdown --output report.md`. Interim reports are explicitly
   marked and include only released rounds. Use `validate` to check the audit trail.

Place global `--project-dir` before the subcommand. Help is text; ordinary
commands emit one JSON envelope and errors return exit code 2. Output paths
refuse overwrite. There are no hidden prompts or network calls in core commands.

## Consensus and stopping

For each item, consensus requires quorum, IQR <= consensus_iqr, and at least
protocol.agreement_fraction of respondents within median ± agreement_tolerance.
All comparisons are inclusive, in original units. Quartiles use linear
interpolation at (n-1)*p. Missing respondents do not count as agreement; they
reduce panel coverage. All respondents to an item have equal weight.

At least two rounds are required. Stop for consensus only after min_rounds
and when all items satisfy the rule. Otherwise stop at max_rounds. Stable
disagreement is reported, not relabeled consensus. Maximum-round stopping
does not imply success at reaching consensus.

Stability compares matched respondents for each item. It requires the same
minimum count and response-rate quorum for pairs, and every paired absolute
change must be <= stability_tolerance. Both median and maximum absolute change
are reported; stability is null when paired coverage is insufficient. This is
an explicit conservative diagnostic, not an inferential test.

Consensus on a low rating is still consensus; it is not endorsement. IQR is
panel dispersion, not a confidence or credible interval. Review response
coverage, range, minority count, and dissent alongside the median.

## External fielding

Install helmer[fielding]. `field build` saves and reloads one native .jobs.ep
per expert, with no model attached. Each instrument retains its study hash,
round, expert ID, and packet hash. These must survive collection and Results
export. Never create an expert-by-packet cross product.

EDSL owns execution, hosting, authentication, and delivery. Inspect its current
CLI help before fielding. Obtain authorization for paid inference or contacting
people; Helmer does neither. Choose a model and execution settings explicitly
for synthetic pilots. All generated Jobs are private organizer artifacts.

`field import RESULTS.ep --source human` or `--source synthetic` validates
the source declaration against the study, checks instrument identity, preserves
model metadata, and uses the same strict response validation as manual import.
Source is a provenance declaration, not authentication that a human responded.
Keep original Results packages alongside imported data.

## Privacy and provenance

Project snapshots contain the roster, response-to-expert mapping, raw rationale
text, and import provenance. Do not share the entire project or fielding bundle
with panelists. Participant packets contain their own pseudonym and own prior
responses; shared feedback and reports omit roster and response identifiers.
This is facilitator-managed anonymity, not encryption or a secure survey host.
Small panels, subject matter, or prose can still identify people. The organizer
must review note text; validation can check evidence references, not whether a
paraphrase is faithful or identifying.

Store operations use a POSIX writer lock and append-only atomic snapshots.
History hashes detect accidental modification, not tampering by someone able
to rewrite the entire history. Do not edit snapshots manually. There is no
automatic response repair, study amendment, or reopening a closed round in v1.
