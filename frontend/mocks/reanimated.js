// Jest stand-in for react-native-reanimated: components render at once, values are already final.
const { Pressable, ScrollView, Text, View } = require('react-native');

/** FadeIn.duration(200).delay(10) and friends. */
const builder = () => {
  const chain = new Proxy({}, { get: () => () => chain });
  return chain;
};

const createAnimatedComponent = (component) => component;

module.exports = {
  __esModule: true,
  default: { View, Text, ScrollView, Pressable, createAnimatedComponent },
  createAnimatedComponent,
  useSharedValue: (value) => ({ value }),
  useAnimatedStyle: (style) => style(),
  useReducedMotion: () => false,
  withTiming: (value) => value,
  withRepeat: (value) => value,
  cancelAnimation: () => undefined,
  FadeIn: builder(),
  FadeInDown: builder(),
  FadeInRight: builder(),
  FadeOut: builder(),
  SlideInDown: builder(),
};
