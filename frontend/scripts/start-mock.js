// `npm run mock`: the dev server with every API call answered by mocks/ (USE_MOCKS=true), on any OS.
const { spawn } = require('node:child_process');

const cli = require.resolve('expo/bin/cli');
const child = spawn(process.execPath, [cli, 'start', '--go', '--port', '8082', '--clear', ...process.argv.slice(2)], {
  stdio: 'inherit',
  env: { ...process.env, USE_MOCKS: 'true' },
});
child.on('exit', (code) => process.exit(code ?? 0));
