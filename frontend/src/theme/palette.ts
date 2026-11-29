// "Pune Street": the only colours of the app. Rail green, auto yellow and laterite on warm paper.
// Add nothing here without a design decision; screens take colours from useTheme(), never from literals.

export interface Pair {
  /** Fill. */
  bg: string;
  /** Text and icons on that fill (4.5:1 or better). */
  fg: string;
}

export interface Colors {
  background: string;
  /** Cards, sheets, inputs. */
  surface: string;
  /** Tracks and quiet fills inside a card. */
  sunken: string;
  /** Card edges and dividers (decorative). */
  border: string;
  /** Edges that identify a control (3:1 or better). */
  controlBorder: string;
  text: string;
  textMuted: string;
  /** Rail green: navigation, selection, secondary actions. */
  primary: string;
  onPrimary: string;
  /** Auto yellow: the one main action of a screen, and highlights. Never text on the background. */
  accent: string;
  onAccent: string;
  /** Laterite: illustration and highlight fills. As text only in light mode, on surface. */
  secondary: string;
  onSecondary: string;
  danger: string;
  onDanger: string;
  scrim: string;
  shadow: string;
  /** The hero header of the Plan hub. */
  hero: Pair & { muted: string };
}

export type BadgeTone = 'low' | 'medium' | 'high' | 'estimate';

/** Semantic badges: always shown with an icon and text. */
export type Badges = Record<BadgeTone, Pair>;

const lightBadges: Badges = {
  low: { bg: '#E3F1E7', fg: '#1E5B34' },
  medium: { bg: '#FBEFD6', fg: '#7A4B00' },
  high: { bg: '#F8E1DE', fg: '#8C1D18' },
  estimate: { bg: '#ECEAE4', fg: '#4A4740' },
};

const darkBadges: Badges = {
  low: { bg: '#1D3426', fg: '#A8DCB9' },
  medium: { bg: '#3A2C0E', fg: '#F2CD84' },
  high: { bg: '#42201D', fg: '#F4B4AE' },
  estimate: { bg: '#2C302C', fg: '#D3CEC2' },
};

const light: Colors = {
  background: '#F6F3EC',
  surface: '#FFFDF8',
  sunken: lightBadges.estimate.bg,
  border: '#E3DED3',
  controlBorder: '#6B665E',
  text: '#1C1B19',
  textMuted: '#6B665E',
  primary: '#1F5C4A',
  onPrimary: '#FFFFFF',
  accent: '#F2B705',
  onAccent: '#1C1B19',
  secondary: '#B5532F',
  onSecondary: '#FFFDF8',
  danger: lightBadges.high.fg,
  onDanger: '#FFFDF8',
  scrim: 'rgba(28, 27, 25, 0.5)',
  shadow: '#1C1B19',
  hero: { bg: '#1F5C4A', fg: '#FFFFFF', muted: lightBadges.low.bg },
};

const dark: Colors = {
  background: '#121412',
  surface: '#1B1E1B',
  sunken: '#2C302C',
  border: '#2C302C',
  controlBorder: '#A8A398',
  text: '#EDE9E0',
  textMuted: '#A8A398',
  primary: '#5FB596',
  onPrimary: '#121412',
  accent: '#F5C542',
  onAccent: '#1C1B19',
  // No dark laterite was specified: the same one, for fills only.
  secondary: '#B5532F',
  onSecondary: '#FFFDF8',
  danger: darkBadges.high.fg,
  onDanger: '#121412',
  scrim: 'rgba(0, 0, 0, 0.65)',
  shadow: '#000000',
  // A large light-green block would glare at night: the hero is a surface card.
  hero: { bg: '#1B1E1B', fg: '#EDE9E0', muted: '#A8A398' },
};

export const palettes = { light, dark };
export const badges = { light: lightBadges, dark: darkBadges };

/** The real Pune Metro line colours (Wikipedia, Module:Adjacent_stations/Pune_Metro). Same in both modes. */
export const metroLines: Record<'purple' | 'aqua', Pair> = {
  purple: { bg: '#903373', fg: '#FFFFFF' },
  aqua: { bg: '#007CB0', fg: '#FFFFFF' },
};
