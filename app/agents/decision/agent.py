"""Decision and explanation agent (Agent 7). Doc 2 §5 Agent 7, Backend Guide §9 Agent 7.
Deterministic Python; the LLM only words the explanation (Phase 9), never decides.

run(DecisionInput) -> DecisionOutput
    {"ranked", "removed", "explanation_text", "language", "facts", "no_result"}

1. filter.py   hard constraints -> removed with over_budget / too_late / over_walk_limit / low_on_time_prob
2. pareto.py   dominated journeys dropped (logged, not listed in removed)
3. ranker.py   min-max normalisation across the remaining set (all equal -> 0), the weighted score, rank by
               score, then the rank model (ModelClient, one item) may reorder; the stub keeps the order
4. reasons.py  cheapest, fastest, low_walk, safest, least_crowded, step_free, NNpct_on_time
5. explain.py  facts list in code, template text in en/hi/mr (LLM wording with the number check in Phase 9)
No result: when nothing passes the filters, `ranked` holds the CLOSEST_OPTIONS journeys with the smallest
total violation (no Pareto step: the user should see the nearest misses), every removed journey stays in
`removed`, no_result=true, and the text names the constraint the closest option failed ("Cheapest route is
Rs 120, over your Rs 100 limit").

select() (steps 1-3 without the rank model) is pure; the orchestrator also uses it to pick the top
journeys for Agent 6 before the full decision runs, and decide() is the fallback when the node times out.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

from app.agents.decision import explain
from app.agents.decision.filter import Checked, apply_filters, closest
from app.agents.decision.pareto import pareto_front
from app.agents.decision.ranker import Scored, personalise, rank_by_formula, scores
from app.agents.decision.reasons import reasons_for
from app.clients.model_client import ModelClient, get_model_client
from app.core.config import get_settings
from app.schemas.agents import DecisionInput, DecisionOutput, RankedItem
from app.schemas.common import TRANSIT_MODES
from app.schemas.journey import Journey
from app.schemas.response import Removed

CLOSEST_OPTIONS: Final = 3
SCORE_DIGITS: Final = 3


def removed_item(journey_id: str, journey: Journey | None, reason: str | None) -> Removed:
    """A removed option with what it was (Known issue 61): modes in leg order without walk and repeats, and
    the route names of its transit legs. Without the journey (not expected) only the id and the reason."""
    if journey is None:
        return Removed(journey_id=journey_id, reason=reason or "")
    modes = list(dict.fromkeys(leg.mode for leg in journey.legs if leg.mode != "walk"))
    for mile in (journey.first_mile, journey.last_mile):
        if mile is not None and mile.mode != "walk" and mile.mode not in modes:
            if mile is journey.first_mile:
                modes.insert(0, mile.mode)
            else:
                modes.append(mile.mode)
    names = [
        leg.route_short_name for leg in journey.legs if leg.mode in TRANSIT_MODES and leg.route_short_name
    ]
    return Removed(
        journey_id=journey_id,
        reason=reason or "",
        modes=modes or None,
        route_short_names=list(dict.fromkeys(names)) or None,
    )


@dataclass
class DecisionDeps:
    models: ModelClient | None = None
    use_rank_model: bool = True
    user_id: str | None = None
    request_id: str | None = None


@dataclass
class Selection:
    ranked: list[Scored]
    removed: list[Checked]
    checked: dict[str, Checked] = field(default_factory=dict)
    pareto_dropped: list[str] = field(default_factory=list)
    no_result: bool = False


def select(inp: DecisionInput, request_id: str | None = None) -> Selection:
    """Steps 1-3: filter, Pareto, formula ranking (or the closest options when nothing passes)."""
    starts = {j.journey_id: j.legs[0].depart for j in inp.journeys}
    result = apply_filters(inp.scored_journeys, inp.constraints, starts, inp.now)
    checked = {c.journey.journey_id: c for c in [*result.kept, *result.removed]}
    if result.kept:
        front = pareto_front([c.journey for c in result.kept], request_id)
        return Selection(
            ranked=rank_by_formula(front.front, inp.weights),
            removed=result.removed,
            checked=checked,
            pareto_dropped=[j.journey_id for j, _ in front.dropped],
        )
    nearest = closest(result.removed, CLOSEST_OPTIONS)
    s = scores([c.journey for c in nearest], inp.weights)
    return Selection(
        ranked=[Scored(c.journey, s[i]) for i, c in enumerate(nearest)],
        removed=result.removed,
        checked=checked,
        no_result=bool(nearest),
    )


def finish(inp: DecisionInput, sel: Selection, ranked: list[Scored], calibrated: bool) -> DecisionOutput:
    """Steps 4-5 on a final order: reasons, removed list, facts and the template explanation."""
    journeys: dict[str, Journey] = {j.journey_id: j for j in inp.journeys}
    all_metrics = [sj.metrics for sj in inp.scored_journeys]
    items = [
        RankedItem(
            rank=i + 1,
            journey_id=r.journey.journey_id,
            score=round(r.score, SCORE_DIGITS),
            reasons=reasons_for(r.journey.metrics, all_metrics),
        )
        for i, r in enumerate(ranked)
    ]
    best = None
    if ranked:
        top = ranked[0].journey.journey_id
        best = explain.Option(sel.checked[top], journeys.get(top))
    text, facts = explain.build(
        lang=inp.language,
        constraints=inp.constraints,
        best=best,
        removed=[explain.Option(c, journeys.get(c.journey.journey_id)) for c in sel.removed],
        next_bus=inp.next_bus_advice,
        calibrated=calibrated,
        no_result=sel.no_result,
    )
    return DecisionOutput(
        ranked=items,
        removed=[
            removed_item(c.journey.journey_id, journeys.get(c.journey.journey_id), c.reason)
            for c in sel.removed
        ],
        explanation_text=text,
        language=inp.language,
        facts=facts,
        no_result=sel.no_result,
    )


def decide(inp: DecisionInput, request_id: str | None = None) -> DecisionOutput:
    """Fully deterministic decision (no rank model, template text): the orchestrator's fallback."""
    sel = select(inp, request_id)
    return finish(inp, sel, sel.ranked, get_settings().CALIBRATED_P_ON_TIME)


async def run(input: DecisionInput, deps: DecisionDeps | None = None) -> DecisionOutput:
    """Run the decision agent."""
    d = deps or DecisionDeps()
    sel = select(input, d.request_id)
    ranked = sel.ranked
    if d.use_rank_model and not sel.no_result and input.now is not None:
        ranked, _ = await personalise(
            ranked, input.weights, input.now, d.models or get_model_client(), d.user_id, d.request_id
        )
    return finish(input, sel, ranked, get_settings().CALIBRATED_P_ON_TIME)
