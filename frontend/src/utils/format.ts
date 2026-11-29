// Display formatting per language (Frontend Guide §9). Pure functions: no Intl, so Hermes, web and Jest
// give the same text. Place names are never touched.
import type { Language } from '@/types';

const DEVANAGARI = ['०', '१', '२', '३', '४', '५', '६', '७', '८', '९'];

/** ASCII digits -> Devanagari digits for hi and mr. */
export function localDigits(text: string, lang: Language): string {
  return lang === 'en' ? text : text.replace(/\d/g, (d) => DEVANAGARI[Number(d)]!);
}

/** Indian digit grouping: 1,200 and 1,00,000. */
function groupIndian(n: number): string {
  const digits = String(n);
  if (digits.length <= 3) return digits;
  const head = digits.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ',');
  return `${head},${digits.slice(-3)}`;
}

/** ₹35, or ~₹35 when the backend says the cost is an estimate. */
export function formatInr(amount: number, lang: Language, estimate = false): string {
  const text = `₹${groupIndian(Math.round(amount))}`;
  return localDigits(estimate ? `~${text}` : text, lang);
}

const UNITS: Record<Language, { m: string; km: string; min: string; h: string }> = {
  en: { m: 'm', km: 'km', min: 'min', h: 'h' },
  hi: { m: 'मी', km: 'किमी', min: 'मिनट', h: 'घंटे' },
  mr: { m: 'मी', km: 'किमी', min: 'मिनिटे', h: 'तास' },
};

export function formatDistance(metres: number, lang: Language): string {
  const u = UNITS[lang];
  const rounded = Math.round(metres);
  if (rounded < 1000) return localDigits(`${rounded} ${u.m}`, lang);
  const km = (metres / 1000).toFixed(1).replace(/\.0$/, '');
  return localDigits(`${km} ${u.km}`, lang);
}

export function formatMinutes(minutes: number, lang: Language): string {
  const u = UNITS[lang];
  const total = Math.round(minutes);
  if (total < 60) return localDigits(`${total} ${u.min}`, lang);
  const hours = Math.floor(total / 60);
  const rest = total % 60;
  return localDigits(rest ? `${hours} ${u.h} ${rest} ${u.min}` : `${hours} ${u.h}`, lang);
}

/** A probability the backend sends as 0-1: 0.88 -> "88%". */
export function formatPercent(value: number, lang: Language): string {
  return localDigits(`${Math.round(value * 100)}%`, lang);
}

/** A 0-1 score shown out of 100: 0.72 -> "72". Only the scale changes. */
export function outOfHundred(value: number, lang: Language): string {
  return localDigits(String(Math.round(value * 100)), lang);
}

/** How long a leg lasts, read off its own depart and arrive times, to label it. */
export function legMinutes(leg: { depart: string; arrive: string }): number {
  return Math.max(0, Math.round((Date.parse(leg.arrive) - Date.parse(leg.depart)) / 60_000));
}

/** Part of the day, as Hindi and Marathi say clock times. */
function dayPeriod(hour: number, lang: 'hi' | 'mr'): string {
  const [morning, noon, evening, night] =
    lang === 'hi' ? ['सुबह', 'दोपहर', 'शाम', 'रात'] : ['सकाळी', 'दुपारी', 'संध्याकाळी', 'रात्री'];
  if (hour >= 4 && hour < 12) return morning!;
  if (hour >= 12 && hour < 16) return noon!;
  if (hour >= 16 && hour < 20) return evening!;
  return night!;
}

/** "2026-11-10T08:35:00+05:30" (or "08:35") -> "8:35 AM" / "सुबह ८:३५" / "सकाळी ८:३५". Always IST. */
export function formatTime(value: string, lang: Language): string {
  const clock = value.includes('T') ? value.slice(11, 16) : value.slice(0, 5);
  const hour = Number(clock.slice(0, 2));
  const minute = clock.slice(3, 5);
  if (!Number.isInteger(hour) || !/^\d{2}$/.test(minute)) return value;
  const h12 = hour % 12 || 12;
  if (lang === 'en') return `${h12}:${minute} ${hour < 12 ? 'AM' : 'PM'}`;
  return `${dayPeriod(hour, lang)} ${localDigits(`${h12}:${minute}`, lang)}`;
}
