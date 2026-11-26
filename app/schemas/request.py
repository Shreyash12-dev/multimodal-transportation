"""Requests into the orchestrator and the Conversation agent; ParsedRequest.

Doc 2 §4-5, Backend Guide §6-7, open item O1 (form input).
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.common import (
    Contract,
    ISTDatetime,
    Language,
    LatLon,
    Mode,
    Place,
    Probability,
    RequestId,
    Weights,
)

InputType = Literal["text", "voice", "form"]
DEFAULT_MODES_ALLOWED: tuple[Mode, ...] = ("bus", "metro", "train", "auto", "cab")


class Constraints(Contract):
    """Hard limits. Never invented: only what the user stated or saved defaults (Backend Guide §9 Agent 2)."""

    max_cost_inr: float | None = Field(default=None, ge=0)
    arrive_by: ISTDatetime | None = None
    max_walk_m: float | None = Field(default=None, ge=0)
    min_p_on_time: Probability | None = None
    modes_allowed: list[Mode] = Field(default_factory=lambda: list(DEFAULT_MODES_ALLOWED), min_length=1)


class UiOverrides(Contract):
    weights: Weights | None = None
    night_mode: bool | None = None


class FormInput(Contract):
    """O1: form / slider path. The LLM parse is skipped and the ParsedRequest is built in code."""

    origin: Place
    destination: Place
    depart_after: ISTDatetime
    constraints: Constraints = Field(default_factory=Constraints)


class OrchestratorInput(Contract):
    """POST /v1/plan body. user_id is always taken from the token; a body value is ignored."""

    request_id: RequestId
    user_id: str | None = None
    input_type: InputType
    text: str | None = None
    audio_url: str | None = None
    language_hint: Language | None = None
    user_location: LatLon | None = None
    now: ISTDatetime
    ui_overrides: UiOverrides = Field(default_factory=UiOverrides)
    form: FormInput | None = None

    @model_validator(mode="after")
    def _input_matches_type(self) -> OrchestratorInput:
        if self.input_type == "text" and not (self.text and self.text.strip()):
            raise ValueError("input_type text needs non-empty text")
        if self.input_type == "voice" and not self.audio_url:
            raise ValueError("input_type voice needs audio_url")
        if self.input_type == "form" and self.form is None:
            raise ValueError("input_type form needs a form object")
        return self


class UserDefaults(Contract):
    """Saved defaults passed to the Conversation agent. An empty weights object means no saved weights."""

    weights: Weights | None = None
    max_walk_m: float | None = Field(default=None, ge=0)

    @field_validator("weights", mode="before")
    @classmethod
    def _empty_is_none(cls, v: object) -> object:
        return None if v == {} else v


class ConversationInput(Contract):
    """Agent 2 input (Doc 2 §5)."""

    request_id: RequestId
    input_type: Literal["text", "voice"]
    text: str | None = None
    audio_url: str | None = None
    language_hint: Language | None = None
    user_location: LatLon | None = None
    now: ISTDatetime
    user_defaults: UserDefaults = Field(default_factory=UserDefaults)


class ParsedRequest(Contract):
    """Agent 2 output (Doc 2 §4). Weights always sum to 1."""

    request_id: RequestId
    language: Language
    origin: Place | None = None
    destination: Place | None = None
    depart_after: ISTDatetime
    constraints: Constraints = Field(default_factory=Constraints)
    weights: Weights
    needs_clarification: bool = False
    clarification_question: str | None = None
    confidence: Probability

    @model_validator(mode="after")
    def _clarification_rules(self) -> ParsedRequest:
        if self.needs_clarification:
            if not self.clarification_question:
                raise ValueError("needs_clarification requires clarification_question")
        elif self.origin is None or self.destination is None:
            raise ValueError("origin and destination are required unless needs_clarification is true")
        return self
