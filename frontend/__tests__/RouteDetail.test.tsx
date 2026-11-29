// S08: timeline, map, numbers, last-mile card, model transparency, variants and Book.
import { act, fireEvent, screen, within } from '@testing-library/react-native';
import { router, useLocalSearchParams } from 'expo-router';

import RouteDetail from '@/app/(tabs)/(plan)/route/[journeyId]';
import type { FinalResponse, Recommendation } from '@/types';
import { routeGeometry } from '@/utils/route_geometry';

import { clearClients, demoResponse, renderScreen, seedResults, mockBackend } from './helpers/app';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn(), back: jest.fn(), setParams: jest.fn(), canGoBack: () => true },
  useLocalSearchParams: jest.fn(),
}));

const open = async (journeyId: string, response: FinalResponse = demoResponse()) => {
  jest.mocked(useLocalSearchParams).mockReturnValue({ journeyId });
  seedResults(response);
  await renderScreen(<RouteDetail />);
};

/** The demo response with j_002 as the auto version of j_001. */
const withVariants = (): FinalResponse => {
  const response = demoResponse();
  const [walk, auto] = response.recommendations as [Recommendation, Recommendation];
  auto.journey.variant_of = walk.journey.journey_id;
  return response;
};

beforeEach(() => {
  jest.clearAllMocks();
  mockBackend();
});
afterEach(clearClients);

describe('S08 Route detail', () => {
  it('lists each leg with its times and stop names', async () => {
    await open('j_001');
    const bus = within(screen.getByTestId('leg-l2'));
    expect(bus.getByText('Bus 125')).toBeTruthy();
    expect(bus.getByText('7:50 AM')).toBeTruthy();
    expect(bus.getByText('8:36 AM')).toBeTruthy();
    expect(bus.getByText('Hinjewadi Phase 1 (Shivaji Chowk)')).toBeTruthy();
    expect(bus.getByText('COEP Hostel')).toBeTruthy();
    expect(within(screen.getByTestId('leg-l1')).getByText('Hinjewadi Phase 1')).toBeTruthy();
    expect(within(screen.getByTestId('leg-l3')).getByText('COEP')).toBeTruthy();
  });

  it('replaces the route engine\'s "Origin" and "Destination" with the user\'s places', async () => {
    const response = demoResponse();
    const legs = response.recommendations![0]!.journey.legs;
    legs[0].from.name = 'Origin';
    legs[legs.length - 1]!.to.name = 'Destination';
    await open('j_001', response);
    expect(screen.queryByText('Origin')).toBeNull();
    expect(within(screen.getByTestId('leg-l1')).getByText('Hinjewadi Phase 1')).toBeTruthy();
    expect(within(screen.getByTestId('leg-l3')).getByText('COEP')).toBeTruthy();
  });

  it('draws the legs, stops and both ends on the map', async () => {
    await open('j_001');
    expect(screen.getByTestId('route-map')).toBeTruthy();
    const geometry = routeGeometry(demoResponse().recommendations![0]!.journey);
    expect(geometry.lines.map((line) => line.mode)).toEqual(['walk', 'bus', 'walk']);
    expect(geometry.stops.map((stop) => stop.name)).toEqual(['Hinjewadi Phase 1 (Shivaji Chowk)', 'COEP Hostel']);
    expect([geometry.start, geometry.end]).toEqual([
      { lat: 18.5913, lon: 73.7389 },
      { lat: 18.5293, lon: 73.8568 },
    ]);
    expect(screen.getByText('Start: Hinjewadi Phase 1')).toBeTruthy();
    expect(screen.getByText('Destination: COEP')).toBeTruthy();
  });

  it('falls back to the journey polyline when a leg has no points', () => {
    const journey = demoResponse().recommendations![0]!.journey;
    journey.legs[1]!.from = { stop_id: 'PUN:S_1' };
    journey.legs[1]!.to = { stop_id: 'PUN:S_2' };
    const geometry = routeGeometry(journey);
    expect(geometry.lines).toEqual([{ id: 'journey', mode: null, points: journey.polyline }]);
  });

  it('shows the numbers, the safety factors and "Unknown" where nothing is known', async () => {
    const response = demoResponse();
    response.recommendations![0]!.metrics.accessibility = { step_free: null, footpath_quality: null };
    await open('j_001', response);
    const card = within(screen.getByTestId('metrics-card'));
    expect(card.getByText('1 h 1 min')).toBeTruthy();
    expect(card.getByText('up to 1 h 10 min')).toBeTruthy();
    expect(card.getByText('₹35')).toBeTruthy();
    expect(within(screen.getByTestId('factor-lighting')).getByText('70/100')).toBeTruthy();
    expect(within(screen.getByTestId('metric-step-free')).getByText('Unknown')).toBeTruthy();
    expect(within(screen.getByTestId('metric-footpath')).getByText('Unknown')).toBeTruthy();
    expect(screen.queryByTestId('metric-lastMileCost')).toBeNull();
  });

  it('says what is known about steps and footpaths, and hides factors that were not sent', async () => {
    const response = demoResponse();
    delete response.recommendations![0]!.metrics.safety_factors;
    await open('j_001', response);
    expect(within(screen.getByTestId('metric-step-free')).getByText('Yes')).toBeTruthy();
    expect(within(screen.getByTestId('metric-footpath')).getByText('Good')).toBeTruthy();
    expect(screen.queryByTestId('factor-lighting')).toBeNull();
  });

  it('describes an auto last mile as an estimate, with its wait, fare and availability', async () => {
    await open('j_002');
    const mile = within(screen.getByTestId('mile-last'));
    expect(mile.getByText('Auto')).toBeTruthy();
    expect(mile.getByText('1.8 km')).toBeTruthy();
    expect(mile.getByText('4 min')).toBeTruthy();
    expect(mile.getByText('~₹31')).toBeTruthy();
    expect(mile.getByText('82%')).toBeTruthy();
    expect(mile.getAllByLabelText('Estimate').length).toBeGreaterThan(0);
    expect(screen.getByTestId('metric-lastMileCost')).toHaveTextContent(/~₹31/);
    // a walk has no auto availability
    expect(within(screen.getByTestId('mile-first')).queryByTestId('mile-availability')).toBeNull();
    expect(within(screen.getByTestId('mile-first')).queryAllByLabelText('Estimate')).toEqual([]);
  });

  it('explains how it was estimated in plain words', async () => {
    const response = demoResponse();
    response.recommendations![0]!.model_versions = {
      crowd: 'crowd-v0.2.0-lgbm-sim',
      delay: 'delay-v0.1.0-buffer',
      fare: 'fare-v1-rto',
    };
    await open('j_001', response);
    await fireEvent.press(screen.getByTestId('route-models'));
    const crowd = within(screen.getByTestId('model-crowd'));
    expect(crowd.getByText('Learned model')).toBeTruthy();
    expect(crowd.getByText('Trained on simulated data. Its accuracy is not known.')).toBeTruthy();
    expect(within(screen.getByTestId('model-delay')).getByText('Rule-based estimate')).toBeTruthy();
    expect(within(screen.getByTestId('model-fare')).getByText('Rule-based estimate')).toBeTruthy();
  });

  it('compares the walk and auto versions only when both are recommended', async () => {
    await open('j_001');
    expect(screen.queryByTestId('route-compare')).toBeNull();
    await act(async () => seedResults(withVariants()));
    await fireEvent.press(screen.getByTestId('route-compare'));
    const walk = within(screen.getByTestId('variant-walk'));
    const auto = within(screen.getByTestId('variant-auto'));
    expect(walk.getByText('₹35')).toBeTruthy();
    expect(walk.getByText('Shown now')).toBeTruthy();
    expect(auto.getByText('~₹31')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('variant-view-auto'));
    expect(router.setParams).toHaveBeenCalledWith({ journeyId: 'j_002' });
  });

  it('puts the next-bus advice on the best route only, and Book goes to the booking route', async () => {
    await open('j_001');
    await fireEvent.press(screen.getByTestId('next-bus-strip'));
    expect(router.push).toHaveBeenCalledWith({ pathname: '/nextbus', params: { from: 'route' } });
    await fireEvent.press(screen.getByTestId('route-book'));
    expect(router.push).toHaveBeenCalledWith('/booking/j_001');
    expect(screen.getByText('Demo only: no real payment')).toBeTruthy();
  });

  it('has no next-bus advice on another route', async () => {
    await open('j_002');
    expect(screen.queryByTestId('next-bus-strip')).toBeNull();
  });

  it('says so when the route is not in the results', async () => {
    await open('j_404');
    expect(screen.getByText('This route is not in the current results.')).toBeTruthy();
  });
});
