/* Generated from contracts/agents/auth_tokens.json by `npm run types`. Do not edit. */

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type?: 'bearer';
  expires_in_s: number;
  user_id: string;
  is_new_user?: boolean | null;
  demo: boolean;
}
