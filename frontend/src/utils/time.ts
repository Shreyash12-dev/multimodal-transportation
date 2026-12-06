// Time as the contracts want it: ISO 8601 with +05:30. India has no daylight saving, so IST is a fixed
// offset and nothing here depends on the phone's time zone.

const IST_OFFSET_MIN = 330;
export const IST_SUFFIX = '+05:30';

/** The fixed "now" of the acceptance demo (CLAUDE.md); the backend accepts it in DEMO_MODE. */
export const DEMO_NOW = '2026-11-12T07:40:00+05:30';

const pad = (n: number): string => String(n).padStart(2, '0');

/** A moment -> "2026-11-12T07:40:00+05:30". */
export function toIstIso(date: Date): string {
  const t = new Date(date.getTime() + IST_OFFSET_MIN * 60_000);
  return (
    `${t.getUTCFullYear()}-${pad(t.getUTCMonth() + 1)}-${pad(t.getUTCDate())}` +
    `T${pad(t.getUTCHours())}:${pad(t.getUTCMinutes())}:${pad(t.getUTCSeconds())}${IST_SUFFIX}`
  );
}

export function nowIso(demoTime = false, clock: () => Date = () => new Date()): string {
  return demoTime ? DEMO_NOW : toIstIso(clock());
}

/** "HH:MM" as typed ("9:00", "09.00", "930") -> normalised "HH:MM", else null. */
export function parseClock(text: string): string | null {
  const match = /^\s*(\d{1,2})\s*[:.h]?\s*(\d{2})?\s*$/.exec(text);
  if (!match) return null;
  const hour = Number(match[1]);
  const minute = Number(match[2] ?? '0');
  if (hour > 23 || minute > 59) return null;
  return `${pad(hour)}:${pad(minute)}`;
}

/** The wall-clock "HH:MM" of an ISO +05:30 time. */
export function clockOf(iso: string): string {
  return iso.slice(11, 16);
}

/**
 * The IST date of `reference` at `clock`. With rollForward, a clock time that is not after the reference
 * means the next day ("arrive by 1:00" asked at 23:00).
 */
export function atClock(reference: string, clock: string, rollForward = false): string {
  const sameDay = `${reference.slice(0, 10)}T${clock}:00${IST_SUFFIX}`;
  if (!rollForward || Date.parse(sameDay) > Date.parse(reference)) return sameDay;
  return toIstIso(new Date(Date.parse(sameDay) + 86_400_000));
}

const ID_CHARS = 'abcdefghijklmnopqrstuvwxyz0123456789';

/** r_ + 8 random characters, created on the device so a retry is safe (Frontend Guide §7). */
export function newRequestId(random: () => number = Math.random): string {
  let id = 'r_';
  for (let i = 0; i < 8; i += 1) id += ID_CHARS.charAt(Math.floor(random() * ID_CHARS.length));
  return id;
}
