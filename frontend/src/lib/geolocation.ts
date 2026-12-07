export interface GpsReading {
  lat: number;
  lng: number;
  accuracy: number;
}

export interface AccurateGpsOptions {
  desiredAccuracyMeters?: number;
  maxWaitMs?: number;
  maximumAgeMs?: number;
}

export class GeolocationError extends Error {
  code: "UNSUPPORTED" | "PERMISSION_DENIED" | "UNAVAILABLE" | "TIMEOUT";

  constructor(
    code: "UNSUPPORTED" | "PERMISSION_DENIED" | "UNAVAILABLE" | "TIMEOUT",
    message: string
  ) {
    super(message);
    this.code = code;
  }
}

export function haversineMeters(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number
): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 6371000 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export function haversineKm(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number
): number {
  return haversineMeters(lat1, lng1, lat2, lng2) / 1000;
}

export function formatShortDistance(km?: number | null): string | null {
  if (km == null || !Number.isFinite(km) || km < 0) return null;
  if (km < 1) {
    const meters = Math.max(10, Math.round((km * 1000) / 10) * 10);
    return `${meters} m`;
  }
  if (km < 10) return `${km.toFixed(1)} km`;
  return `${Math.round(km)} km`;
}

export function formatAccuracyLabel(accuracy?: number | null): string | null {
  if (accuracy == null || !Number.isFinite(accuracy)) return null;
  const rounded = Math.max(1, Math.round(accuracy));
  if (rounded <= 30) return `Exact GPS (±${rounded}m)`;
  if (rounded <= 120) return `GPS ±${rounded}m`;
  return `Approx ±${rounded}m • adjust pin if needed`;
}

/**
 * Sample high-accuracy GPS readings briefly with `watchPosition` and pick the
 * sharpest coordinate (`lowest accuracy` in meters) so a stale IP/cell fix
 * never overrides an accurate GNSS lock.
 */
export function getAccurateCurrentPosition(
  options: AccurateGpsOptions = {}
): Promise<GpsReading> {
  const {
    desiredAccuracyMeters = 35,
    maxWaitMs = 6000,
    maximumAgeMs = 0,
  } = options;

  if (typeof window === "undefined" || !navigator.geolocation) {
    return Promise.reject(
      new GeolocationError("UNSUPPORTED", "Your browser does not support GPS location.")
    );
  }

  return new Promise((resolve, reject) => {
    let best: GpsReading | null = null;
    let settled = false;
    let watchId: number | null = null;
    let timerId: ReturnType<typeof setTimeout> | null = null;

    const cleanup = () => {
      if (watchId !== null) {
        navigator.geolocation.clearWatch(watchId);
        watchId = null;
      }
      if (timerId !== null) {
        clearTimeout(timerId);
        timerId = null;
      }
    };

    const finishWithBest = (errCode?: GeolocationError["code"], errMsg?: string) => {
      if (settled) return;
      settled = true;
      cleanup();
      if (best) {
        resolve(best);
      } else {
        reject(
          new GeolocationError(
            errCode || "TIMEOUT",
            errMsg || "Unable to acquire a GPS fix in time."
          )
        );
      }
    };

    const acceptSample = (pos: GeolocationPosition) => {
      const lat = Number(pos.coords.latitude.toFixed(6));
      const lng = Number(pos.coords.longitude.toFixed(6));
      const accuracy =
        typeof pos.coords.accuracy === "number" && Number.isFinite(pos.coords.accuracy)
          ? pos.coords.accuracy
          : 9999;

      if (!best || accuracy <= best.accuracy) {
        best = { lat, lng, accuracy };
      }
      if (accuracy <= desiredAccuracyMeters) {
        finishWithBest();
      }
    };

    const handleErr = (err: GeolocationPositionError) => {
      if (err.code === err.PERMISSION_DENIED) {
        best = null;
        finishWithBest(
          "PERMISSION_DENIED",
          "Location permission denied. Enable browser location access or pick on the map."
        );
        return;
      }
      if (best) {
        finishWithBest();
      } else if (err.code === err.POSITION_UNAVAILABLE) {
        finishWithBest(
          "UNAVAILABLE",
          "Location signal unavailable. Search your landmark or tap the map."
        );
      }
    };

    timerId = setTimeout(() => {
      finishWithBest("TIMEOUT", "GPS took too long to respond.");
    }, maxWaitMs);

    try {
      watchId = navigator.geolocation.watchPosition(acceptSample, handleErr, {
        enableHighAccuracy: true,
        maximumAge: maximumAgeMs,
        timeout: maxWaitMs,
      });
    } catch {
      navigator.geolocation.getCurrentPosition(acceptSample, handleErr, {
        enableHighAccuracy: true,
        maximumAge: maximumAgeMs,
        timeout: maxWaitMs,
      });
    }
  });
}
