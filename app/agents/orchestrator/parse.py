"""(+) Building the ParsedRequest in code (Backend Guide §6 "Input types", O1) and merging clarification
answers (Backend Guide §8 step 2).

Form path (input_type form): origin, destination, depart_after and constraints come ready from the form; the
LLM parse is skipped.
  weights      ui_overrides.weights (the sliders) win; else the night profile when night mode is active (after
               sunset in the origin's city, or the ui / saved night_mode switch); else the user's saved
               weights; else the app defaults.
  max_walk_m   the form's value only (the app pre-fills the form's walk chip from the saved preferences, so a
               limit reaches the filter only when it is on the form). Never invented.
  min_p_on_time  only when arrive_by exists: the form's value, else MIN_P_ON_TIME from app config.
  language     language_hint, else the user's language, else en.
Clarification answers reuse the request_id. The partial parse saved in partial:{request_id} (10 min) fills
what the new input leaves open: origin, destination and each constraint the new input does not set. Weights
are never taken from the partial (the new input always carries its own).
"""

from __future__ import annotations

from typing import Any

from app.agents.orchestrator.state import UserContext
from app.core.config import Settings
from app.schemas.common import DEFAULT_WEIGHTS, NIGHT_WEIGHTS, Place, Weights
from app.schemas.request import Constraints, OrchestratorInput, ParsedRequest
from app.utils.geo import city_for_point
from app.utils.i18n import lang_or_default
from app.utils.sunset import night_mode_active

PARTIAL_CONSTRAINTS = ("max_cost_inr", "arrive_by", "max_walk_m", "min_p_on_time")


def night_override(req: OrchestratorInput, user: UserContext) -> bool | None:
    if req.ui_overrides.night_mode is not None:
        return req.ui_overrides.night_mode
    return user.night_override()


def choose_weights(req: OrchestratorInput, user: UserContext, night: bool) -> Weights:
    if req.ui_overrides.weights is not None:
        return req.ui_overrides.weights
    if night:
        return Weights(**NIGHT_WEIGHTS)
    return user.weights or Weights(**DEFAULT_WEIGHTS)


def with_on_time_threshold(c: Constraints, settings: Settings) -> Constraints:
    """min_p_on_time applies only when arrive_by exists (config value unless given)."""
    if c.arrive_by is None:
        return c.model_copy(update={"min_p_on_time": None})
    if c.min_p_on_time is None:
        return c.model_copy(update={"min_p_on_time": settings.MIN_P_ON_TIME})
    return c


def merge_partial(parsed: ParsedRequest, partial: dict[str, Any] | None) -> ParsedRequest:
    """Fill what the new parse leaves open from the saved partial parse."""
    if not partial:
        return parsed
    old = ParsedRequest.model_validate(partial)
    c = parsed.constraints
    fill = {
        k: getattr(old.constraints, k)
        for k in PARTIAL_CONSTRAINTS
        if getattr(c, k) is None and getattr(old.constraints, k) is not None
    }
    update: dict[str, Any] = {}
    if fill:
        update["constraints"] = c.model_copy(update=fill)
    if parsed.origin is None and old.origin is not None:
        update["origin"] = old.origin
    if parsed.destination is None and old.destination is not None:
        update["destination"] = old.destination
    return parsed.model_copy(update=update) if update else parsed


def from_form(
    req: OrchestratorInput, user: UserContext, settings: Settings, partial: dict[str, Any] | None = None
) -> tuple[ParsedRequest, bool]:
    """(ParsedRequest, night_mode) for input_type form."""
    assert req.form is not None
    form = req.form
    city = city_for_point(form.origin.lat, form.origin.lon)
    night = night_mode_active(city, form.depart_after, night_override(req, user))
    c = form.constraints
    parsed = ParsedRequest(
        request_id=req.request_id,
        language=lang_or_default(req.language_hint or user.language),
        origin=Place.model_validate(form.origin.model_dump()),
        destination=Place.model_validate(form.destination.model_dump()),
        depart_after=form.depart_after,
        constraints=c,
        weights=choose_weights(req, user, night),
        needs_clarification=False,
        clarification_question=None,
        confidence=1.0,
    )
    parsed = merge_partial(parsed, partial)
    return parsed.model_copy(
        update={"constraints": with_on_time_threshold(parsed.constraints, settings)}
    ), night
