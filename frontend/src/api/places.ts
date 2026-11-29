import type { Language, LatLon, PlaceSuggestResponse } from '@/types';

import { apiRequest } from './client';

/** `near` must lie inside a supported city, otherwise the backend answers outside_service_area. */
export const suggestPlaces = (q: string, lang: Language, near?: LatLon | null) =>
  apiRequest<PlaceSuggestResponse>('/v1/places/suggest', {
    query: { q, lang, lat: near?.lat, lon: near?.lon, limit: 8 },
  });
