// Frontend Guide §12: a list of 30 cards stays light. Only part of it is drawn, and changing something else on
// the screen does not redraw the cards.
import { act, fireEvent, screen } from '@testing-library/react-native';

import Results from '@/app/(tabs)/(plan)/results';
import type { FinalResponse, Recommendation } from '@/types';

import { best, clearClients, demoResponse, mockBackend, renderScreen, seedResults } from './helpers/app';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn(), back: jest.fn(), dismissTo: jest.fn(), canGoBack: () => true },
}));

// One ModeStrip is drawn per card: counting it counts card redraws.
const mockDraws = jest.fn();
jest.mock('@/components/ModeStrip', () => {
  const { ModeStrip } = jest.requireActual('@/components/ModeStrip');
  return {
    ModeStrip: (props: object) => {
      mockDraws();
      return ModeStrip(props);
    },
  };
});

const thirty = (): FinalResponse => {
  const one = best();
  const recommendations: Recommendation[] = Array.from({ length: 30 }, (_, i) => ({
    ...one,
    rank: i + 1,
    journey: { ...one.journey, journey_id: `j_${String(i + 1).padStart(3, '0')}` },
  }));
  return demoResponse({ recommendations, removed: [] });
};

beforeEach(() => {
  jest.clearAllMocks();
  mockBackend();
  seedResults(thirty());
});
afterEach(clearClients);

describe('S07 with 30 routes', () => {
  it('draws only the cards near the screen', async () => {
    await renderScreen(<Results />);
    await screen.findByTestId('open-j_001');
    const cards = screen.getAllByTestId('journey-card').length;
    expect(cards).toBeGreaterThan(0);
    expect(cards).toBeLessThan(30);
  });

  it('does not redraw the cards when a sheet opens', async () => {
    await renderScreen(<Results />);
    await screen.findByTestId('open-j_001');
    // let the list finish its own first measurements
    await act(async () => new Promise((resolve) => setTimeout(resolve, 50)));
    mockDraws.mockClear();
    await fireEvent.press(screen.getByTestId('results-weights'));
    await act(async () => new Promise((resolve) => setTimeout(resolve, 50)));
    expect(screen.getByTestId('weights-done')).toBeTruthy();
    expect(mockDraws).not.toHaveBeenCalled();
  });
});
