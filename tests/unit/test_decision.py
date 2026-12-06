"""Decision agent (Agent 7): filter, Pareto, normalisation, score formula, ranking, reasons, explanation facts
and the number check in en / hi / mr, the no-result path. The code that decides is fully tested here."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest

from app.agents.decision import agent, explain, filter, pareto, ranker, reasons
from app.clients.model_client import ModelClient, ModelResult
from app.schemas.agents import DecisionInput, ExplanationFact
from app.schemas.common import Weights
from app.schemas.request import Constraints
from app.schemas.response import NextBusAdvice
from app.schemas.scoring import ScoredJourney
from app.utils.time import IST
from tests.journey_builders import bus_journey, cab_journey, metro_journey, offline_http

NOW = datetime(2026, 11, 12, 8, 0, tzinfo=IST)
DEADLINE = NOW + timedelta(minutes=60)
EQUAL = Weights(time=1 / 6, cost=1 / 6, safety=1 / 6, crowd=1 / 6, walk=1 / 6, on_time=1 / 6)
W = Weights(time=0.2, cost=0.25, safety=0.1, crowd=0.15, walk=0.2, on_time=0.1)


def sj(jid: str, **m: Any) -> ScoredJourney:
    metrics: dict[str, Any] = {
        "time_min_p50": 40,
        "time_min_p90": 50,
        "p_on_time": 0.9,
        "total_cost_inr": 35,
        "cost_is_estimate": False,
        "crowd_level": "Medium",
        "crowd_score": 0.5,
        "seat_chance": 0.4,
        "safety_score": 0.7,
        "walk_m": 300,
        "accessibility": {"step_free": None, "footpath_quality": None},
    }
    metrics.update(m)
    metrics["time_min_p90"] = max(metrics["time_min_p90"], metrics["time_min_p50"])
    return ScoredJourney.model_validate(
        {"journey_id": jid, "metrics": metrics, "model_versions": {"fare": "fare-v1-rto"}}
    )


def check(s: ScoredJourney, **c: Any) -> filter.Checked:
    return filter.check(s, Constraints(**c), NOW, NOW)


# ---------------------------------------------------------------- filter
def test_over_budget() -> None:
    c = check(sj("j_1", total_cost_inr=120), max_cost_inr=100)
    assert c.reason == "over_budget" and c.violations[0].size == pytest.approx(0.2)
    assert check(sj("j_1", total_cost_inr=100), max_cost_inr=100).ok  # equal is within budget


def test_too_late_uses_p50_arrival() -> None:
    late = check(sj("j_1", time_min_p50=70), arrive_by=DEADLINE)
    assert late.reason == "too_late"
    assert late.arrival_p50 == NOW + timedelta(minutes=70)
    assert late.violations[0].size == pytest.approx(10 / 60)
    assert check(sj("j_1", time_min_p50=60, time_min_p90=90), arrive_by=DEADLINE).ok  # p50 on the minute


def test_walk_limit_only_when_set() -> None:
    assert check(sj("j_1", walk_m=900)).ok  # no hard limit: low walking is only a weight
    c = check(sj("j_1", walk_m=900), max_walk_m=600)
    assert c.reason == "over_walk_limit" and c.violations[0].size == pytest.approx(0.5)


def test_on_time_threshold_only_with_deadline() -> None:
    assert check(sj("j_1", p_on_time=0.5), min_p_on_time=0.7).ok  # no arrive_by: threshold ignored
    c = check(sj("j_1", p_on_time=0.5), min_p_on_time=0.7, arrive_by=DEADLINE)
    assert c.reason == "low_on_time_prob"


def test_reason_order_and_total_violation() -> None:
    c = check(
        sj("j_1", total_cost_inr=150, time_min_p50=90, walk_m=1200, p_on_time=0.3),
        max_cost_inr=100,
        arrive_by=DEADLINE,
        max_walk_m=600,
        min_p_on_time=0.7,
    )
    assert [v.code for v in c.violations] == list(filter.CHECK_ORDER)
    assert c.reason == "over_budget"
    assert c.total_violation == pytest.approx(0.5 + 0.5 + 1.0 + 0.4 / 0.7)


def test_apply_filters_and_closest() -> None:
    out = filter.apply_filters(
        [sj("j_1", total_cost_inr=130), sj("j_2", total_cost_inr=110), sj("j_3")],
        Constraints(max_cost_inr=100),
        {},
        NOW,
    )
    assert [c.journey.journey_id for c in out.kept] == ["j_3"]
    assert [c.journey.journey_id for c in filter.closest(out.removed, 3)] == ["j_2", "j_1"]


# ---------------------------------------------------------------- Pareto
def test_dominates_needs_strictly_better_somewhere() -> None:
    a, b = sj("j_a"), sj("j_b")
    assert not pareto.dominates(a.metrics, b.metrics)  # identical: neither dominates
    better = sj("j_c", total_cost_inr=30)
    assert pareto.dominates(better.metrics, a.metrics)
    assert not pareto.dominates(a.metrics, better.metrics)


@pytest.mark.parametrize(
    ("field", "worse"),
    [
        ("time_min_p50", 50),
        ("total_cost_inr", 50),
        ("crowd_score", 0.9),
        ("safety_score", 0.5),
        ("walk_m", 900),
        ("p_on_time", 0.6),
    ],
)
def test_pareto_each_criterion(field: str, worse: float) -> None:
    best, dominated = sj("j_1"), sj("j_2", **{field: worse})
    out = pareto.pareto_front([dominated, best])
    assert [j.journey_id for j in out.front] == ["j_1"]
    assert out.dropped == [(dominated, "j_1")]


def test_pareto_keeps_tradeoffs() -> None:
    cheap_slow, fast_dear = sj("j_1", time_min_p50=60, total_cost_inr=20), sj("j_2", total_cost_inr=300)
    assert len(pareto.pareto_front([cheap_slow, fast_dear]).front) == 2


# ---------------------------------------------------------------- normalisation and score
def test_normalise() -> None:
    assert ranker.normalise([10, 20, 30]) == [0.0, 0.5, 1.0]
    assert ranker.normalise([5, 5, 5]) == [0.0, 0.0, 0.0]  # all equal -> 0
    assert ranker.normalise([7]) == [0.0]
    assert ranker.normalise([]) == []


def test_score_formula_exact() -> None:
    w = W
    s = ranker.score_formula(w, 0.25, 0.5, 0.7, 0.4, 1.0, 0.9)
    expected = 0.2 * 0.75 + 0.25 * 0.5 + 0.1 * 0.7 + 0.15 * 0.6 + 0.2 * 0.0 + 0.1 * 0.9
    assert s == pytest.approx(expected)


def test_scores_normalise_across_the_set() -> None:
    a = sj("j_1", time_min_p50=30, total_cost_inr=100, walk_m=0, safety_score=0.6, crowd_score=0.2)
    b = sj("j_2", time_min_p50=60, total_cost_inr=20, walk_m=800, safety_score=0.8, crowd_score=0.6)
    sa, sb = ranker.scores([a, b], W)
    assert sa == pytest.approx(0.2 * 1 + 0.25 * 0 + 0.1 * 0.6 + 0.15 * 0.8 + 0.2 * 1 + 0.1 * 0.9)
    assert sb == pytest.approx(0.2 * 0 + 0.25 * 1 + 0.1 * 0.8 + 0.15 * 0.4 + 0.2 * 0 + 0.1 * 0.9)


def test_all_equal_set_scores_from_raw_metrics_only() -> None:
    a, b = sj("j_1"), sj("j_2")
    sa, sb = ranker.scores([a, b], W)
    assert sa == sb == pytest.approx(0.2 + 0.25 + 0.1 * 0.7 + 0.15 * 0.5 + 0.2 + 0.1 * 0.9)
    assert [r.journey.journey_id for r in ranker.rank_by_formula([a, b], W)] == ["j_1", "j_2"]  # stable


# ---------------------------------------------------------------- rank model reorder
class FakeRank(ModelClient):
    def __init__(self, order: list[str] | None, raises: bool = False) -> None:
        super().__init__(call_logger=None, http=offline_http())
        self.order, self.raises = order, raises
        self.items: list[Any] = []

    async def predict(self, model: Any, items: Any, request_id: str | None = None) -> ModelResult:
        assert model == "rank"
        self.items = list(items)
        if self.raises:
            raise RuntimeError("boom")
        ranked = [{"journey_id": j, "personal_score": 0.5} for j in self.order or []]
        return ModelResult("rank", [{"ranked": ranked, "model_version": "rank-v9"}], [], False, "rank-v9", 1)


async def test_rank_model_reorders_and_keeps_formula_scores() -> None:
    a, b = sj("j_1", total_cost_inr=10), sj("j_2", total_cost_inr=50, time_min_p50=20)
    ranked = ranker.rank_by_formula([a, b], W)
    fake = FakeRank(["j_2", "j_1"])
    out, version = await ranker.personalise(ranked, W, NOW, fake, "u_1")
    assert [r.journey.journey_id for r in out] == ["j_2", "j_1"] and version == "rank-v9"
    assert {r.journey.journey_id: r.score for r in out} == {r.journey.journey_id: r.score for r in ranked}
    item = fake.items[0]
    assert item["context"] == {"hour": 8, "day": 3} and item["user_id"] == "u_1"
    assert item["weights"]["cost"] == 0.25 and len(item["candidates"]) == 2


@pytest.mark.parametrize("fake", [FakeRank(["j_1", "j_9"]), FakeRank(["j_1"]), FakeRank(None, raises=True)])
async def test_rank_model_bad_answer_keeps_formula_order(fake: FakeRank) -> None:
    ranked = ranker.rank_by_formula([sj("j_1", total_cost_inr=10), sj("j_2")], W)
    out, version = await ranker.personalise(ranked, W, NOW, fake)
    assert out == ranked and version is None


async def test_rank_stub_keeps_the_formula_order() -> None:
    js = [sj("j_1", total_cost_inr=80), sj("j_2", total_cost_inr=20, walk_m=900), sj("j_3", time_min_p50=25)]
    ranked = ranker.rank_by_formula(js, W)
    models = ModelClient(call_logger=None, http=offline_http())
    out, version = await ranker.personalise(ranked, W, NOW, models)
    assert out == ranked and version == "rank-v0-passthrough"


# ---------------------------------------------------------------- reasons
def test_reason_codes() -> None:
    a = sj("j_1", total_cost_inr=35, walk_m=300, p_on_time=0.88, accessibility={"step_free": True})
    b = sj("j_2", total_cost_inr=120, time_min_p50=25, safety_score=0.9, crowd_score=0.2, walk_m=100)
    all_m = [a.metrics, b.metrics]
    assert reasons.reasons_for(a.metrics, all_m) == ["cheapest", "low_walk", "step_free", "88pct_on_time"]
    assert reasons.reasons_for(b.metrics, all_m) == [
        "fastest",
        "low_walk",
        "safest",
        "least_crowded",
        "90pct_on_time",
    ]


def test_superlatives_need_two_candidates_and_on_time_threshold() -> None:
    only = sj("j_1", walk_m=900, p_on_time=0.79)
    assert reasons.reasons_for(only.metrics, [only.metrics]) == []
    assert reasons.on_time_code(0.876) == "88pct_on_time"


# ---------------------------------------------------------------- explanation number check
def facts(*values: str) -> list[ExplanationFact]:
    return [ExplanationFact(key=f"k{i}", value=v) for i, v in enumerate(values)]


def test_numbers_in_handles_formats() -> None:
    assert explain.numbers_in("Rs 1,200 at 08:35, 3.0 km, ४५ मिनट") == ["1200", "8:35", "3", "45"]


def test_number_check_passes_and_fails() -> None:
    f = facts("Bus 125", "Rs 35", "8:35 AM", "9:00 AM")
    assert explain.check_numbers("Bus 125 for Rs 35, arriving 8:35, before 9:00.", f) == []
    assert explain.check_numbers("Arrive at 8 o'clock, 35 min after 9", f) == []  # hour of a clock fact
    assert explain.check_numbers("Bus 125 costs Rs 40", f) == ["40"]
    assert explain.choose_text("Bus 125 costs Rs 40", "template", f) == "template"
    assert explain.choose_text("Bus 125 costs Rs 35", "template", f) == "Bus 125 costs Rs 35"
    assert explain.choose_text(None, "template", f) == "template"


def demo_input(lang: str, **kw: Any) -> DecisionInput:
    bus = bus_journey("j_001", first_walk_m=300, last_walk_m=150)
    metro, cab = metro_journey("j_002"), cab_journey("j_003")
    scored = [
        sj("j_001", total_cost_inr=35, time_min_p50=55, walk_m=450, p_on_time=0.88),
        sj("j_002", total_cost_inr=122, cost_is_estimate=True, time_min_p50=48, walk_m=130),
        sj("j_003", total_cost_inr=350, cost_is_estimate=True, time_min_p50=30, walk_m=0),
    ]
    return DecisionInput(
        scored_journeys=scored,
        constraints=Constraints(max_cost_inr=100, arrive_by=bus.legs[0].depart + timedelta(minutes=60)),
        weights=W,
        language=lang,  # type: ignore[arg-type]
        journeys=[bus, metro, cab],
        now=bus.legs[0].depart,
        **kw,
    )


@pytest.mark.parametrize("lang", ["en", "hi", "mr"])
@pytest.mark.parametrize("calibrated", [False, True])
def test_template_numbers_are_facts(lang: str, calibrated: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "CALIBRATED_P_ON_TIME", calibrated)
    advice = NextBusAdvice(decision="wait", extra_wait_min=6, reason_code="next_bus_less_crowded", buses=[])
    out = agent.decide(demo_input(lang, next_bus_advice=advice))
    assert out.language == lang and out.explanation_text
    assert explain.check_numbers(out.explanation_text, out.facts) == []
    keys = {f.key for f in out.facts}
    assert {"best.label", "best.cost", "limit.budget", "removed.over_budget.cost"} <= keys
    assert "next_bus.extra_wait_min" in keys
    assert ("best.on_time_pct" in keys) is calibrated  # p_on_time only when calibrated (rule 9)
    for number in ("125", "35", "122", "100", "6"):
        assert number in explain.numbers_in(out.explanation_text)


def test_english_template_text() -> None:
    out = agent.decide(demo_input("en"))
    assert out.explanation_text.startswith("Best: Bus 125, 450 m walk. Rs 35, about 55 min")
    assert "Auto + Metro was removed: about Rs 122 is over your Rs 100 limit." in out.explanation_text
    assert [r.journey_id for r in out.ranked] == ["j_001"]
    assert [(r.journey_id, r.reason) for r in out.removed] == [
        ("j_002", "over_budget"),
        ("j_003", "over_budget"),
    ]
    assert "cheapest" in out.ranked[0].reasons and not out.no_result
    # Known issue 61: each removed option says what it was
    j2 = next(r for r in out.removed if r.journey_id == "j_002")
    assert j2.modes and "walk" not in j2.modes and set(j2.modes) <= {"bus", "metro", "train", "auto", "cab"}


def test_removed_item_names_modes_and_routes() -> None:
    from app.schemas.journey import MileSegment
    from tests.journey_builders import bus_journey, cab_journey

    base = bus_journey()
    legs = [
        leg.model_copy(update={"route_short_name": "125"}) if leg.mode == "bus" else leg for leg in base.legs
    ]
    bus = base.model_copy(
        update={
            "legs": legs,
            "first_mile": MileSegment(mode="auto", distance_m=900, duration_min=4, cost_inr=30),
        }
    )
    item = agent.removed_item(bus.journey_id, bus, "over_budget")
    assert item.reason == "over_budget" and item.modes == ["auto", "bus"]
    assert item.route_short_names == ["125"]
    cab = agent.removed_item("j_003", cab_journey(), "late")
    assert agent.removed_item("j_009", None, "late").modes is None
    assert cab.modes == ["cab"] and cab.route_short_names is None


def test_estimated_best_fare_starts_its_sentence_with_a_capital() -> None:
    inp = demo_input("en")
    estimated = sj("j_001", total_cost_inr=35, cost_is_estimate=True, time_min_p50=55, walk_m=450)
    inp = inp.model_copy(update={"scored_journeys": [estimated, *inp.scored_journeys[1:]]})
    out = agent.decide(inp)
    assert "walk. About Rs 35, about 55 min" in out.explanation_text
    assert "removed: about Rs 122" in out.explanation_text  # mid-sentence stays lower case
    assert explain.check_numbers(out.explanation_text, out.facts) == []


def test_schedule_wording_for_wait_advice() -> None:
    advice = NextBusAdvice(decision="wait", extra_wait_min=6, reason_code="estimate_from_schedule", buses=[])
    out = agent.decide(demo_input("en", next_bus_advice=advice))
    assert "timetable estimate" in out.explanation_text


# ---------------------------------------------------------------- no result
@pytest.mark.parametrize("lang", ["en", "hi", "mr"])
def test_no_result_returns_closest_and_names_the_constraint(lang: str) -> None:
    inp = demo_input(lang).model_copy(update={"constraints": Constraints(max_cost_inr=20)})
    out = agent.decide(inp)
    assert out.no_result
    assert [r.journey_id for r in out.ranked] == ["j_001", "j_002", "j_003"]  # smallest violation first
    assert {r.reason for r in out.removed} == {"over_budget"} and len(out.removed) == 3
    assert explain.check_numbers(out.explanation_text, out.facts) == []
    assert "35" in explain.numbers_in(out.explanation_text) and "20" in explain.numbers_in(
        out.explanation_text
    )
    if lang == "en":
        assert out.explanation_text.startswith("No route fits all your limits. Cheapest route is Rs 35")


def test_no_result_too_late_message() -> None:
    inp = demo_input("en").model_copy(
        update={"constraints": Constraints(arrive_by=NOW.replace(day=12, hour=8, minute=10))}
    )
    out = agent.decide(inp)
    assert out.no_result and "Fastest route arrives around" in out.explanation_text


async def test_run_uses_rank_model_and_pareto_drops_silently() -> None:
    dominated = sj("j_009", total_cost_inr=40, time_min_p50=60, walk_m=500, p_on_time=0.8)
    inp = demo_input("en")
    inp = inp.model_copy(update={"scored_journeys": [*inp.scored_journeys, dominated]})
    models = ModelClient(call_logger=None, http=offline_http())
    out = await agent.run(inp, agent.DecisionDeps(models=models))
    assert [r.journey_id for r in out.ranked] == ["j_001"]
    assert "j_009" not in {r.journey_id for r in out.removed}  # Pareto removals are not listed


def test_empty_input() -> None:
    out = agent.decide(demo_input("en").model_copy(update={"scored_journeys": []}))
    assert out.ranked == [] and out.removed == [] and out.explanation_text == ""
