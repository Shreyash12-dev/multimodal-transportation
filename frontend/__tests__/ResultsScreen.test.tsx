// S07 on the mock backend: tabs, removed reasons, warnings, re-plans and the no-route state.
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import { router } from 'expo-router';

import Results from '@/app/(tabs)/(plan)/results';
import { usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import type { FinalResponse } from '@/types';
import { DEMO_NOW } from '@/utils/time';

import {
  best,
  clearClients,
  demoResponse,
  renderScreen,
  seedResults,
  sent,
  textRequest,
  mockBackend,
} from './helpers/app';

jest.mock('expo-router', () => ({
  router: {
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    dismissTo: jest.fn(),
    canGoBack: () => true,
  },
}));

const open = async () => {
  await renderScreen(<Results />);
  await screen.findByTestId('open-j_001');
};

beforeEach(() => {
  jest.clearAllMocks();
  mockBackend();
  seedResults();
});
afterEach(clearClients);

describe('S07 Results', () => {
  it('lists the recommendations in the order sent, with the explanation and the summary', async () => {
    await open();
    expect(screen.getAllByTestId('journey-card')).toHaveLength(2);
    expect(screen.getByTestId('explanation')).toHaveTextContent(/Best: Bus 125/);
    expect(screen.getByText('To COEP')).toBeTruthy();
    expect(screen.getByText('Budget ₹100')).toBeTruthy();
    expect(screen.getByText('Arrive by 9:00 AM')).toBeTruthy();
    expect(screen.getByText('Walk under 800 m')).toBeTruthy();
    expect(screen.queryByTestId('speaker')).toBeNull();
    expect(screen.queryByTestId('no-route')).toBeNull();
  });

  it('puts the next-bus strip and "Leave by" on the first card only', async () => {
    await open();
    expect(screen.getAllByTestId('next-bus-strip')).toHaveLength(1);
    expect(screen.getAllByTestId('leave-by')).toHaveLength(1);
    await fireEvent.press(screen.getByTestId('next-bus-strip'));
    expect(router.push).toHaveBeenCalledWith('/nextbus');
  });

  it('offers the speaker only when there is audio', async () => {
    seedResults(demoResponse({ audio_url: 'http://localhost:8001/media/x' }));
    await open();
    expect(screen.getByTestId('speaker')).toBeTruthy();
  });

  it('shows removed routes with the reason in plain words, unknown ones as "Not suitable"', async () => {
    seedResults(
      demoResponse({
        removed: [
          { journey_id: 'j_007', reason: 'over_budget' },
          { journey_id: 'j_008', reason: 'too_late' },
          { journey_id: 'j_009', reason: 'over_walk_limit' },
          { journey_id: 'j_010', reason: 'low_on_time_prob' },
          { journey_id: 'j_011', reason: 'some_new_filter' },
        ],
      }),
    );
    await open();
    await fireEvent.press(screen.getByTestId('segment-removed'));
    const expected = {
      j_007: 'Over budget',
      j_008: 'Arrives too late',
      j_009: 'Too much walking',
      j_010: 'Unlikely to be on time',
      j_011: 'Not suitable',
    };
    for (const [id, words] of Object.entries(expected)) {
      const card = within(await screen.findByTestId(`removed-${id}`));
      expect(card.getByText(words)).toBeTruthy();
      expect(card.getByText(`Route reference ${id}`)).toBeTruthy();
    }
    expect(screen.queryByTestId('journey-card')).toBeNull();
    await fireEvent.press(screen.getByTestId('segment-ranked'));
    expect(await screen.findAllByTestId('journey-card')).toHaveLength(2);
  });

  it('names a removed route by its modes and route numbers', async () => {
    seedResults(
      demoResponse({
        removed: [
          { journey_id: 'j_007', reason: 'over_budget', modes: ['metro', 'auto'], route_short_names: ['Aqua'] },
          { journey_id: 'j_008', reason: 'too_late', modes: ['bus'], route_short_names: ['125'] },
        ],
      }),
    );
    await open();
    await fireEvent.press(screen.getByTestId('segment-removed'));
    const metro = within(await screen.findByTestId('removed-j_007'));
    expect(metro.getByText('Metro Aqua + Auto')).toBeTruthy();
    expect(metro.getByText('Over budget')).toBeTruthy();
    const bus = within(screen.getByTestId('removed-j_008'));
    expect(bus.getByText('Bus 125')).toBeTruthy();
    expect(bus.getByText('Arrives too late')).toBeTruthy();
  });

  it('says so when nothing was removed', async () => {
    seedResults(demoResponse({ removed: [] }));
    await open();
    await fireEvent.press(screen.getByTestId('segment-removed'));
    expect(screen.getByText('No routes were removed.')).toBeTruthy();
  });

  it('opens What-if from its tab and the route from a card', async () => {
    await open();
    await fireEvent.press(screen.getByTestId('segment-whatif'));
    expect(router.push).toHaveBeenCalledWith('/whatif');
    await fireEvent.press(screen.getByTestId('view-j_001'));
    expect(router.push).toHaveBeenCalledWith('/route/j_001');
  });

  it('shows the warnings banner', async () => {
    await open();
    const banner = within(screen.getByTestId('warnings-banner'));
    expect(banner.getByText('Some values are estimates.')).toBeTruthy();
  });

  it('asks again in the new language, with a new request_id', async () => {
    await open();
    await fireEvent.press(screen.getByTestId('segment-mr'));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(usePrefs.getState().language).toBe('mr');
    expect(sent[0]).toMatchObject({ input_type: 'form', language_hint: 'mr', now: DEMO_NOW });
    expect(sent[0]!.request_id).not.toBe('r_8f21');
    expect(sent[0]!.form).toEqual(usePlan.getState().lastResultsRequest!.form);
    await act(async () => usePrefs.getState().setLanguage('en'));
  });

  it('repeats typed words in the new language, so their limits are read again', async () => {
    seedResults(demoResponse(), textRequest());
    await open();
    expect(screen.getByText('You asked: “Rs 100, college by 9 AM”')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('segment-hi'));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({ input_type: 'text', text: 'Rs 100, college by 9 AM', language_hint: 'hi' });
    expect(sent[0]).not.toHaveProperty('form');
    await act(async () => usePrefs.getState().setLanguage('en'));
  });

  it('re-plans as a form with the new weights', async () => {
    await open();
    await fireEvent.press(screen.getByTestId('results-weights'));
    await fireEvent.press(screen.getByTestId('preset-cheapest'));
    await fireEvent.press(screen.getByTestId('weights-done'));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({
      input_type: 'form',
      ui_overrides: {
        weights: { time: 0.15, cost: 0.4, safety: 0.1, crowd: 0.1, walk: 0.15, on_time: 0.1 },
      },
      form: { constraints: { max_cost_inr: 100 } },
    });
    expect(await screen.findByText('Priorities: Cheapest')).toBeTruthy();
  });

  it('does not re-plan when the priorities are unchanged or the sheet is closed', async () => {
    await open();
    await fireEvent.press(screen.getByTestId('results-weights'));
    await fireEvent.press(screen.getByTestId('weights-done'));
    await fireEvent.press(screen.getByTestId('results-weights'));
    await fireEvent.press(screen.getByTestId('preset-safest'));
    await fireEvent.press(screen.getByTestId('sheet-close'));
    expect(sent).toHaveLength(0);
  });

  it('re-plans on refresh with a new request_id', async () => {
    await open();
    await fireEvent.press(screen.getByTestId('results-refresh'));
    await waitFor(() => expect(sent).toHaveLength(1));
    await waitFor(() => expect(usePlan.getState().lastResults!.request_id).toBe(sent[0]!.request_id));
    expect(sent[0]!.request_id).not.toBe('r_8f21');
    // pull to refresh does the same
    const list = screen.getByTestId('results-list');
    await act(async () => list.props.refreshControl.props.onRefresh());
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[1]!.request_id).not.toBe(sent[0]!.request_id);
  });

  it('keeps the results and offers Retry when the new plan fails', async () => {
    mockBackend({
      plan: (request): FinalResponse => ({
        request_id: request.request_id,
        language: 'en',
        status: 'error',
        explanation_text: 'Route planning is temporarily unavailable.',
        latency_ms: 1,
      }),
    });
    await open();
    await fireEvent.press(screen.getByTestId('results-refresh'));
    const failure = await screen.findByTestId('replan-error');
    expect(within(failure).getByText('Route planning is temporarily unavailable.')).toBeTruthy();
    expect(usePlan.getState().lastResults!.request_id).toBe('r_8f21');
    await fireEvent.press(screen.getByTestId('replan-retry'));
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[1]!.request_id).toBe(sent[0]!.request_id);
    // newer results (here from another screen) put the old failure away
    await screen.findByTestId('replan-error');
    await act(async () => usePlan.setState({ lastResults: demoResponse({ request_id: 'r_newer001' }) }));
    expect(screen.queryByTestId('replan-error')).toBeNull();
  });

  describe('no-route state', () => {
    const noRoute = () =>
      demoResponse({
        recommendations: [best()],
        removed: [{ journey_id: 'j_001', reason: 'over_budget' }],
        explanation_text: 'No route fits all your limits. Cheapest route is Rs 35, over your Rs 20 limit.',
      });

    it('names the failed limit and offers to change it', async () => {
      seedResults(noRoute());
      await open();
      const card = within(screen.getByTestId('no-route'));
      expect(card.getByText('No route fits all your limits')).toBeTruthy();
      expect(card.getByTestId('explanation')).toHaveTextContent(/over your Rs 20 limit/);
      expect(card.getByTestId('raise-budget')).toBeTruthy();
      expect(card.getByTestId('edit-weights')).toBeTruthy();
      // the closest option says why it does not fit
      expect(within(screen.getByTestId('journey-card')).getByText('Over budget')).toBeTruthy();
      await fireEvent.press(screen.getByTestId('segment-removed'));
      expect(await screen.findByTestId('removed-j_001')).toBeTruthy();
    });

    it('re-plans with the raised budget', async () => {
      seedResults(noRoute());
      await open();
      await fireEvent.press(screen.getByTestId('raise-budget'));
      expect(screen.getByTestId('budget-input').props.value).toBe('100');
      await fireEvent.changeText(screen.getByTestId('budget-input'), '150');
      await fireEvent.press(screen.getByTestId('budget-apply'));
      await waitFor(() => expect(sent).toHaveLength(1));
      expect(sent[0]!.form!.constraints).toEqual({
        max_cost_inr: 150,
        arrive_by: '2026-11-12T09:00:00+05:30',
        max_walk_m: 800,
      });
    });

    it('opens the priorities', async () => {
      seedResults(noRoute());
      await open();
      await fireEvent.press(screen.getByTestId('edit-weights'));
      expect(screen.getByTestId('preset-cheapest')).toBeTruthy();
    });
  });

  it('draws only some of 30 cards at first (FlashList)', async () => {
    const recommendations = Array.from({ length: 30 }, (_, i) => {
      const rec = best();
      return { ...rec, rank: i + 1, journey: { ...rec.journey, journey_id: `j_${100 + i}` } };
    });
    seedResults(demoResponse({ recommendations, removed: [] }));
    await renderScreen(<Results />);
    await screen.findByTestId('open-j_100');
    expect(screen.getAllByTestId('journey-card').length).toBeLessThan(30);
  });

  it('asks for a plan first when there are no results', async () => {
    usePlan.setState({ lastResults: null });
    await renderScreen(<Results />);
    expect(screen.getByText('No results yet. Plan a trip first.')).toBeTruthy();
  });
});
