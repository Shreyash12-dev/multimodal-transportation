// The one sum the app works out: the review screen's total before the booking exists. It repeats the booking
// agent's rule (app/agents/booking/agent.py: journey cost x passengers); the ticket shows the backend's own
// total.
export function bookingTotal(perPerson: number, passengers: number): number {
  return Math.round(perPerson * passengers * 100) / 100;
}
