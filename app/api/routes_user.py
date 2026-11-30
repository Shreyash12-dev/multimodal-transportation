"""(+) GET /v1/config, GET/PUT /v1/me/preferences, DELETE /v1/me, POST /v1/me/device-token.

/v1/config needs no login (the app reads it at start): show_p_on_time = CALIBRATED_P_ON_TIME, voice_enabled =
language service healthy, app default weights + night profile, Frontend Guide §7 slider presets, and the three
cities with their bounding boxes and default map centres.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.deps import CacheDep, SessionDep, UserDep
from app.clients.service_health import lang_service_up
from app.core.config import get_settings
from app.core.errors import SERVICE_AREA_MESSAGE, OutsideServiceArea
from app.core.logging import get_logger
from app.data import media, users
from app.data.cache import journeys_key, partial_key
from app.schemas.common import DEFAULT_WEIGHTS, NIGHT_WEIGHTS, SLIDER_PRESETS, Weights
from app.schemas.response import BBox, CityInfo, ConfigResponse, DeviceTokenRequest, Preferences
from app.utils.geo import CITY_BBOX, CITY_CENTER, CITY_NAMES, city_containing

router = APIRouter(tags=["user"])
log = get_logger(__name__)


def cities() -> list[CityInfo]:
    out = []
    for city, (min_lon, min_lat, max_lon, max_lat) in CITY_BBOX.items():
        lat, lon = CITY_CENTER[city]
        out.append(
            CityInfo.model_validate(
                {
                    "city": city,
                    "name": CITY_NAMES[city],
                    "center": {"lat": lat, "lon": lon},
                    "bbox": BBox(min_lat=min_lat, min_lon=min_lon, max_lat=max_lat, max_lon=max_lon),
                }
            )
        )
    return out


@router.get("/v1/config", response_model=ConfigResponse, response_model_exclude_none=True)
async def get_config() -> ConfigResponse:
    s = get_settings()
    return ConfigResponse(
        show_p_on_time=s.CALIBRATED_P_ON_TIME,
        voice_enabled=await lang_service_up(),
        demo_mode=s.DEMO_MODE,
        min_p_on_time=s.MIN_P_ON_TIME,
        default_weights=Weights(**DEFAULT_WEIGHTS),
        night_weights=Weights(**NIGHT_WEIGHTS),
        slider_presets={name: Weights(**w) for name, w in SLIDER_PRESETS.items()},
        cities=cities(),
    )


@router.get("/v1/me/preferences", response_model=Preferences)
async def get_preferences(user: UserDep, session: SessionDep) -> Preferences:
    return Preferences.model_validate(await users.get_preferences(session, user.id))


@router.put("/v1/me/preferences", response_model=Preferences)
async def put_preferences(body: Preferences, user: UserDep, session: SessionDep) -> Preferences:
    if body.saved_places is not None:
        places: dict[str, dict[str, Any] | None] = {}
        for label, place in body.saved_places.items():
            if place is None:
                places[label] = None
                continue
            city = city_containing(place.lat, place.lon)
            if city is None:
                raise OutsideServiceArea(f"saved_places.{label}: {SERVICE_AREA_MESSAGE}")
            places[label] = {"name": place.name, "lat": place.lat, "lon": place.lon, "city": city}
        await users.replace_saved_places(session, user.id, places)
    await users.put_preferences(
        session,
        user.id,
        weights=body.weights.model_dump(),
        max_walk_m=body.max_walk_m,
        language=body.language,
        night_mode=body.night_mode,
        voice_replies=body.voice_replies,
    )
    return Preferences.model_validate(await users.get_preferences(session, user.id))


@router.delete("/v1/me")
async def delete_me(user: UserDep, session: SessionDep, cache: CacheDep) -> dict[str, bool]:
    """Delete my data (DPDP): all user rows, bookings, preferences, saved places, tokens and voice files,
    and the cached trips of the user's requests (Redis: journeys:, partial:)."""
    trips = await users.request_ids(session, user.id)
    await users.delete_user(session, user.id)
    await session.commit()  # the rows are gone before the app is told so
    await cache.delete(*(key(rid) for rid in trips for key in (journeys_key, partial_key)))
    files = media.delete_user_media(user.id)
    log.info("user_deleted", extra={"voice_files_removed": files})
    return {"deleted": True}


@router.post("/v1/me/device-token")
async def register_device_token(
    body: DeviceTokenRequest, user: UserDep, session: SessionDep
) -> dict[str, bool]:
    await users.add_device_token(session, user.id, body.fcm_token)
    return {"registered": True}
