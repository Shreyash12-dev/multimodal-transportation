/* Generated from contracts/agents/feedback_request.json by `npm run types`. Do not edit. */

export interface FeedbackRequest {
  feedback?: CrowdFeedback | null;
  rating?: RatingRequest | null;
}
/**
 * One crowd tap. Never carries a user id (CLAUDE.md rule 10).
 */
export interface CrowdFeedback {
  route_id: string;
  stop_id: string;
  time: string;
  crowd: 'Empty' | 'Seats' | 'Standing' | 'Packed';
  could_board: boolean;
}
export interface RatingRequest {
  booking_id: string;
  stars: number;
}
