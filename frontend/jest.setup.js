// Native modules have no implementation in Jest.
jest.mock('@react-native-async-storage/async-storage', () =>
  require('@react-native-async-storage/async-storage/jest/async-storage-mock'),
);
jest.mock('@react-native-community/netinfo', () =>
  require('@react-native-community/netinfo/jest/netinfo-mock'),
);
jest.mock('expo-secure-store', () => {
  const values = new Map();
  return {
    getItemAsync: jest.fn(async (key) => values.get(key) ?? null),
    setItemAsync: jest.fn(async (key, value) => void values.set(key, value)),
    deleteItemAsync: jest.fn(async (key) => void values.delete(key)),
  };
});
jest.mock('expo-audio', () => ({
  useAudioPlayer: jest.fn(() => ({ play: jest.fn(), seekTo: jest.fn() })),
  useAudioStream: jest.fn(() => ({
    stream: {
      start: jest.fn(),
      stop: jest.fn(),
      startFileRecordingAsync: jest.fn(),
      stopFileRecordingAsync: jest.fn(),
    },
    isStreaming: false,
  })),
  setAudioModeAsync: jest.fn(async () => undefined),
  getRecordingPermissionsAsync: jest.fn(async () => ({ granted: true, status: 'granted' })),
  requestRecordingPermissionsAsync: jest.fn(async () => ({ granted: true, status: 'granted' })),
}));
jest.mock('expo-location', () => ({
  Accuracy: { Balanced: 3 },
  getForegroundPermissionsAsync: jest.fn(async () => ({ granted: false, status: 'denied' })),
  requestForegroundPermissionsAsync: jest.fn(async () => ({ granted: false, status: 'denied' })),
  getCurrentPositionAsync: jest.fn(),
  getLastKnownPositionAsync: jest.fn(),
}));
jest.mock('@expo/vector-icons/MaterialCommunityIcons', () => () => null);
// The phone map is native: plain views stand in, keeping the props so tests can read what was drawn.
jest.mock('react-native-maps', () => {
  const React = require('react');
  const { View } = require('react-native');
  const stand = (name) => {
    const Stand = (props) =>
      React.createElement(View, { testID: props.testID ?? name, ...props }, props.children);
    Stand.displayName = name;
    return Stand;
  };
  return {
    __esModule: true,
    default: stand('MapView'),
    Marker: stand('Marker'),
    Polyline: stand('Polyline'),
    UrlTile: stand('UrlTile'),
  };
});
// Animations do not run in tests. (The library's own mock loads its native start-up code, which fails here.)
jest.mock('react-native-reanimated', () => require('./mocks/reanimated'));
