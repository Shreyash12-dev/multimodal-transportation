// Frontend Guide §8: each warning code and the banner it shows, in three languages.
import { act, render, screen } from '@testing-library/react-native';

import '@/i18n';
import { WarningsBanner } from '@/components/WarningsBanner';
import en from '@/i18n/en.json';
import hi from '@/i18n/hi.json';
import mr from '@/i18n/mr.json';
import { usePrefs } from '@/store/prefs';
import type { Language } from '@/types';

const TEXTS: [Language, typeof en.warnings][] = [
  ['en', en.warnings],
  ['hi', hi.warnings],
  ['mr', mr.warnings],
];

let debug: jest.SpyInstance;
beforeEach(async () => {
  debug = jest.spyOn(console, 'debug').mockImplementation(() => undefined);
  await act(() => usePrefs.setState({ language: 'en' }));
});
afterEach(() => debug.mockRestore());

describe('WarningsBanner', () => {
  it('uses the words of the Frontend Guide', () => {
    expect(en.warnings.estimates).toBe('Some values are estimates.');
    expect(en.warnings.llm_parse_failed).toBe('We could not fully understand. Please check the chips.');
  });

  it.each(['crowd_is_estimate', 'delay_is_estimate', 'safety_is_estimate', 'fare_is_estimate'])(
    '%s says some values are estimates',
    async (code) => {
      await render(<WarningsBanner warnings={[code]} />);
      expect(screen.getByText(en.warnings.estimates)).toBeTruthy();
      expect(debug).not.toHaveBeenCalled();
    },
  );

  it.each([
    'live_bus_missing',
    'traffic_unavailable',
    'llm_parse_failed',
    'asr_unavailable',
    'asr_low_confidence',
  ] as const)(
    '%s has its own line',
    async (code) => {
      await render(<WarningsBanner warnings={[code]} />);
      expect(screen.getByText(en.warnings[code])).toBeTruthy();
      expect(screen.queryByText(en.warnings.generic)).toBeNull();
    },
  );

  it('shows one generic line for unknown codes and only logs the codes', async () => {
    await render(<WarningsBanner warnings={['routing_partial', 'brand_new_code', 'crowd_is_estimate']} />);
    expect(screen.getByText(en.warnings.generic)).toBeTruthy();
    expect(screen.getByText(en.warnings.estimates)).toBeTruthy();
    expect(screen.queryByText(/brand_new_code|routing_partial/)).toBeNull();
    expect(debug).toHaveBeenCalledWith(expect.stringContaining('routing_partial, brand_new_code'));
  });

  it('is not there without warnings', async () => {
    await render(<WarningsBanner warnings={[]} />);
    expect(screen.queryByTestId('warnings-banner')).toBeNull();
  });

  it.each(TEXTS)('speaks %s', async (language, words) => {
    await act(() => usePrefs.setState({ language }));
    await render(<WarningsBanner warnings={['crowd_is_estimate', 'traffic_unavailable']} />);
    expect(screen.getByText(words.estimates)).toBeTruthy();
    expect(screen.getByText(words.traffic_unavailable)).toBeTruthy();
  });
});
