// `npm run build:demo`: the public web demo into dist/, as GitHub Pages serves it (sample answers only, no
// backend, under /multimodal-transportation/). The same command runs in .github/workflows/pages.yml.
const { spawnSync } = require('node:child_process');
const { copyFileSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');

const root = join(__dirname, '..');
const result = spawnSync(
  process.execPath,
  [require.resolve('expo/bin/cli'), 'export', '--platform', 'web', '--output-dir', 'dist', '--clear'],
  {
    cwd: root,
    stdio: 'inherit',
    env: {
      ...process.env,
      WEB_DEMO: 'true',
      USE_MOCKS: 'true',
      WEB_BASE_URL: process.env.WEB_BASE_URL ?? '/multimodal-transportation',
      // Nothing of a developer's frontend/.env goes into a public build.
      API_BASE_URL: '',
      MAP_STYLE_URL: '',
      SENTRY_DSN: '',
      GRIEVANCE_CONTACT: '',
    },
  },
);
if (result.status !== 0) process.exit(result.status ?? 1);

const dist = join(root, 'dist');
// Pages has no file for a client-side route such as /route/j_pune_001: it serves 404.html, which is the app,
// and the router reads the address.
copyFileSync(join(dist, 'index.html'), join(dist, '404.html'));
// _expo/ must be served as it is.
writeFileSync(join(dist, '.nojekyll'), '');
console.log('web demo built into dist/ (npm run serve:demo)');
