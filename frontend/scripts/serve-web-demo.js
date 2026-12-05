// `npm run serve:demo`: serve dist/ the way GitHub Pages does (under the base path, 404.html for unknown
// paths), to try a build before it is published.
const { createServer } = require('node:http');
const { existsSync, readFileSync, statSync } = require('node:fs');
const { extname, join, normalize, sep } = require('node:path');

const BASE = (process.env.WEB_BASE_URL ?? '/multimodal-transportation').replace(/\/+$/, '');
const PORT = Number(process.env.PORT ?? 8082);
const dist = join(__dirname, '..', 'dist');
const TYPES = {
  '.css': 'text/css',
  '.html': 'text/html; charset=utf-8',
  '.ico': 'image/x-icon',
  '.js': 'text/javascript',
  '.json': 'application/json',
  '.png': 'image/png',
  '.ttf': 'font/ttf',
};

const isFile = (path) => existsSync(path) && statSync(path).isFile();

function fileFor(pathname) {
  if (pathname === BASE) return join(dist, 'index.html');
  if (!pathname.startsWith(`${BASE}/`)) return null;
  const path = normalize(join(dist, pathname.slice(BASE.length)));
  if (path !== dist && !path.startsWith(dist + sep)) return null;
  return [path, `${path}.html`, join(path, 'index.html')].find(isFile) ?? null;
}

createServer((request, response) => {
  let pathname = '';
  try {
    pathname = decodeURIComponent(new URL(request.url, 'http://localhost').pathname);
  } catch {
    // a malformed address is simply not found
  }
  const found = fileFor(pathname);
  // As Pages does, a folder is asked for with a slash.
  if (found?.endsWith(`${sep}index.html`) && pathname !== BASE && !pathname.endsWith('/')) {
    response.writeHead(301, { Location: `${pathname}/` }).end();
    return;
  }
  const file = found ?? join(dist, '404.html');
  response.writeHead(found ? 200 : 404, { 'Content-Type': TYPES[extname(file)] ?? 'application/octet-stream' });
  response.end(readFileSync(file));
}).listen(PORT, () => console.log(`web demo on http://localhost:${PORT}${BASE}/`));
