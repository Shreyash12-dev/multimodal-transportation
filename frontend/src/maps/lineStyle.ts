// Colours of the route lines. Map tiles are light in both modes, so these come from the light palette.
import { metroLine } from '@/components/ui';
import { metroLines, palettes } from '@/theme';
import type { RouteLine } from '@/utils/route_geometry';

export const MAP_COLORS = palettes.light;

export function lineStyle({ mode, routeId }: Pick<RouteLine, 'mode' | 'routeId'>) {
  const c = MAP_COLORS;
  const line = mode === 'metro' ? metroLine(routeId) : null;
  const color = line
    ? metroLines[line].bg
    : mode === 'walk'
      ? c.textMuted
      : mode === 'train'
        ? c.secondary
        : mode === 'auto' || mode === 'cab'
          ? c.accent
          : c.primary;
  return {
    color,
    /** The edge that keeps the line visible: dark under auto yellow. A walk is dashed and has none. */
    casing: mode === 'walk' ? null : mode === 'auto' || mode === 'cab' ? c.text : c.surface,
    dashed: mode === 'walk',
  };
}
