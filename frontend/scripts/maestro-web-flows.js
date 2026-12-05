// Web copies of the Maestro flows (frontend/README.md "End-to-end flows"): the phone flows name the Expo Go app,
// the web driver needs a url instead. Writes to e2e-web/ (not committed); nothing else in a flow changes.
const { mkdirSync, readdirSync, readFileSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');

const url = process.argv[2] ?? 'http://localhost:8082';
const from = join(__dirname, '..', 'e2e');
const to = join(__dirname, '..', 'e2e-web');
mkdirSync(to, { recursive: true });
for (const name of readdirSync(from).filter((f) => f.endsWith('.yaml'))) {
  const flow = readFileSync(join(from, name), 'utf8').replace(/^appId: .*$/m, `url: ${url}`);
  writeFileSync(join(to, name), flow);
}
console.log(`maestro test --screen-size 800x2000 -e APP_URL=${url} e2e-web/full_demo.yaml`);
