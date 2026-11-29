// What the route map draws, taken from the response: each leg's line, the stops, and the two ends.
import type { Journey, LatLon, Leg, LegEndpoint } from '@/types';

export interface RouteLine {
  id: string;
  /** null: the journey's single polyline, drawn when a leg has no points of its own. */
  mode: Leg['mode'] | null;
  routeId?: string | null;
  points: LatLon[];
}

export interface RouteStop extends LatLon {
  name: string;
}

export interface RouteGeometry {
  lines: RouteLine[];
  stops: RouteStop[];
  start: LatLon | null;
  end: LatLon | null;
}

function toPoint(end: LegEndpoint): LatLon | null {
  return end.lat != null && end.lon != null ? { lat: end.lat, lon: end.lon } : null;
}

const endpoints = (leg: Leg): LegEndpoint[] => [leg.from, ...(leg.intermediate_stops ?? []), leg.to];

/** The leg's polyline, else straight lines through its stops (the built GTFS has no shapes). */
function legPoints(leg: Leg): LatLon[] {
  if (leg.polyline && leg.polyline.length > 1) return leg.polyline;
  return endpoints(leg).flatMap((end) => toPoint(end) ?? []);
}

export function routeGeometry(journey: Journey): RouteGeometry {
  const perLeg: RouteLine[] = journey.legs.map((leg) => ({
    id: leg.leg_id,
    mode: leg.mode,
    routeId: leg.route_id,
    points: legPoints(leg),
  }));
  const drawable = perLeg.filter((line) => line.points.length > 1);
  const whole = journey.polyline ?? [];
  const lines: RouteLine[] =
    drawable.length < perLeg.length && whole.length > 1
      ? [{ id: 'journey', mode: null, points: whole }]
      : drawable;

  const stops = new Map<string, RouteStop>();
  for (const leg of journey.legs) {
    if (leg.mode !== 'bus' && leg.mode !== 'metro' && leg.mode !== 'train') continue;
    for (const end of endpoints(leg)) {
      const point = toPoint(end);
      if (point) stops.set(`${point.lat},${point.lon}`, { ...point, name: end.stop_name ?? end.name ?? '' });
    }
  }

  const first = journey.legs[0];
  const last = journey.legs[journey.legs.length - 1]!;
  return {
    lines,
    stops: [...stops.values()],
    start: toPoint(first.from) ?? lines[0]?.points[0] ?? null,
    end: toPoint(last.to) ?? lines.at(-1)?.points.at(-1) ?? null,
  };
}

/** Every point of the drawing: what the map has to show. */
export function allPoints({ lines, stops, start, end }: RouteGeometry): LatLon[] {
  return [...lines.flatMap((line) => line.points), ...stops, ...(start ? [start] : []), ...(end ? [end] : [])];
}
