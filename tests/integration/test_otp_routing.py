"""Route planner against the running OpenTripPlanner (marker needs_services; skipped when OTP is not up).

Start it with scripts/build_otp_graph.ps1 (or `docker compose --profile routing up -d otp` once the graph
exists). Checks the acceptance-demo pair on the real Pune graph: PUN:125 boards within ~350 m of Hinjewadi
Phase 1 and reaches COEP, a metro + auto alternative exists, and a warm planner call fits the budget.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator

import httpx
import pytest

from app.agents.route_planner import agent
from app.clients.routing_client import RoutingClient
from app.core.config import get_settings
from app.schemas.agents import RoutePlannerInput
from app.utils.cities import CITIES
from app.utils.geo import haversine_m
from tests.conftest import load_fixture

pytestmark = pytest.mark.needs_services
DEMO = RoutePlannerInput.model_validate(load_fixture("route_planner_input.json"))
ORIGIN = (18.5913, 73.7389)
COEP = (18.5293, 73.8568)


@pytest.fixture
async def otp() -> AsyncIterator[RoutingClient]:
    url = get_settings().OTP_URL
    try:
        async with httpx.AsyncClient(timeout=2) as probe:
            ok = (await probe.get(f"{url.rstrip('/')}/otp/")).status_code == 200
    except httpx.HTTPError:
        ok = False
    if not ok:
        pytest.skip(f"OpenTripPlanner not reachable at {url} (scripts/build_otp_graph.ps1)")
    client = RoutingClient(url, timeout_ms=5000)
    await client.warm_up()
    yield client
    await client.aclose()


async def test_demo_pair_on_the_pune_graph(otp: RoutingClient) -> None:
    out = await agent.run(DEMO, client=otp, budget_ms=5000)
    assert out.status == "ok" and out.engine_version.startswith("otp-2.")
    bus = [j for j in out.candidates if any(leg.route_id == "PUN:125" for leg in j.legs)]
    assert bus, "no PUN:125 journey"
    leg = next(leg for leg in bus[0].legs if leg.route_id == "PUN:125")
    assert haversine_m(*ORIGIN, leg.from_.lat or 0, leg.from_.lon or 0) <= 350
    assert haversine_m(*COEP, leg.to.lat or 0, leg.to.lon or 0) <= 400
    assert leg.trip_id == "PUN:125_0750_01" and len(leg.alternatives or []) >= 3
    combos = [j for j in out.candidates if [lg.mode for lg in j.legs][:2] == ["auto", "metro"]]
    assert combos, "no metro + auto alternative"
    assert {"auto", "cab"} <= {j.legs[0].mode for j in out.candidates if len(j.legs) == 1}


async def _graph_has(otp: RoutingClient, city: str) -> None:
    if CITIES[city].bus_feed not in await otp.feeds(city):
        pytest.skip(f"the running graph has no {city} data (scripts/build_otp_graph.ps1)")


@pytest.mark.parametrize(
    ("city", "modes"),
    [("mumbai", {"train", "metro", "bus", "auto", "cab"}), ("nashik", {"bus", "auto", "cab"})],
)
async def test_city_sample_on_the_live_graph(otp: RoutingClient, city: str, modes: set[str]) -> None:
    await _graph_has(otp, city)
    trip = load_fixture("city_samples.json")[city]["sample"]
    inp = RoutePlannerInput.model_validate(
        {
            "origin": {k: trip["origin"][k] for k in ("lat", "lon")},
            "destination": {k: trip["destination"][k] for k in ("lat", "lon")},
            "depart_after": trip["depart_after"],
            "arrive_by": trip["arrive_by"],
        }
    )
    await agent.run(inp, client=otp, budget_ms=5000)  # warm this query
    t0 = time.perf_counter()
    out = await agent.run(inp, client=otp)  # the city's own budget
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert out.status == "ok", out
    assert modes <= {leg.mode for j in out.candidates for leg in j.legs}, out.warnings
    assert elapsed_ms < 1500, f"{elapsed_ms:.0f} ms"


async def test_warm_planner_call_fits_the_budget(otp: RoutingClient) -> None:
    await agent.run(DEMO, client=otp, budget_ms=5000)  # warm this exact query
    t0 = time.perf_counter()
    out = await agent.run(DEMO, client=otp, budget_ms=get_settings().OTP_TIMEOUT_MS)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert out.status == "ok"
    assert elapsed_ms < 1000, f"{elapsed_ms:.0f} ms"  # budget 400 ms; slack for a loaded CI/Docker host
