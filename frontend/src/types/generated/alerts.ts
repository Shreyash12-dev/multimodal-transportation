/* Generated from contracts/agents/alerts.json by `npm run types`. Do not edit. */

export interface AlertsResponse {
  alerts: Alert[];
}
export interface Alert {
  type: string;
  message: string;
  suggested_action?: string | null;
  id?: string | null;
  booking_id?: string | null;
  read?: boolean | null;
  created_at?: string | null;
}
