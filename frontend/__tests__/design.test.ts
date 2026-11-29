// The design system (CLAUDE.md "Design rules"): the Pune Street tokens, their contrast, touch sizes, and
// no colour or size written outside src/theme.
import { readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';

import { metroLine } from '@/components/ui/Badge';
import { badges, fontFamily, FONT_FILES, metroLines, palettes, radius, size, type, type Pair } from '@/theme';

const SRC = path.resolve(__dirname, '../src');

const luminance = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
};
const ratio = (a: string, b: string) => {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high! + 0.05) / (low! + 0.05);
};
/** The pairs that fall short, so a failure names them. */
const short = (pairs: [string, string, string][], minimum: number) =>
  pairs.filter(([, fg, bg]) => ratio(fg, bg) < minimum).map(([name, fg, bg]) => `${name} ${ratio(fg, bg).toFixed(2)}`);

describe('Pune Street tokens', () => {
  it('are the specified light and dark colours', () => {
    expect(palettes.light).toMatchObject({
      background: '#F6F3EC',
      surface: '#FFFDF8',
      border: '#E3DED3',
      text: '#1C1B19',
      textMuted: '#6B665E',
      primary: '#1F5C4A',
      onPrimary: '#FFFFFF',
      accent: '#F2B705',
      onAccent: '#1C1B19',
      secondary: '#B5532F',
    });
    expect(palettes.dark).toMatchObject({
      background: '#121412',
      surface: '#1B1E1B',
      border: '#2C302C',
      text: '#EDE9E0',
      textMuted: '#A8A398',
      primary: '#5FB596',
      accent: '#F5C542',
    });
    expect(badges.light).toEqual({
      low: { bg: '#E3F1E7', fg: '#1E5B34' },
      medium: { bg: '#FBEFD6', fg: '#7A4B00' },
      high: { bg: '#F8E1DE', fg: '#8C1D18' },
      estimate: { bg: '#ECEAE4', fg: '#4A4740' },
    });
  });

  it('keep the shape rules: 8 for controls, 14-16 for cards, nothing pill-shaped', () => {
    expect(radius.control).toBe(8);
    expect([radius.card, radius.sheet]).toEqual([14, 16]);
    expect(Math.max(...Object.values(radius))).toBeLessThanOrEqual(16);
  });

  it('give every touch target at least 44', () => {
    expect(Math.min(size.touch, size.chip, size.button, size.choice, size.mic, size.otpBox)).toBeGreaterThanOrEqual(44);
  });

  it('use Mukta in 400, 500 and 600 only, with room for Devanagari marks', () => {
    expect(Object.keys(FONT_FILES)).toEqual(['Mukta_400Regular', 'Mukta_500Medium', 'Mukta_600SemiBold']);
    expect(Object.values(fontFamily).sort()).toEqual(Object.keys(FONT_FILES).sort());
    for (const { fontSize, lineHeight } of Object.values(type)) {
      expect(lineHeight / fontSize).toBeGreaterThanOrEqual(1.5);
    }
  });
});

describe('metro lines', () => {
  it('colour the real Pune lines by route id, and nothing else', () => {
    expect([metroLine('PUN:PL'), metroLine('PUN:AL')]).toEqual(['purple', 'aqua']);
    expect([metroLine('PUN:125'), metroLine('MUM:PL'), metroLine(null)]).toEqual([null, null, null]);
    expect([metroLines.purple.bg, metroLines.aqua.bg]).toEqual(['#903373', '#007CB0']);
  });
});

describe.each(['light', 'dark'] as const)('contrast, %s (WCAG AA)', (mode) => {
  const c = palettes[mode];
  const b = badges[mode];

  it('text reaches 4.5:1 on every fill it is used on', () => {
    const pairs: [string, string, string][] = [
      ['text/background', c.text, c.background],
      ['text/surface', c.text, c.surface],
      ['text/sunken', c.text, c.sunken],
      ['muted/background', c.textMuted, c.background],
      ['muted/surface', c.textMuted, c.surface],
      ['muted/sunken', c.textMuted, c.sunken],
      ['primary/background', c.primary, c.background],
      ['primary/surface', c.primary, c.surface],
      ['onPrimary/primary', c.onPrimary, c.primary],
      ['onAccent/accent', c.onAccent, c.accent],
      ['onSecondary/secondary', c.onSecondary, c.secondary],
      ['danger/background', c.danger, c.background],
      ['danger/surface', c.danger, c.surface],
      ['onDanger/danger', c.onDanger, c.danger],
      ['hero', c.hero.fg, c.hero.bg],
      ['hero muted', c.hero.muted, c.hero.bg],
      ...Object.entries({ ...b, ...metroLines }).map(
        ([name, pair]: [string, Pair]): [string, string, string] => [name, pair.fg, pair.bg],
      ),
    ];
    expect(short(pairs, 4.5)).toEqual([]);
  });

  it('control edges and selection reach 3:1', () => {
    expect(
      short(
        [
          ['controlBorder/surface', c.controlBorder, c.surface],
          ['controlBorder/background', c.controlBorder, c.background],
          ['primary/surface', c.primary, c.surface],
          // laterite is used for icons and drawings
          ['secondary/surface', c.secondary, c.surface],
        ],
        3,
      ),
    ).toEqual([]);
  });
});

describe('design rules', () => {
  const files = (dir: string): string[] =>
    readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) return files(full);
      return /\.tsx?$/.test(entry.name) ? [full] : [];
    });
  const relative = (file: string) => path.relative(SRC, file).replace(/\\/g, '/');
  const checked = files(SRC).filter((f) => !/^(theme|types)\//.test(relative(f)));

  /** Lines of code (comments left out) that match. */
  const offences = (list: string[], pattern: RegExp) =>
    list.flatMap((file) =>
      readFileSync(file, 'utf8')
        .split('\n')
        .map((line, i) => ({ line: line.replace(/\/\/.*$/, ''), at: `${relative(file)}:${i + 1}` }))
        .filter(({ line }) => !/^\s*(\*|\/\*)/.test(line) && pattern.test(line))
        .map(({ line, at }) => `${at} ${line.trim()}`),
    );

  const COLOUR = /#[0-9a-fA-F]{3,8}\b|\b(rgba?|hsla?)\(|[Cc]olor[=:]\s*["'{]*['"](white|black|red|green|blue|gray|grey|yellow)['"]/;
  const STYLE_SIZE =
    /\b(fontSize|lineHeight|letterSpacing|borderRadius|border\w*Radius|borderWidth|border\w*Width|padding\w*|margin\w*|gap|rowGap|columnGap|width|height|minWidth|minHeight|maxWidth|maxHeight)\s*:\s*-?(?![01]\b)\d+(?![\d%])/;
  const PROP_SIZE = /\b(size|width|height)=\{\d+\}/;

  it('would catch a literal colour or size', () => {
    for (const bad of ["color: '#fff'", "backgroundColor: 'rgba(0, 0, 0, 0.5)'", "color=\"white\""]) {
      expect([bad, COLOUR.test(bad)]).toEqual([bad, true]);
    }
    for (const bad of ['padding: 16', 'borderRadius: 8,', 'marginTop: -24', 'fontSize: 14']) {
      expect([bad, STYLE_SIZE.test(bad)]).toEqual([bad, true]);
    }
    expect(PROP_SIZE.test('<Icon size={24} />')).toBe(true);
    for (const fine of ['flex: 1', 'top: 0,', "maxHeight: '88%'", 'padding: spacing.lg', 'gap: spacing.sm']) {
      expect([fine, STYLE_SIZE.test(fine) || COLOUR.test(fine)]).toEqual([fine, false]);
    }
  });

  it('has no colour written outside src/theme', () => {
    expect(offences(checked, COLOUR)).toEqual([]);
  });

  it('has no size written outside src/theme', () => {
    // Drawing geometry in Illustration.tsx is not layout. 0 and 1 are allowed (flex: 1, top: 0).
    const layout = checked.filter((f) => !relative(f).endsWith('ui/Illustration.tsx'));
    expect([...offences(layout, STYLE_SIZE), ...offences(layout, PROP_SIZE)]).toEqual([]);
  });
});
