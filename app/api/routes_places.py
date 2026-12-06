"""(+) GET /v1/places/suggest?q&lang&lat&lon (Backend Guide §6, Frontend S06).

Order of sources: gazetteer trigram search (D5, Postgres GIN indexes), the user's saved places (home,
college, work; words such as "college" or "कॉलेज" resolve to them first), then the Nominatim-compatible
geocoder, only when the first two found nothing (app.clients.geocoder: usage policy, 24 h cache). Every
suggestion lies inside one of the three city boxes; a user location outside them is rejected with
outside_service_area.
With a location, places in the user's city come first, whatever their score (Known issue 83); places of
another city follow and always carry their city, so the app can say that nothing matched in the user's city.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import CacheDep, SessionDep, UserDep, user_limit
from app.clients import geocoder
from app.core.errors import SERVICE_AREA_MESSAGE, OutsideServiceArea, ValidationFailed
from app.data import gazetteer
from app.schemas.common import Language
from app.schemas.response import PlaceSuggestion, PlaceSuggestResponse
from app.utils.geo import city_containing

router = APIRouter(prefix="/v1/places", tags=["places"])


@router.get(
    "/suggest",
    response_model=PlaceSuggestResponse,
    response_model_exclude_none=True,
    dependencies=[Depends(user_limit("places", "PLACES_RATE_LIMIT_PER_MIN"))],
)
async def suggest(
    user: UserDep,
    session: SessionDep,
    cache: CacheDep,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    lang: Language = "en",
    lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    limit: Annotated[int, Query(ge=1, le=10)] = 5,
) -> PlaceSuggestResponse:
    if (lat is None) != (lon is None):
        raise ValidationFailed("lat and lon must be sent together")
    location: tuple[float, float] | None = None
    if lat is not None and lon is not None:
        if city_containing(lat, lon) is None:
            raise OutsideServiceArea(SERVICE_AREA_MESSAGE)
        location = (lat, lon)

    saved = await gazetteer.load_saved_places(session, user.id)
    hits = await gazetteer.search_db(
        session, q, lang=lang, limit=limit, saved_places=saved, user_location=location
    )
    items = [h.to_suggestion() for h in hits if city_containing(h.lat, h.lon) is not None]
    for item in items:
        item["city"] = item.get("city") or city_containing(item["lat"], item["lon"])
    if location is not None:
        local = city_containing(*location)
        items.sort(key=lambda i: i["city"] != local)  # stable: the score order stays within each group
    if not items:
        items = (await geocoder.search(q, lang=lang, cache=cache))[:limit]
    return PlaceSuggestResponse(items=[PlaceSuggestion.model_validate(i) for i in items])
