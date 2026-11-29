// Required by the OpenStreetMap licence wherever its map is shown (CLAUDE.md rule 13).
import { View } from 'react-native';

import { AppText } from '@/components/ui';
import { palettes, spacing } from '@/theme';

// Map tiles are light in both modes, so the label is too.
const { surface, text } = palettes.light;

export function MapAttribution() {
  return (
    <View
      pointerEvents="none"
      style={{
        position: 'absolute',
        right: 0,
        bottom: 0,
        zIndex: 1000,
        backgroundColor: surface,
        paddingHorizontal: spacing.xs,
      }}
    >
      <AppText variant="caption" color={text}>
        © OpenStreetMap contributors
      </AppText>
    </View>
  );
}
