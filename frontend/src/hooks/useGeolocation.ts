import { useState, useCallback } from 'react';
import { captureGeolocation } from '../services/api';

export interface GeolocationState {
  latitude: number | null;
  longitude: number | null;
  accuracy_m: number | null;
  source: string;
  captured_at: string | null;
  loading: boolean;
  error: string | null;
}

export function useGeolocation() {
  const [geoState, setGeoState] = useState<GeolocationState>({
    latitude: null,
    longitude: null,
    accuracy_m: null,
    source: 'Not acquired (click to query GPS)',
    captured_at: null,
    loading: false,
    error: null,
  });

  const acquirePosition = useCallback(() => {
    if (!navigator.geolocation) {
      setGeoState((prev) => ({
        ...prev,
        error: 'Geolocation is not supported by your browser.',
        loading: false,
      }));
      return;
    }

    setGeoState((prev) => ({ ...prev, loading: true, error: null }));

    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const lat = pos.coords.latitude;
        const lon = pos.coords.longitude;
        const acc = pos.coords.accuracy;
        const ts = new Date(pos.timestamp).toISOString();

        setGeoState({
          latitude: lat,
          longitude: lon,
          accuracy_m: acc,
          source: 'navigator.geolocation.getCurrentPosition (Live Device GPS)',
          captured_at: ts,
          loading: false,
          error: null,
        });

        // Sync with backend API
        try {
          await captureGeolocation({
            latitude: lat,
            longitude: lon,
            accuracy_m: acc,
            location_source: 'navigator.geolocation.getCurrentPosition',
            captured_at: ts,
          });
        } catch (e) {
          console.warn('Backend geolocation registration note:', e);
        }
      },
      (err) => {
        let msg = 'Unknown geolocation error';
        if (err.code === 1) {
          msg = 'Permission denied. Please enable location permissions in browser settings or search address manually.';
        } else if (err.code === 2) {
          msg = 'Position unavailable. Device unable to obtain satellite or Wi-Fi fix.';
        } else if (err.code === 3) {
          msg = 'Geolocation request timed out (10s threshold).';
        }

        setGeoState((prev) => ({
          ...prev,
          loading: false,
          error: msg,
          source: 'Permission Denied / Unavailable',
        }));
      },
      {
        enableHighAccuracy: true,
        timeout: 10000,
        maximumAge: 0,
      }
    );
  }, []);

  const setManualPosition = useCallback((lat: number, lon: number, locationName: string) => {
    setGeoState({
      latitude: lat,
      longitude: lon,
      accuracy_m: null,
      source: `Manual Geocoded Query (${locationName})`,
      captured_at: new Date().toISOString(),
      loading: false,
      error: null,
    });
  }, []);

  return { ...geoState, acquirePosition, setManualPosition };
}
