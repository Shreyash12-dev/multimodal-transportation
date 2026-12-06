// The Results card (Frontend Guide §12): every crowd level, with and without estimate flags, long Marathi text.
import { act, fireEvent, render, screen, within } from '@testing-library/react-native';

import '@/i18n';
import { JourneyCard, type JourneyCardProps } from '@/components/JourneyCard';
import mr from '@/i18n/mr.json';
import { usePrefs } from '@/store/prefs';
import type { CrowdLevel, Recommendation } from '@/types';

import { best, demoResponse } from './helpers/app';

const props = (change: Partial<JourneyCardProps> = {}): JourneyCardProps => ({
  recommendation: best(),
  warnings: [],
  showOnTime: false,
  onOpen: jest.fn(),
  ...change,
});

const withMetrics = (metrics: Partial<Recommendation['metrics']>): Recommendation => {
  const rec = best();
  return { ...rec, metrics: { ...rec.metrics, ...metrics } };
};

/** Estimate tags of the whole card (each tag says "Estimate" to a screen reader). */
const estimates = () => screen.queryAllByLabelText('Estimate').length;

beforeEach(() => act(() => usePrefs.setState({ language: 'en' })));

describe('JourneyCard', () => {
  it.each<[CrowdLevel, string]>([
    ['Low', 'Low crowd'],
    ['Medium', 'Medium crowd'],
    ['High', 'High crowd'],
  ])('shows %s crowd in words, tagged as an estimate', async (level, words) => {
    await render(<JourneyCard {...props({ recommendation: withMetrics({ crowd_level: level }) })} />);
    expect(screen.getByText(words)).toBeTruthy();
    // crowd, seat chance and safety are estimates whatever the warnings say
    expect(estimates()).toBe(3);
  });

  it('shows rank, score, legs with durations, time, cost, walk, seat chance and safety', async () => {
    await render(<JourneyCard {...props()} />);
    expect(screen.getByText('Option 1')).toBeTruthy();
    expect(screen.getByText('Score 81/100')).toBeTruthy();
    expect(screen.getByLabelText('Walk, 4 min')).toBeTruthy();
    expect(screen.getByText('125 · 46 min')).toBeTruthy();
    expect(screen.getByTestId('card-time')).toHaveTextContent('1 h 1 min');
    expect(screen.getByText('up to 1 h 10 min')).toBeTruthy();
    expect(screen.getByText('Walk 450 m')).toBeTruthy();
    expect(screen.getByText('Seat chance 40%')).toBeTruthy();
    expect(screen.getByText('Safety 72/100')).toBeTruthy();
  });

  it('leaves cost and time plain without estimate flags', async () => {
    await render(<JourneyCard {...props()} />);
    expect(screen.getByTestId('card-cost')).toHaveTextContent('₹35', { exact: true });
    expect(screen.queryByTestId('cost-estimate')).toBeNull();
    expect(screen.queryByTestId('time-estimate')).toBeNull();
  });

  it('marks an estimated cost with ~ and a tag, and an estimated time with a tag', async () => {
    await render(
      <JourneyCard
        {...props({
          recommendation: withMetrics({ cost_is_estimate: true }),
          warnings: ['delay_is_estimate'],
        })}
      />,
    );
    expect(screen.getByTestId('card-cost')).toHaveTextContent('~₹35', { exact: true });
    expect(screen.getByTestId('cost-estimate')).toBeTruthy();
    expect(screen.getByTestId('time-estimate')).toBeTruthy();
    expect(estimates()).toBe(5);
  });

  it('marks auto times as estimates without live traffic', async () => {
    const withAuto = demoResponse().recommendations![1]!;
    await render(<JourneyCard {...props({ recommendation: withAuto, warnings: ['traffic_unavailable'] })} />);
    expect(screen.getByLabelText('Auto, 7 min, Estimate')).toBeTruthy();
    expect(screen.getByText('~7 min')).toBeTruthy();
    expect(screen.getByTestId('time-estimate')).toBeTruthy();
    expect(screen.getByTestId('card-cost')).toHaveTextContent('~₹66');
  });

  it('shows "Leave by" instead of the on-time chance until it is calibrated', async () => {
    await render(<JourneyCard {...props({ leaveBy: '2026-11-12T07:52:00+05:30' })} />);
    expect(screen.getByText('Leave by 7:52 AM')).toBeTruthy();
    expect(screen.queryByText(/on time/i)).toBeNull();
    expect(screen.queryByTestId('reason-88pct_on_time')).toBeNull();
  });

  it('shows the on-time chance and its reason chip once calibrated', async () => {
    await render(
      <JourneyCard {...props({ showOnTime: true, leaveBy: '2026-11-12T07:52:00+05:30' })} />,
    );
    expect(within(screen.getByTestId('on-time')).getByText('On time 88%')).toBeTruthy();
    expect(screen.getByTestId('reason-88pct_on_time')).toBeTruthy();
    expect(screen.queryByTestId('leave-by')).toBeNull();
  });

  it('translates known reasons and shows nothing for an unknown one', async () => {
    const rec = { ...best(), reasons: ['cheapest', 'low_walk', 'step_free', 'brand_new_reason'] };
    await render(<JourneyCard {...props({ recommendation: rec })} />);
    for (const text of ['Cheapest', 'Little walking', 'Step free']) expect(screen.getByText(text)).toBeTruthy();
    expect(screen.queryByText('brand_new_reason')).toBeNull();
    expect(screen.queryByTestId('reason-brand_new_reason')).toBeNull();
  });

  it('opens the route and the next-bus advice', async () => {
    const onOpen = jest.fn();
    const onNextBus = jest.fn();
    const nextBus = demoResponse().next_bus_advice;
    await render(<JourneyCard {...props({ onOpen, onNextBus, nextBus })} />);
    await fireEvent.press(screen.getByTestId('view-j_001'));
    await fireEvent.press(screen.getByTestId('open-j_001'));
    expect(onOpen.mock.calls).toEqual([['j_001'], ['j_001']]);
    await fireEvent.press(screen.getByTestId('next-bus-strip'));
    expect(onNextBus).toHaveBeenCalledTimes(1);
    expect(screen.getByText('Schedule based')).toBeTruthy();
  });

  it('has no next-bus strip without advice', async () => {
    await render(<JourneyCard {...props()} />);
    expect(screen.queryByTestId('next-bus-strip')).toBeNull();
  });

  it('names the failed limit on a closest option', async () => {
    await render(<JourneyCard {...props({ removedCode: 'too_late' })} />);
    expect(screen.getByText('Arrives too late')).toBeTruthy();
  });

  it('keeps long Marathi text whole, in Devanagari', async () => {
    await act(() => usePrefs.setState({ language: 'mr' }));
    const rec = best();
    rec.journey.legs[1]!.route_short_name = 'हिंजवडी ते पुणे स्टेशन जलद वातानुकूलित सेवा १२५';
    rec.reasons = ['cheapest', 'fastest', 'low_walk', 'safest', 'least_crowded', 'step_free'];
    await render(
      <JourneyCard
        {...props({
          recommendation: rec,
          warnings: ['delay_is_estimate'],
          leaveBy: '2026-11-12T07:52:00+05:30',
          nextBus: { ...demoResponse().next_bus_advice!, decision: 'wait', extra_wait_min: 15 },
          onNextBus: jest.fn(),
        })}
      />,
    );
    expect(screen.getByText(/हिंजवडी ते पुणे स्टेशन जलद वातानुकूलित सेवा १२५/)).toBeTruthy();
    expect(screen.getByText('वेळापत्रकानुसार तुम्ही आणखी १५ मिनिटे थांबू शकता')).toBeTruthy();
    expect(screen.getByText(mr.reasons.least_crowded)).toBeTruthy();
    expect(screen.getByText('सकाळी ७:५२ पर्यंत निघा')).toBeTruthy();
    expect(screen.getByTestId('card-cost')).toHaveTextContent('₹३५');
    // Text may wrap and grow: nothing is cut to a number of lines.
    const texts = screen.root!.queryAll((node) => node.type === 'Text');
    expect(texts.length).toBeGreaterThan(10);
    expect(texts.filter((node) => node.props.numberOfLines !== undefined)).toEqual([]);
  });
});
