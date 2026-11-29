// `npm run fixtures`: copy the backend's API fixtures (tests/fixtures) into mocks/fixtures. The mock handlers
// and the contract test use these copies; a test fails when they drift from the backend files.
const fs = require('node:fs');
const path = require('node:path');

const SRC = path.resolve(__dirname, '../../tests/fixtures');
const OUT = path.resolve(__dirname, '../mocks/fixtures');

// fixture file -> contract it must satisfy (contracts/agents/<name>.json)
const FIXTURES = require('../mocks/fixture-contracts.json');

fs.mkdirSync(OUT, { recursive: true });
for (const name of Object.keys(FIXTURES)) {
  const text = fs.readFileSync(path.join(SRC, name), 'utf8').replace(/\r\n/g, '\n');
  fs.writeFileSync(path.join(OUT, name), text, 'utf8');
}
console.log(`copied ${Object.keys(FIXTURES).length} fixtures to mocks/fixtures`);
