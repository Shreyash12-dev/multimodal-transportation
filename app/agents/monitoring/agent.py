"""Monitoring and feedback agent (Agent 9). Doc 2 §5 Agent 9, Backend Guide §9 Agent 9.

run(MonitoringInput, session, now) -> MonitoringResult {output: MonitoringOutput, notifications}
  live_events [{type: delay, route_id, delay_min}] (from POST /internal/live-events or the worker): every
  active booking on that route (optionally just input.booking_id) gets an alert (alerts.py: message in the
  user's language, suggested_action rebook when the delay threatens arrive_by). feedback: one anonymous
  crowd_feedback row (feedback_store.py).
sweep(session, cache, now): the worker's monitoring sweep. live:{trip_id} delays (GTFS-Realtime poller) on the
  trips of every active booking -> the same alerts.
deliver(notifications, push): FCM pushes to the users' device tokens AFTER the alerts are committed; tokens
  FCM
  rejects are deleted. Push is optional: not configured -> logged no-op; the app polls GET /v1/alerts anyway.
Active booking = confirmed, from 60 min before valid_from until valid_to. The same alert message is never
stored twice for one booking.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.monitoring import alerts as alert_rules
from app.agents.monitoring import feedback_store
from app.clients.push_client import PushClient
from app.core.logging import get_logger
from app.data import bookings as store
from app.data.cache import Cache, live_key
from app.schemas.agents import LiveEvent, MonitoringInput, MonitoringOutput
from app.schemas.journey import Journey
from app.schemas.response import Alert

log = get_logger(__name__)
DELAY_EVENTS = ("delay",)


@dataclass(frozen=True)
class Notification:
    user_id: str
    tokens: list[str]
    title: str
    body: str
    data: dict[str, Any]


@dataclass
class MonitoringResult:
    output: MonitoringOutput
    notifications: list[Notification] = field(default_factory=list)


async def _store(
    session: AsyncSession, drafts: Iterable[alert_rules.AlertDraft]
) -> tuple[list[Alert], list[Notification]]:
    created: list[Alert] = []
    notes: list[Notification] = []
    for d in drafts:
        if await store.alert_exists(session, d.booking_id, d.type, d.message):
            continue  # this message was already given for this booking
        row = await store.insert_alert(session, d.booking_id, d.type, d.message, d.suggested_action)
        created.append(
            Alert(
                id=row.id,
                booking_id=d.booking_id,
                type=d.type,
                message=d.message,
                suggested_action=d.suggested_action,
                read=False,
            )
        )
        if d.user_id:
            tokens = await store.device_tokens(session, d.user_id)
            if tokens:
                notes.append(
                    Notification(d.user_id, tokens, d.title, d.message, alert_rules.push_data(d, row.id))
                )
    return created, notes


async def handle_events(
    session: AsyncSession, events: Sequence[LiveEvent], now: datetime, booking_id: str | None = None
) -> tuple[list[Alert], list[Notification]]:
    drafts: list[alert_rules.AlertDraft] = []
    for ev in events:
        if ev.type not in DELAY_EVENTS or ev.delay_min is None:
            log.info("live_event_ignored", extra={"type": ev.type, "route_id": ev.route_id})
            continue
        for b in await store.active_bookings(session, now, [ev.route_id], booking_id):
            draft = alert_rules.alert_for(b, ev.route_id, ev.delay_min, now)
            if draft is not None:
                drafts.append(draft)
    return await _store(session, drafts)


async def run(input: MonitoringInput, session: AsyncSession, now: datetime) -> MonitoringResult:
    """Run the monitoring agent."""
    created, notes = await handle_events(session, input.live_events, now, input.booking_id)
    saved = False
    if input.feedback is not None:
        await feedback_store.save_crowd_feedback(session, input.feedback)
        saved = True
    log.info("monitoring_run", extra={"events": len(input.live_events), "alerts": len(created)})
    return MonitoringResult(MonitoringOutput(alerts=created, feedback_saved=saved), notes)


async def sweep(session: AsyncSession, cache: Cache, now: datetime) -> MonitoringResult:
    """Live trip delays (live:{trip_id}) on the trips of every active booking -> alerts."""
    active = await store.active_bookings(session, now)
    trips = sorted({t for b in active for t in b.trip_ids})
    if not trips:
        return MonitoringResult(MonitoringOutput())
    values = await cache.get_many([live_key(t) for t in trips])
    delays = {
        t: float(v["delay_min"])
        for t, v in zip(trips, values, strict=True)
        if isinstance(v, dict) and v.get("delay_min") is not None
    }
    drafts = []
    for b in active:
        journey = Journey.model_validate(b.journey) if b.journey else None
        for leg in journey.legs if journey else []:
            if leg.trip_id in delays and leg.route_id:
                draft = alert_rules.alert_for(b, leg.route_id, delays[leg.trip_id], now)
                if draft is not None:
                    drafts.append(draft)
    created, notes = await _store(session, drafts)
    return MonitoringResult(MonitoringOutput(alerts=created), notes)


async def deliver(notifications: Sequence[Notification], push: PushClient) -> int:
    """Send the pushes (after commit). Returns how many were sent; rejected tokens are deleted."""
    sent = 0
    invalid: list[str] = []
    for n in notifications:
        result = await push.send(n.tokens, n.title, n.body, n.data)
        sent += result.sent
        invalid.extend(result.invalid_tokens)
    if invalid:
        try:
            from app.data.db import session_scope

            async with session_scope() as session:
                await store.delete_device_tokens(session, invalid)
        except Exception as exc:  # cleanup is best effort
            log.warning("device_token_cleanup_failed", extra={"error": type(exc).__name__})
    return sent
