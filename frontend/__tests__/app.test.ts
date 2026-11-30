// Translations, the first-run order, voice WAV, permissions and stores (design tokens: design.test.ts).
import { readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';

import { setTransport } from '@/api/client';
import en from '@/i18n/en.json';
import hi from '@/i18n/hi.json';
import mr from '@/i18n/mr.json';
import { openClarification, usePlan } from '@/store/plan';
import { usePrefs } from '@/store/prefs';
import { signOut } from '@/store/signOut';
import { useSession } from '@/store/session';
import type { FinalResponse } from '@/types';
import { entryRoute } from '@/utils/entry';
import { cityOf, FALLBACK_ORIGIN } from '@/utils/geo';
import { downsample, encodeWav, level } from '@/utils/wav';
import { mockTransport } from '@mocks/handlers';

type Tree = { [key: string]: string | Tree };
const flatten = (tree: Tree, prefix = ''): Record<string, string> =>
  Object.entries(tree).reduce<Record<string, string>>(
    (all, [key, value]) =>
      typeof value === 'string'
        ? { ...all, [prefix + key]: value }
        : { ...all, ...flatten(value, `${prefix}${key}.`) },
    {},
  );

/** The app's source files whose name matches. */
const sources = (name: RegExp, dir = path.resolve(__dirname, '../src')): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return sources(name, full);
    return name.test(entry.name) ? [full] : [];
  });

describe('translations', () => {
  const english = flatten(en);
  const holes = (text: string) => (text.match(/\{\{\w+\}\}/g) ?? []).sort();

  it.each([
    ['hi', flatten(hi)],
    ['mr', flatten(mr)],
  ])('%s has every English key with the same placeholders, in Devanagari', (_, other) => {
    expect(Object.keys(other).sort()).toEqual(Object.keys(english).sort());
    for (const [key, text] of Object.entries(other)) {
      expect([key, holes(text)]).toEqual([key, holes(english[key]!)]);
      // The data credit for Open-Meteo is mostly names and a licence code, but its first words are translated.
      expect([key, /[ऀ-ॿ]|\{\{/.test(text)]).toEqual([key, true]);
    }
  });

  it('has every key the code asks for', () => {
    const code = sources(/\.tsx?$/).map((f) => readFileSync(f, 'utf8'));
    const sections = Object.keys(en).join('|');
    // t('a.b'), and 'a.b' chosen first and passed to t() later
    const literal = new RegExp(`'((?:${sections})(?:\\.[A-Za-z0-9_]+)+)'`, 'g');
    const used = new Set(code.flatMap((text) => [...text.matchAll(literal)].map((m) => m[1]!)));
    expect(used.size).toBeGreaterThan(150);
    // 'voice.wav' is the uploaded file's name, not a key
    expect([...used].filter((key) => !(key in english) && key !== 'voice.wav')).toEqual([]);
    // t(`feedback.crowd.${value}`) and the like: the part before the value must exist
    const template = new RegExp(`\`((?:${sections})(?:\\.[A-Za-z0-9_]+)*)\\.\\$\\{`, 'g');
    const prefixes = new Set(code.flatMap((text) => [...text.matchAll(template)].map((m) => m[1]!)));
    expect(prefixes.size).toBeGreaterThan(10);
    const known = Object.keys(english);
    expect([...prefixes].filter((p) => !known.some((key) => key.startsWith(`${p}.`)))).toEqual([]);
  });

  it('writes no text in a screen that bypasses the language files', () => {
    // Words between JSX tags, or typed into a text prop.
    const bare = />\s*[A-Z][a-z]+(?: [a-z]+)+[.?!]?\s*<\/|\b(?:label|title|message|placeholder|subtitle)="[A-Za-z]/;
    expect(bare.test('<AppText>Delete my data</AppText>')).toBe(true);
    expect(bare.test('<Button label="Delete" />')).toBe(true);
    const offences = sources(/\.tsx$/).flatMap((file) =>
      readFileSync(file, 'utf8')
        .split('\n')
        .filter((line) => bare.test(line))
        .map((line) => `${path.basename(file)} ${line.trim()}`),
    );
    expect(offences).toEqual([]);
  });
});

describe('first-run order', () => {
  const state = { consentAt: 'x', languageChosen: true, userId: 'u_1', setupUserId: 'u_1' };
  it('walks S01 -> S02 -> S03 -> S04 -> plan', () => {
    expect(entryRoute({ ...state, consentAt: null })).toBe('/onboarding');
    expect(entryRoute({ ...state, languageChosen: false })).toBe('/language');
    expect(entryRoute({ ...state, userId: null })).toBe('/login');
    expect(entryRoute({ ...state, setupUserId: 'u_other' })).toBe('/setup');
    expect(entryRoute(state)).toBe('/plan');
  });
});

describe('service area', () => {
  it('knows the three cities', () => {
    expect(cityOf(FALLBACK_ORIGIN)).toBe('pune');
    expect(cityOf({ lat: 19.076, lon: 72.8777 })).toBe('mumbai');
    expect(cityOf({ lat: 19.9975, lon: 73.7898 })).toBe('nashik');
    expect(cityOf({ lat: 28.61, lon: 77.2 })).toBeNull();
  });
});

describe('voice WAV', () => {
  it('writes a 16 kHz mono 16-bit RIFF file', () => {
    const view = new DataView(encodeWav(new Float32Array([0, 1, -1, 0.5]), 16000));
    const text = (at: number, n: number) =>
      String.fromCharCode(...Array.from({ length: n }, (_, i) => view.getUint8(at + i)));
    expect([text(0, 4), text(8, 4), text(36, 4)]).toEqual(['RIFF', 'WAVE', 'data']);
    expect([view.getUint16(22, true), view.getUint32(24, true), view.getUint16(34, true)]).toEqual([
      1, 16000, 16,
    ]);
    expect(view.getUint32(40, true)).toBe(8);
    expect([view.getInt16(46, true), view.getInt16(48, true)]).toEqual([32767, -32768]);
  });
  it('downsamples and measures loudness', () => {
    expect(downsample(new Float32Array(48000), 48000, 16000)).toHaveLength(16000);
    expect(level([])).toBe(0);
    expect(level([1, -1])).toBe(1);
  });
});

describe('stores', () => {
  it('remembers recent places without repeats', () => {
    const a = { name: 'A', lat: 18.5, lon: 73.8 };
    const b = { name: 'B', lat: 18.52, lon: 73.85 };
    usePlan.getState().pickPlace('origin', a);
    usePlan.getState().pickPlace('destination', b);
    usePlan.getState().pickPlace('destination', a);
    expect(usePlan.getState().recentPlaces).toEqual([a, b]);
  });

  it('keeps an open question only while the answer is clarify', () => {
    const response = { status: 'clarify', request_id: 'r_q', clarification_question: '?' } as FinalResponse;
    usePlan.getState().answered(response);
    expect(openClarification(usePlan.getState())?.request_id).toBe('r_q');
    usePlan.getState().dismissClarify();
    expect(openClarification(usePlan.getState())).toBeNull();
  });

  it('keeps the last routes through a later question or error', () => {
    const ok = { status: 'ok', request_id: 'r_ok' } as FinalResponse;
    usePlan.getState().answered(ok);
    usePlan.getState().answered({ status: 'error', request_id: 'r_err' } as FinalResponse);
    expect(usePlan.getState().lastResults).toBe(ok);
    expect(usePlan.getState().lastResponse?.request_id).toBe('r_err');
  });

  it('applies saved preferences but keeps the language chosen on the phone', () => {
    usePrefs.getState().setLanguage('mr');
    usePrefs.getState().applyServer({
      weights: { time: 1, cost: 0, safety: 0, crowd: 0, walk: 0, on_time: 0 },
      max_walk_m: 400,
      language: 'en',
    });
    expect(usePrefs.getState()).toMatchObject({ language: 'mr', maxWalkM: 400 });
  });

  it('forgets the user on log out', async () => {
    setTransport(mockTransport(0)); // log out tells the server
    useSession.setState({ session: { accessToken: 'a', refreshToken: 'b', userId: 'u', demo: true } });
    usePlan.getState().pickPlace('destination', { name: 'Home', lat: 18.5, lon: 73.8 });
    await signOut();
    expect(useSession.getState().session).toBeNull();
    expect(usePlan.getState()).toMatchObject({ destination: null, recentPlaces: [], lastResults: null });
    expect(usePrefs.getState().maxWalkM).toBe(800);
  });
});
