"""Versioned, strict public inputs. All thresholds use the item's original units."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StringConstraints, model_validator

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,47}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Number = Annotated[StrictFloat, Field(allow_inf_nan=False)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Expert(InputModel):
    id: Identifier
    name: Text
    expertise: Text


class Item(InputModel):
    id: Identifier
    text: Text
    kind: Literal["numeric", "rating"] = "numeric"
    unit: Text
    lower: Number
    upper: Number
    consensus_iqr: Annotated[Number, Field(ge=0)]
    agreement_tolerance: Annotated[Number, Field(ge=0)]
    stability_tolerance: Annotated[Number, Field(ge=0)]

    @model_validator(mode="after")
    def check_bounds(self):
        if self.lower >= self.upper:
            raise ValueError("lower must be less than upper")
        if self.kind == "rating" and (
            not self.lower.is_integer() or not self.upper.is_integer() or self.upper - self.lower > 100
        ):
            raise ValueError("rating bounds must be integers spanning at most 100 points")
        return self


class Protocol(InputModel):
    min_rounds: Annotated[StrictInt, Field(ge=2)] = 2
    max_rounds: Annotated[StrictInt, Field(ge=2)] = 3
    min_experts: Annotated[StrictInt, Field(ge=1)] = 3
    min_response_rate: Annotated[Number, Field(gt=0, le=1)] = 0.75
    agreement_fraction: Annotated[Number, Field(gt=0.5, le=1)] = 0.75

    @model_validator(mode="after")
    def check_rounds(self):
        if self.min_rounds > self.max_rounds:
            raise ValueError("min_rounds cannot exceed max_rounds")
        return self


class Study(InputModel):
    schema_version: Literal["helmer.study/1.0"] = "helmer.study/1.0"
    title: Text
    question: Text
    context: str = ""
    panel_rationale: Text
    source: Literal["human", "synthetic"] = "human"
    mode: Literal["panel", "pilot"] = "panel"
    protocol: Protocol = Field(default_factory=Protocol)
    experts: list[Expert] = Field(min_length=1)
    items: list[Item] = Field(min_length=1)

    @model_validator(mode="after")
    def check_ids(self):
        if self.mode == "panel" and (len(self.experts) < 3 or self.protocol.min_experts < 3):
            raise ValueError("panel mode requires at least three experts and min_experts >= 3; use pilot for a workflow test")
        for label, values in (("expert", self.experts), ("item", self.items)):
            if len({value.id for value in values}) != len(values):
                raise ValueError(f"duplicate {label} id")
        if len(self.experts) < self.protocol.min_experts:
            raise ValueError("panel is smaller than min_experts")
        return self


class Response(InputModel):
    expert_id: Identifier
    item_id: Identifier
    value: Number
    rationale: Text


class ResponseBundle(InputModel):
    schema_version: Literal["helmer.responses/1.0"]
    study_hash: Text
    round: Annotated[StrictInt, Field(ge=1)]
    source: Literal["human", "synthetic"]
    responses: list[Response] = Field(min_length=1)


class FeedbackNote(InputModel):
    text: Text
    response_ids: list[Text] = Field(min_length=1)


class FeedbackNotes(InputModel):
    schema_version: Literal["helmer.feedback-notes/1.0"]
    round: Annotated[StrictInt, Field(ge=1)]
    items: dict[Identifier, list[FeedbackNote]]
