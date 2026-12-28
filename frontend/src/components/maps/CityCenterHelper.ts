export interface CityCoordinates {
  lat: number;
  lng: number;
  zoom: number;
}

export const CITY_CENTERS: Record<string, CityCoordinates> = {
  delhi: { lat: 28.6139, lng: 77.209, zoom: 11 },
  newdelhi: { lat: 28.6139, lng: 77.209, zoom: 11 },
  delhincr: { lat: 28.6139, lng: 77.209, zoom: 11 },
  noida: { lat: 28.5355, lng: 77.391, zoom: 12 },
  gurugram: { lat: 28.4595, lng: 77.0266, zoom: 12 },
  gurgaon: { lat: 28.4595, lng: 77.0266, zoom: 12 },
  mumbai: { lat: 19.076, lng: 72.8777, zoom: 11 },
  hyderabad: { lat: 17.385, lng: 78.4867, zoom: 12 },
  jaipur: { lat: 26.9124, lng: 75.7873, zoom: 12 },
  lucknow: { lat: 26.8467, lng: 80.9462, zoom: 12 },
  kanpur: { lat: 26.4499, lng: 80.3319, zoom: 12 },
  varanasi: { lat: 25.3176, lng: 82.9739, zoom: 12 },
  pune: { lat: 18.5204, lng: 73.8567, zoom: 12 },
  chennai: { lat: 13.0827, lng: 80.2707, zoom: 12 },
  kolkata: { lat: 22.5726, lng: 88.3639, zoom: 12 },
  ahmedabad: { lat: 23.0225, lng: 72.5714, zoom: 12 },
  surat: { lat: 21.1702, lng: 72.8311, zoom: 12 },
  indore: { lat: 22.7196, lng: 75.8577, zoom: 12 },
  bhopal: { lat: 23.2599, lng: 77.4126, zoom: 12 },
  patna: { lat: 25.5941, lng: 85.1376, zoom: 12 },
  chandigarh: { lat: 30.7333, lng: 76.7794, zoom: 12 },
  bengaluru: { lat: 12.9716, lng: 77.5946, zoom: 12 },
  bangalore: { lat: 12.9716, lng: 77.5946, zoom: 12 },
  deoria: { lat: 26.5024, lng: 83.7791, zoom: 13 },
  kottayam: { lat: 9.5916, lng: 76.5222, zoom: 13 },
  kushinagar: { lat: 26.7405, lng: 83.8889, zoom: 12 },
};

const DEFAULT_INDIA_CENTER: CityCoordinates = {
  lat: 28.6139,
  lng: 77.209,
  zoom: 11,
};

export function getCityCenter(cityNameOrSlug?: string | null): CityCoordinates {
  if (!cityNameOrSlug) return DEFAULT_INDIA_CENTER;
  const key = cityNameOrSlug.trim().toLowerCase().replace(/[^a-z0-9]/g, "");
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
