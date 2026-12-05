// Leaflet reads `window` as soon as it is loaded, which the prerendering of the web demo (in Node) does not
// have: it is loaded when a map is first shown.
import type L from 'leaflet';

export const loadLeaflet = (): typeof L =>
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  require('leaflet') as typeof L;
