"""Deterministic round summaries; consensus is distinct from stability or truth."""

from __future__ import annotations

import math
from statistics import median


def quantile(values, probability):
    """Linear interpolation at (n-1)*p (Hyndman-Fan type 7)."""
    ordered = sorted(values)
    index = (len(ordered) - 1) * probability
    low, high = math.floor(index), math.ceil(index)
    return ordered[low] * (1 - (index - low)) + ordered[high] * (index - low)


def summarize(state, round_number):
    study = state["study"]
    current = state["rounds"][round_number - 1]
    prior = state["rounds"][round_number - 2] if round_number > 1 else None
    protocol = study["protocol"]
    summaries = {}
    for item in study["items"]:
        rows = [r for r in current["responses"].values() if r["item_id"] == item["id"]]
        values = [r["value"] for r in rows]
        n = len(values)
        summary = {"n": n, "panel_size": len(study["experts"]), "response_rate": n / len(study["experts"])}
        summary["quorum_met"] = n >= protocol["min_experts"] and summary["response_rate"] >= protocol["min_response_rate"]
        if values:
            center = median(values)
            q1, q3 = quantile(values, 0.25), quantile(values, 0.75)
            agreement = sum(abs(v - center) <= item["agreement_tolerance"] for v in values) / n
            summary.update(
                median=center, q1=q1, q3=q3, iqr=q3 - q1, minimum=min(values), maximum=max(values),
                agreement_fraction=agreement,
                outside_agreement_count=sum(abs(v - center) > item["agreement_tolerance"] for v in values),
                consensus=study.get("mode", "panel") == "panel"
                and summary["quorum_met"] and q3 - q1 <= item["consensus_iqr"]
                and agreement >= protocol["agreement_fraction"],
            )
        else:
            summary.update(median=None, q1=None, q3=None, iqr=None, minimum=None, maximum=None,
                           agreement_fraction=None, outside_agreement_count=0, consensus=False)
        prior_rows = {r["expert_id"]: r for r in prior["responses"].values() if r["item_id"] == item["id"]} if prior else {}
        changes = [abs(r["value"] - prior_rows[r["expert_id"]]["value"]) for r in rows if r["expert_id"] in prior_rows]
        paired_quorum = len(changes) >= protocol["min_experts"] and len(changes) / len(study["experts"]) >= protocol["min_response_rate"]
        summary["stability"] = {
            "paired_n": len(changes),
            "median_absolute_change": median(changes) if changes else None,
            "maximum_absolute_change": max(changes) if changes else None,
            "stable": max(changes) <= item["stability_tolerance"] if paired_quorum else None,
            "lost_since_prior": len(set(prior_rows) - {r["expert_id"] for r in rows}),
        }
        summaries[item["id"]] = summary
    return summaries
