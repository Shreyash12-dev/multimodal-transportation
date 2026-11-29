// Required by the OpenStreetMap licence wherever its map is shown (CLAUDE.md rule 13).
import { View } from 'react-native';

import { AppText } from '@/components/ui';
import { spacing } from '@/theme';

export function MapAttribution() {
  return (
    <View
      pointerEvents="none"
      style={{
        position: 'absolute',
        right: 0,
        bottom: 0,
        zIndex: 1000,
        backgroundColor: 'rgba(255, 255, 255, 0.85)',
        paddingHorizontal: spacing.xs,
      }}
    >
      <AppText variant="small" color="#1A1A1A">
        © OpenStreetMap contributors
      </AppText>
    </View>
  );
}
