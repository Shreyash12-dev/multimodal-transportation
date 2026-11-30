"""POST /v1/feedback (Backend Guide §6, Frontend S14).

Body: feedback {route_id, stop_id, time, crowd (Empty|Seats|Standing|Packed), could_board} and/or rating
{booking_id, stars}. Login is required (it keeps the training data free of anonymous spam), but the user id is
never written to crowd_feedback. Returns {feedback_saved: true}.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.agents.monitoring import feedback_store
from app.api.deps import SessionDep, UserDep, user_limit
from app.core.errors import NotFound
from app.schemas.response import FeedbackRequest, FeedbackResponse

router = APIRouter(prefix="/v1", tags=["feedback"])


@router.post(
    "/feedback",
    response_model=FeedbackResponse,
    dependencies=[Depends(user_limit("feedback", "FEEDBACK_RATE_LIMIT_PER_MIN"))],
)
async def post_feedback(body: FeedbackRequest, user: UserDep, session: SessionDep) -> FeedbackResponse:
    if body.rating is not None and not await feedback_store.user_owns_booking(
        session, user.id, body.rating.booking_id
    ):
        raise NotFound("Booking not found")
    if body.feedback is not None:
        await feedback_store.save_crowd_feedback(session, body.feedback)
    if body.rating is not None:
        await feedback_store.save_rating(session, body.rating)
    return FeedbackResponse(feedback_saved=True)
