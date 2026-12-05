// https://docs.expo.dev/guides/customizing-metro/
const { getDefaultConfig } = require('expo/metro-config');

const config = getDefaultConfig(__dirname);

// The web bundle has the app config (app.config.ts, `extra`) compiled into it, and Metro's transform cache does
// not notice when the environment behind it changes: after `npm run mock`, `npm start` kept answering from the
// mocks in the browser. A cache key per set of values keeps the builds apart.
const APP_ENV = [
  'API_BASE_URL',
  'MAP_STYLE_URL',
  'SENTRY_DSN',
  'USE_MOCKS',
  'GRIEVANCE_CONTACT',
  'WEB_DEMO',
  'WEB_BASE_URL',
];
config.cacheVersion = [config.cacheVersion ?? '', ...APP_ENV.map((name) => `${name}=${process.env[name] ?? ''}`)].join(
  '|',
);

module.exports = config;
