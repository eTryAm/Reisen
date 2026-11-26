export interface CityCoordinates {
  lat: number;
  lng: number;
  zoom: number;
}

export const CITY_CENTERS: Record<string, CityCoordinates> = {
  bengaluru: { lat: 12.9716, lng: 77.5946, zoom: 12 },
  bangalore: { lat: 12.9716, lng: 77.5946, zoom: 12 },
  hyderabad: { lat: 17.385, lng: 78.4867, zoom: 12 },
  jaipur: { lat: 26.9124, lng: 75.7873, zoom: 12 },
  pune: { lat: 18.5204, lng: 73.8567, zoom: 12 },
  chennai: { lat: 13.0827, lng: 80.2707, zoom: 12 },
  delhi: { lat: 28.6139, lng: 77.209, zoom: 12 },
  mumbai: { lat: 19.076, lng: 72.8777, zoom: 12 },
};

const DEFAULT_INDIA_CENTER: CityCoordinates = {
  lat: 12.9716,
  lng: 77.5946,
  zoom: 12,
};

export function getCityCenter(cityNameOrSlug?: string | null): CityCoordinates {
  if (!cityNameOrSlug) return DEFAULT_INDIA_CENTER;
  const key = cityNameOrSlug.trim().toLowerCase().replace(/\s+/g, "");
  if (CITY_CENTERS[key]) return CITY_CENTERS[key];

  for (const [slug, coords] of Object.entries(CITY_CENTERS)) {
    if (key.includes(slug)) return coords;
  }
  return DEFAULT_INDIA_CENTER;
}

/**
 * Extract open ring of [lng, lat] pairs from a ServiceZone (coordinates or geojson).
 * Removes duplicate closing point if present for clean vertex editing.
 */
export function extractZoneRing(
  coordinates?: number[][] | null,
  geojson?: { type: string; coordinates: number[][][] } | null
): number[][] {
  const raw =
    coordinates && coordinates.length > 0
      ? coordinates
      : geojson?.coordinates?.[0] ?? [];

  if (raw.length >= 2) {
    const first = raw[0];
    const last = raw[raw.length - 1];
    if (first[0] === last[0] && first[1] === last[1]) {
      return raw.slice(0, -1).map((pt) => [pt[0], pt[1]]);
    }
  }
  return raw.map((pt) => [pt[0], pt[1]]);
}

/**
 * Compute centroid [lat, lng] from a list of [lng, lat] pairs.
 */
export function getPolygonCentroid(
  coordsLngLat: number[][]
): [number, number] | null {
  if (!coordsLngLat || coordsLngLat.length === 0) return null;
  let sumLat = 0;
  let sumLng = 0;
  for (const [lng, lat] of coordsLngLat) {
    sumLng += lng;
    sumLat += lat;
  }
  return [sumLat / coordsLngLat.length, sumLng / coordsLngLat.length];
}
