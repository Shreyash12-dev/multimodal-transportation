// The sample trips of the public web demo (WEB_DEMO). Their answers are recorded in mocks/samples/ by
// tests/web_demo_samples.py; the sentences here ask for exactly those trips.
import { CITY_EXAMPLES, DEMO_SENTENCE } from '@/i18n/content';
import type { City, Language } from '@/types';
import { DEMO_NOW } from '@/utils/time';

/** The "now" each city's answers were recorded for. */
export const SAMPLE_NOW: Record<City, string> = {
  pune: DEMO_NOW,
  mumbai: '2026-11-25T08:00:00+05:30',
  nashik: '2026-11-25T08:00:00+05:30',
};

export interface SampleTrip {
  id: string;
  city: City;
  language: Language;
  text: string;
}

const pune = (language: Language) => CITY_EXAMPLES.pune.find((e) => e.language === language)!.text;

export const SAMPLE_TRIPS: SampleTrip[] = [
  { id: 'pune-en', city: 'pune', language: 'en', text: DEMO_SENTENCE },
  { id: 'pune-hi', city: 'pune', language: 'hi', text: pune('hi') },
  { id: 'pune-mr', city: 'pune', language: 'mr', text: pune('mr') },
  { id: 'mumbai', city: 'mumbai', language: 'en', text: CITY_EXAMPLES.mumbai[0]!.text },
  {
    id: 'nashik',
    city: 'nashik',
    language: 'en',
    text: 'I need to reach Nashik Road station from CBS by 10 AM, under Rs 50',
  },
];
