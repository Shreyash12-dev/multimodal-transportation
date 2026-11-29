// Every size in the app. Screens use these names, never numbers.

export const spacing = { none: 0, xxs: 2, xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 } as const;

/** 8 for controls, 14-16 for cards and sheets. Nothing is a pill. */
export const radius = { bar: 2, control: 8, card: 14, sheet: 16 } as const;

export const border = { thin: 1, strong: 1.5, focus: 2, rail: 4 } as const;

export const size = {
  /** Smallest height and width of anything that can be touched (the rule is 44 or more). */
  touch: 48,
  chip: 44,
  button: 52,
  /** Tall choices such as the language buttons. */
  choice: 84,
  iconSm: 18,
  iconMd: 22,
  iconLg: 28,
  iconXl: 40,
  dot: 8,
  dotActive: 24,
  progress: 6,
  mic: 112,
  waveHeight: 48,
  waveBar: 4,
  otpBox: 56,
  stepperValue: 84,
  illustration: 220,
  illustrationSm: 148,
  /** Room for the icon and a label at its largest (fontScale.compact). */
  tabBar: 74,
  map: 320,
  /** The ticket's QR code, and the light margin a scanner needs around it. */
  qr: 208,
  qrQuiet: 12,
  /** The four large crowd answers of the feedback tap. */
  tile: 104,
  contentMax: 640,
  /** How far the first card overlaps the hero header. */
  heroOverlap: 40,
} as const;

/** The route map: line widths, the dashes of a walk, and the radius of stop and end points. */
export const mapLine = {
  width: 5,
  casing: 9,
  dash: [2, 10],
  stop: 4,
  end: 9,
  ring: 3,
  /** Share of the route's span left free around it. */
  padding: 0.35,
  /** Smallest span shown, in degrees (about 500 m). */
  minSpan: 0.005,
} as const;

/** The "DEMO TICKET" text laid over every ticket: thin enough that the QR code under it still scans. */
export const watermark = { angle: '-28deg', opacity: 0.22, rows: 3 } as const;

/** One shadow level, for what floats: sheets, toasts and the card on the hero. */
export const elevation = {
  raised: { shadowOpacity: 0.12, shadowRadius: 12, offsetY: 4, android: 3 },
} as const;

export const motion = {
  fast: 120,
  base: 200,
  slow: 320,
  pulse: 900,
  pressScale: 0.97,
  toast: 3200,
} as const;

/**
 * Type scale for Mukta, whose Devanagari marks reach high and low: line heights are at least 1.5 times the
 * size so nothing is clipped.
 */
export const type = {
  display: { fontSize: 32, lineHeight: 48 },
  title: { fontSize: 26, lineHeight: 40 },
  heading: { fontSize: 20, lineHeight: 32 },
  body: { fontSize: 17, lineHeight: 27 },
  small: { fontSize: 15, lineHeight: 24 },
  caption: { fontSize: 13, lineHeight: 21 },
} as const;

export type TextVariant = keyof typeof type;

/** How far the system's large-text setting may enlarge text before layouts stop growing. */
export const fontScale = { display: 1.5, text: 2, compact: 1.3 } as const;
