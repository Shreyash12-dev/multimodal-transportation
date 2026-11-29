// Flat street drawings in the palette: Pune's bus, auto, metro and stops. No gradients, no 3D.
// Decorative only; the text beside a drawing says what it means. Coordinates are in a 240 x 180 box.
import { View } from 'react-native';
import Svg, { Circle, G, Line, Path, Rect } from 'react-native-svg';

import { metroLines, useTheme, type Theme } from '@/theme';

export type IllustrationName = 'compare' | 'timing' | 'voice' | 'search' | 'trips' | 'settings' | 'offline' | 'map';

interface Ink {
  ground: string;
  line: string;
  paper: string;
  green: string;
  onGreen: string;
  yellow: string;
  dark: string;
  red: string;
}

function ink({ colors }: Theme): Ink {
  return {
    ground: colors.sunken,
    line: colors.controlBorder,
    paper: colors.surface,
    green: colors.primary,
    onGreen: colors.onPrimary,
    yellow: colors.accent,
    dark: colors.onAccent,
    red: colors.secondary,
  };
}

const Bus = ({ c, x, y }: { c: Ink; x: number; y: number }) => (
  <G x={x} y={y}>
    <Rect width={96} height={50} rx={8} fill={c.green} />
    {[8, 30, 52].map((wx) => (
      <Rect key={wx} x={wx} y={8} width={18} height={17} rx={2} fill={c.paper} />
    ))}
    <Rect x={76} y={8} width={13} height={32} rx={2} fill={c.paper} />
    <Rect x={8} y={32} width={58} height={5} rx={2} fill={c.yellow} />
    <Circle cx={22} cy={50} r={9} fill={c.dark} stroke={c.line} strokeWidth={2} />
    <Circle cx={74} cy={50} r={9} fill={c.dark} stroke={c.line} strokeWidth={2} />
  </G>
);

const Auto = ({ c, x, y }: { c: Ink; x: number; y: number }) => (
  <G x={x} y={y}>
    <Path d="M8 14 Q12 0 28 0 H44 Q52 0 54 8 L62 28 V42 H4 V28 Z" fill={c.yellow} />
    <Path d="M16 14 Q18 7 26 7 H30 V26 H14 Z" fill={c.paper} />
    <Path d="M36 7 H44 Q47 7 48 11 L54 26 H36 Z" fill={c.paper} />
    <Rect x={4} y={34} width={58} height={8} fill={c.green} />
    <Circle cx={16} cy={43} r={8} fill={c.dark} stroke={c.line} strokeWidth={2} />
    <Circle cx={52} cy={43} r={8} fill={c.dark} stroke={c.line} strokeWidth={2} />
  </G>
);

const Metro = ({ c, y }: { c: Ink; y: number }) => (
  <G y={y}>
    {[30, 120, 210].map((px) => (
      <Rect key={px} x={px - 4} y={34} width={8} height={44} fill={c.line} />
    ))}
    <Rect x={0} y={30} width={240} height={8} fill={c.line} />
    <Rect x={52} y={4} width={120} height={26} rx={8} fill={metroLines.purple.bg} />
    {[62, 86, 110, 134].map((wx) => (
      <Rect key={wx} x={wx} y={10} width={16} height={10} rx={2} fill={metroLines.purple.fg} />
    ))}
  </G>
);

const Pin = ({ c, x, y, fill }: { c: Ink; x: number; y: number; fill: string }) => (
  <G x={x} y={y}>
    <Path d="M14 0 C6 0 0 6 0 14 C0 24 14 38 14 38 C14 38 28 24 28 14 C28 6 22 0 14 0 Z" fill={fill} />
    <Circle cx={14} cy={14} r={5} fill={c.paper} />
  </G>
);

const Road = ({ c }: { c: Ink }) => (
  <G>
    <Rect x={0} y={146} width={240} height={22} rx={8} fill={c.ground} />
    <Line x1={14} y1={157} x2={226} y2={157} stroke={c.line} strokeWidth={2} strokeDasharray="10 10" />
  </G>
);

function Scene({ name, c }: { name: IllustrationName; c: Ink }) {
  switch (name) {
    case 'compare':
      return (
        <>
          <Metro c={c} y={8} />
          <Bus c={c} x={24} y={92} />
          <Auto c={c} x={150} y={102} />
          <Road c={c} />
        </>
      );
    case 'timing':
      return (
        <>
          <Circle cx={168} cy={58} r={44} fill={c.paper} stroke={c.green} strokeWidth={6} />
          <Path d="M168 30 V58 L190 70" stroke={c.red} strokeWidth={6} strokeLinecap="round" fill="none" />
          <Rect x={34} y={64} width={7} height={86} fill={c.line} />
          <Rect x={18} y={40} width={40} height={30} rx={8} fill={c.yellow} />
          <Rect x={26} y={48} width={24} height={5} rx={2} fill={c.dark} />
          <Rect x={26} y={58} width={16} height={5} rx={2} fill={c.dark} />
          <Bus c={c} x={72} y={92} />
          <Road c={c} />
        </>
      );
    case 'voice':
      return (
        <>
          <Path d="M20 20 H140 Q152 20 152 32 V76 Q152 88 140 88 H62 L40 108 V88 H20 Q8 88 8 76 V32 Q8 20 20 20 Z" fill={c.green} />
          {[34, 50, 66, 82, 98, 114].map((bx, i) => {
            const h = [14, 30, 44, 24, 36, 18][i]!;
            return <Rect key={bx} x={bx} y={54 - h / 2} width={8} height={h} rx={4} fill={c.onGreen} />;
          })}
          <Path d="M120 70 H212 Q224 70 224 82 V120 Q224 132 212 132 H202 V150 L180 132 H120 Q108 132 108 120 V82 Q108 70 120 70 Z" fill={c.yellow} />
          {[90, 104, 118].map((ly, i) => (
            <Rect key={ly} x={124} y={ly - 6} width={[84, 66, 76][i]} height={6} rx={3} fill={c.dark} />
          ))}
        </>
      );
    case 'search':
      return (
        <>
          <Path d="M20 140 C60 90 90 160 130 110 S200 90 220 60" stroke={c.line} strokeWidth={4} strokeDasharray="8 8" fill="none" />
          <Circle cx={102} cy={72} r={44} fill={c.paper} stroke={c.green} strokeWidth={8} />
          <Line x1={134} y1={106} x2={168} y2={142} stroke={c.green} strokeWidth={12} strokeLinecap="round" />
          <Pin c={c} x={88} y={50} fill={c.red} />
        </>
      );
    case 'trips':
      return (
        <>
          <Path d="M34 44 H206 V78 A14 14 0 0 0 206 106 V140 H34 V106 A14 14 0 0 0 34 78 Z" fill={c.paper} stroke={c.line} strokeWidth={2} />
          <Rect x={52} y={58} width={78} height={10} rx={4} fill={c.green} />
          <Rect x={52} y={78} width={52} height={6} rx={3} fill={c.line} />
          <Line x1={150} y1={52} x2={150} y2={132} stroke={c.line} strokeWidth={2} strokeDasharray="6 6" />
          <Auto c={c} x={58} y={86} />
          <Rect x={166} y={66} width={26} height={52} rx={4} fill={c.yellow} />
        </>
      );
    case 'settings':
      return (
        <>
          {[
            [48, 150],
            [92, 90],
            [136, 120],
          ].map(([ly, knob]) => (
            <G key={ly}>
              <Rect x={30} y={ly! - 4} width={180} height={8} rx={4} fill={c.ground} />
              <Rect x={30} y={ly! - 4} width={knob! - 30} height={8} rx={4} fill={c.green} />
              <Circle cx={knob} cy={ly} r={14} fill={c.yellow} stroke={c.dark} strokeWidth={2} />
            </G>
          ))}
        </>
      );
    case 'offline':
      return (
        <>
          <Bus c={c} x={62} y={80} />
          <Road c={c} />
          <Path d="M92 44 Q118 20 144 44 M104 58 Q118 46 132 58" stroke={c.line} strokeWidth={6} strokeLinecap="round" fill="none" />
          <Line x1={86} y1={22} x2={152} y2={66} stroke={c.red} strokeWidth={6} strokeLinecap="round" />
        </>
      );
    case 'map':
      return (
        <>
          <Rect x={24} y={24} width={192} height={132} rx={14} fill={c.paper} stroke={c.line} strokeWidth={2} />
          <Path d="M24 112 C80 96 110 140 216 92" stroke={c.ground} strokeWidth={14} fill="none" />
          <Path d="M58 128 C70 70 150 118 172 62" stroke={c.green} strokeWidth={5} strokeDasharray="2 9" strokeLinecap="round" fill="none" />
          <Circle cx={58} cy={128} r={9} fill={c.yellow} stroke={c.dark} strokeWidth={2} />
          <Pin c={c} x={158} y={28} fill={c.red} />
        </>
      );
  }
}

export function Illustration({ name, width }: { name: IllustrationName; width: number }) {
  const theme = useTheme();
  return (
    // Hidden from screen readers here: on web the SVG element does not take these props.
    <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" aria-hidden>
      <Svg width={width} height={(width * 180) / 240} viewBox="0 0 240 180">
        <Scene name={name} c={ink(theme)} />
      </Svg>
    </View>
  );
}
