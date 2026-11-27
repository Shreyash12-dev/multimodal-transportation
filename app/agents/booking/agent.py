"""Booking agent (Agent 8, demo). Doc 2 §5 Agent 8, Backend Guide §6 POST /v1/book and §9 Agent 8.

run(BookingRequest, session, user_id, now) -> BookingResponse

1. Load the plan from plan_results by request_id (O2: journey ids repeat across requests); a plan whose
   rows are still being written right after POST /v1/plan is waited for (up to 3 s). Missing, expired
   (24 h) or another user's plan -> 404. The journey must be one of the plan's recommendations (the options
   the
   app shows); its metrics give the price.
2. A confirmed booking of the same request_id + journey_id by this user is returned again (safe retry).
3. booking_id b_xxxxxxxx; ticket.qr_payload TKT|booking_id|journey_id; valid_from = first departure - 10 min;
   valid_to = arrival + margin (ticket.py). total_cost_inr = journey cost x passengers.
4. bookings (with the journey snapshot, route / trip ids, the user's deadline, city) and route_choices
   (request_id, chosen journey, rank position, weights; no user id) are written.
5. is_demo is always true: there is no payment and no operator integration (DEMO_MODE or not), and tickets
   always say Demo (CLAUDE.md rule 9). Real operators / ONDC later keep the same input and output.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.booking import ticket
from app.core.errors import NotFound
from app.core.logging import get_logger
from app.data import bookings as store
from app.data import db, plans
from app.schemas.common import TRANSIT_MODES
from app.schemas.journey import Journey
from app.schemas.response import BookingRequest, BookingResponse, Ticket
from app.utils.time import to_ist

log = get_logger(__name__)

EXPIRED_MESSAGE = "This plan has expired. Please plan the trip again."


def response_from_row(
    b: db.Booking, now: datetime | None = None, rated: bool | None = None
) -> BookingResponse:
    return BookingResponse(
        booking_id=b.booking_id,
        status=b.status,
        is_demo=True,
        ticket=Ticket(qr_payload=b.qr_payload, valid_from=to_ist(b.valid_from), valid_to=to_ist(b.valid_to)),
        total_cost_inr=b.total_cost_inr,
        journey_id=b.journey_id,
        request_id=b.request_id,
        passengers=b.passengers,
        created_at=to_ist(b.created_at) if b.created_at else None,
        journey=Journey.model_validate(b.journey) if b.journey else None,
        phase=ticket.phase(b.valid_from, b.valid_to, now) if now is not None else None,
        rated=rated,
    )


def _recommendation(response: dict[str, Any], journey_id: str) -> dict[str, Any] | None:
    return next(
        (
            r
            for r in response.get("recommendations") or []
            if r.get("journey", {}).get("journey_id") == journey_id
        ),
        None,
    )


async def run(input: BookingRequest, session: AsyncSession, user_id: str, now: datetime) -> BookingResponse:
    """Run the booking agent."""
    plan = await store.load_plan(session, input.request_id, now)
    if plan is None and await plans.wait_saved(input.request_id):  # booked right after planning
        plan = await store.load_plan(session, input.request_id, now)
    if plan is None or plan.user_id != user_id:
        raise NotFound(EXPIRED_MESSAGE)
    rec = _recommendation(plan.response, input.journey_id)
    if rec is None:
        raise NotFound("This journey is not one of the plan's options. Please plan the trip again.")

    existing = await store.find_booking(session, user_id, input.request_id, input.journey_id)
    if existing is not None:
        return response_from_row(existing, now)

    journey = Journey.model_validate(rec["journey"])
    metrics = rec.get("metrics") or {}
    valid_from, valid_to = ticket.validity(journey, metrics.get("time_min_p90"))
    booking_id = ticket.new_booking_id()
    parsed = plan.parsed or {}
    arrive_by = (parsed.get("constraints") or {}).get("arrive_by")
    values = {
        "booking_id": booking_id,
        "user_id": user_id,
        "request_id": input.request_id,
        "journey_id": input.journey_id,
        "passengers": input.passengers,
        "status": "confirmed",
        "is_demo": True,
        "total_cost_inr": round(float(metrics.get("total_cost_inr", 0.0)) * input.passengers, 2),
        "qr_payload": ticket.qr_payload(booking_id, input.journey_id),
        "valid_from": valid_from,
        "valid_to": valid_to,
        "journey": journey.model_dump(mode="json"),
        "route_ids": sorted(
            {leg.route_id for leg in journey.legs if leg.route_id and leg.mode in TRANSIT_MODES}
        ),
        "trip_ids": [leg.trip_id for leg in journey.legs if leg.trip_id],
        "arrive_by": datetime.fromisoformat(arrive_by) if arrive_by else None,
        "city": journey.city,
    }
    await store.insert_booking(session, values)
    await store.insert_route_choice(
        session, input.request_id, input.journey_id, rec.get("rank"), parsed.get("weights")
    )
    log.info("booking_created", extra={"booking_id": booking_id, "request_id": input.request_id})
    return BookingResponse(
        booking_id=booking_id,
        status="confirmed",
        is_demo=True,
        ticket=Ticket(qr_payload=values["qr_payload"], valid_from=valid_from, valid_to=valid_to),
        total_cost_inr=values["total_cost_inr"],
        journey_id=input.journey_id,
        request_id=input.request_id,
        passengers=input.passengers,
        journey=journey,
        phase=ticket.phase(valid_from, valid_to, now),
        rated=False,
    )
