// The one sum the app works out: the review screen's total before the booking exists. It repeats the booking
// agent's rule (app/agents/booking/agent.py, Known issue 70): bus, metro and train fares are per person, auto
// and cab fares per vehicle (an auto seats 3, a cab 4). The ticket shows the backend's own total.
import type { Journey, Metrics } from '@/types';

const SEATS = { auto: 3, cab: 4 } as const;
type RoadMode = keyof typeof SEATS;

const isRoad = (mode: string | undefined): mode is RoadMode => mode === 'auto' || mode === 'cab';

/** auto / cab anywhere in the journey: legs, first and last mile. */
export function roadModes(journey: Journey): RoadMode[] {
  const modes = [...journey.legs.map((l) => l.mode), journey.first_mile?.mode, journey.last_mile?.mode];
  return [...new Set(modes.filter(isRoad))];
}

/** Autos or cabs the group needs: the smallest vehicle in the journey decides. */
export function vehiclesFor(journey: Journey, passengers: number): number {
  const road = roadModes(journey);
  const seats = road.length ? Math.min(...road.map((m) => SEATS[m])) : SEATS.cab;
  return Math.ceil(passengers / seats);
}

export interface FareSplit {
  perPerson: number;
  perVehicle: number;
  vehicles: number;
  total: number;
}

const round2 = (n: number) => Math.round(n * 100) / 100;

/** The group's fare; null split fields (an older plan) with an auto or cab fall back to cost x passengers. */
export function bookingFare(metrics: Metrics, journey: Journey, passengers: number): FareSplit {
  const { total_cost_inr: total, fare_per_person_inr: person, fare_per_vehicle_inr: vehicle } = metrics;
  if (person == null || vehicle == null) {
    // no split: all per person (the backend does the same, and cannot do better for an auto or cab either)
    return { perPerson: total, perVehicle: 0, vehicles: 0, total: round2(total * passengers) };
  }
  const vehicles = vehicle > 0 ? vehiclesFor(journey, passengers) : 0;
  return { perPerson: person, perVehicle: vehicle, vehicles, total: round2(person * passengers + vehicle * vehicles) };
}

/** Per-person cost x passengers (a journey with no auto or cab). */
export function bookingTotal(perPerson: number, passengers: number): number {
  return round2(perPerson * passengers);
}
