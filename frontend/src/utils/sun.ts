// Sunset check used only to decide whether to show the night-mode toggle on S05. Same NOAA approximation
// as app/utils/sunset.py; the backend decides night mode for the plan itself.

const ZENITH_DEG = 90.833;
const rad = (deg: number) => (deg * Math.PI) / 180;

/** Minutes after UTC midnight of sunrise (rising) or sunset. */
function sunEventUtcMin(dayOfYear: number, lat: number, lon: number, rising: boolean): number {
  const g = ((2 * Math.PI) / 365) * (dayOfYear - 1);
  const eqtime =
    229.18 *
    (0.000075 +
      0.001868 * Math.cos(g) -
      0.032077 * Math.sin(g) -
      0.014615 * Math.cos(2 * g) -
      0.040849 * Math.sin(2 * g));
  const decl =
    0.006918 -
    0.399912 * Math.cos(g) +
    0.070257 * Math.sin(g) -
    0.006758 * Math.cos(2 * g) +
    0.000907 * Math.sin(2 * g) -
    0.002697 * Math.cos(3 * g) +
    0.00148 * Math.sin(3 * g);
  const cosHa =
    Math.cos(rad(ZENITH_DEG)) / (Math.cos(rad(lat)) * Math.cos(decl)) - Math.tan(rad(lat)) * Math.tan(decl);
  const ha = (Math.acos(Math.max(-1, Math.min(1, cosHa))) * 180) / Math.PI;
  return 720 - 4 * (lon + (rising ? ha : -ha)) - eqtime;
}

/** True after sunset or before sunrise at the point, for an ISO +05:30 time. */
export function isNight(iso: string, lat: number, lon: number): boolean {
  const year = Number(iso.slice(0, 4));
  const midnightUtc = Date.UTC(year, Number(iso.slice(5, 7)) - 1, Number(iso.slice(8, 10)));
  const dayOfYear = Math.round((midnightUtc - Date.UTC(year, 0, 1)) / 86_400_000) + 1;
  const rise = midnightUtc + sunEventUtcMin(dayOfYear, lat, lon, true) * 60_000;
  const set = midnightUtc + sunEventUtcMin(dayOfYear, lat, lon, false) * 60_000;
  const when = Date.parse(iso);
  return when < rise || when >= set;
}
