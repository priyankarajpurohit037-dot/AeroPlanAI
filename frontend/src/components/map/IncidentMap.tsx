import React, { useEffect, useState, useRef } from 'react';
import {
  MapContainer,
  TileLayer,
  Marker,
  Popup,
  Circle,
  Polygon,
  Polyline,
  ZoomControl,
  useMap,
} from 'react-leaflet';
import L from 'leaflet';
import {
  Layers,
  Eye,
  EyeOff,
  Navigation,
  Compass,
  AlertTriangle,
  Flame,
  Shield,
  Activity,
  Maximize2,
  Crosshair,
  ExternalLink,
  Info,
  Calendar,
  Satellite,
} from 'lucide-react';
import { DangerZones, RouteItem, ScenarioPrediction, SatelliteContext } from '../../types';

// Custom DivIcons for tactical obsidian styling
const createTacticalIcon = (
  type: 'user' | 'incident' | 'shelter' | 'hospital' | 'fire' | 'police' | 'report',
  incidentKind?: string
) => {
  let bgColor = '#2563EB';
  let borderColor = '#60A5FA';
  let iconSvg = '📍';
  let size = 32;
  let pulse = false;

  switch (type) {
    case 'user':
      bgColor = '#0284C7';
      borderColor = '#38BDF8';
      iconSvg = '👤';
      size = 32;
      pulse = true;
      break;
    case 'incident': {
      const k = String(incidentKind || '').toLowerCase();
      if (k.includes('flood') || k.includes('water')) {
        bgColor = '#0284C7';
        borderColor = '#38BDF8';
        iconSvg = '🌊';
      } else if (k.includes('accident') || k.includes('collision')) {
        bgColor = '#EA580C';
        borderColor = '#FB923C';
        iconSvg = '🚗';
      } else if (k.includes('trapped') || k.includes('sos')) {
        bgColor = '#E11D48';
        borderColor = '#FDA4AF';
        iconSvg = '🆘';
      } else if (k.includes('smoke')) {
        bgColor = '#475569';
        borderColor = '#CBD5E1';
        iconSvg = '💨';
      } else if (k.includes('fire') || k.includes('wildfire')) {
        bgColor = '#DC2626';
        borderColor = '#F87171';
        iconSvg = '🔥';
      } else {
        bgColor = '#D97706';
        borderColor = '#FBBF24';
        iconSvg = '⚠️';
      }
      size = 38;
      pulse = true;
      break;
    }
    case 'shelter':
      bgColor = '#059669';
      borderColor = '#34D399';
      iconSvg = '🛡️';
      size = 28;
      break;
    case 'hospital':
      bgColor = '#E11D48';
      borderColor = '#FB7185';
      iconSvg = '🏥';
      size = 28;
      break;
    case 'fire':
      bgColor = '#D97706';
      borderColor = '#FBBF24';
      iconSvg = '🚒';
      size = 26;
      break;
    case 'police':
      bgColor = '#4F46E5';
      borderColor = '#818CF8';
      iconSvg = '🚓';
      size = 26;
      break;
    case 'report':
      bgColor = '#B45309';
      borderColor = '#F59E0B';
      iconSvg = '⚠️';
      size = 24;
      break;
  }

  return L.divIcon({
    className: 'tactical-map-marker',
    html: `
      <div style="position: relative; width: ${size}px; height: ${size}px;">
        ${
          pulse
            ? `<div style="
                position: absolute;
                inset: -6px;
                border-radius: 50%;
                background: ${bgColor};
                opacity: 0.45;
                animation: ping 1.8s cubic-bezier(0, 0, 0.2, 1) infinite;
              "></div>`
            : ''
        }
        <div style="
          position: absolute;
          inset: 0;
          display: flex;
          align-items: center;
          justify-content: center;
          font-size: ${size * 0.52}px;
          background: ${bgColor};
          border: 2px solid ${borderColor};
          border-radius: 50%;
          box-shadow: 0 4px 14px rgba(0,0,0,0.65), inset 0 1px 0 rgba(255,255,255,0.3);
          color: white;
          cursor: pointer;
        ">
          ${iconSvg}
        </div>
      </div>
    `,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    popupAnchor: [0, -size / 2],
  });
};

const userIcon = createTacticalIcon('user');
const getIncidentIcon = (hazardType?: string) => createTacticalIcon('incident', hazardType);
const shelterIcon = createTacticalIcon('shelter');
const hospitalIcon = createTacticalIcon('hospital');
const fireIcon = createTacticalIcon('fire');
const policeIcon = createTacticalIcon('police');
const reportIcon = createTacticalIcon('report');

// Map Controller for auto-fitting route bounds or smooth fly-to
interface MapViewportControllerProps {
  center: [number, number];
  zoom?: number;
  inspectedRoute: RouteItem | null;
  userLocation: { latitude: number; longitude: number };
  incidentLocation?: { latitude: number; longitude: number };
  isIncidentActive: boolean;
  autoFitRoute?: boolean;
  activeNavigating?: boolean;
  fitTrigger?: string | number;
}

const MapViewportController: React.FC<MapViewportControllerProps> = ({
  center,
  zoom = 14,
  inspectedRoute,
  userLocation,
  incidentLocation,
  isIncidentActive,
  autoFitRoute = true,
  activeNavigating = false,
  fitTrigger,
}) => {
  const map = useMap();

  useEffect(() => {
    if (activeNavigating && userLocation.latitude && userLocation.longitude) {
      map.flyTo([userLocation.latitude, userLocation.longitude], Math.max(map.getZoom(), 15), {
        duration: 0.6,
        easeLinearity: 0.25,
      });
      return;
    }

    if (autoFitRoute && inspectedRoute) {
      const points: [number, number][] = [];
      if (inspectedRoute.path_coordinates && inspectedRoute.path_coordinates.length >= 2) {
        inspectedRoute.path_coordinates.forEach((pt) => {
          if (Array.isArray(pt) && pt.length >= 2 && Number.isFinite(pt[0]) && Number.isFinite(pt[1])) {
            points.push([pt[0], pt[1]]);
          }
        });
      }
      if (userLocation.latitude && userLocation.longitude) {
        points.push([userLocation.latitude, userLocation.longitude]);
      }
      if (inspectedRoute.destination_lat && inspectedRoute.destination_lon) {
        points.push([inspectedRoute.destination_lat, inspectedRoute.destination_lon]);
      }

      if (points.length >= 2) {
        const bounds = L.latLngBounds(points);
        if (bounds.isValid()) {
          map.fitBounds(bounds, {
            padding: [48, 48],
            maxZoom: 16,
            animate: true,
            duration: 0.75,
          });
          return;
        }
      }
    }

    if (
      isIncidentActive &&
      incidentLocation?.latitude &&
      incidentLocation?.longitude &&
      userLocation.latitude &&
      userLocation.longitude
    ) {
      const distLat = Math.abs(incidentLocation.latitude - userLocation.latitude);
      const distLon = Math.abs(incidentLocation.longitude - userLocation.longitude);
      if (distLat > 0.002 || distLon > 0.002) {
        const bounds = L.latLngBounds([
          [userLocation.latitude, userLocation.longitude],
          [incidentLocation.latitude, incidentLocation.longitude],
        ]);
        map.fitBounds(bounds, { padding: [56, 56], maxZoom: 15, animate: true });
        return;
      }
    }

    if (center[0] && center[1]) {
      map.flyTo(center, zoom, {
        duration: 0.75,
        easeLinearity: 0.25,
      });
    }
  }, [
    center[0],
    center[1],
    zoom,
    inspectedRoute,
    userLocation.latitude,
    userLocation.longitude,
    incidentLocation?.latitude,
    incidentLocation?.longitude,
    isIncidentActive,
    autoFitRoute,
    activeNavigating,
    fitTrigger,
    map,
  ]);

  return null;
};

export interface IncidentMapProps {
  userLocation: {
    latitude: number;
    longitude: number;
    accuracy_m?: number | null;
    source?: string;
    captured_at?: string;
  };
  incidentLocation?: {
    latitude: number;
    longitude: number;
    type?: string;
    severity?: string;
    risk_score?: number;
    incident_id?: string;
    is_true_emergency?: boolean;
    verification_status?: string;
  };
  dangerZones?: DangerZones;
  routes?: RouteItem[];
  activeRouteId?: string;
  selectedStrategy?: 'mode_c' | 'mode_b' | 'mode_a';
  autoFitRoute?: boolean;
  activeNavigating?: boolean;
  fitTrigger?: string | number;
  onSelectRoute?: (routeId: string) => void;
  onStartNavigation?: (route: RouteItem) => void;
  shelters?: Array<{
    name: string;
    latitude?: number;
    longitude?: number;
    lat?: number;
    lon?: number;
    capacity?: number;
    current_load?: number;
  }>;
  hospitals?: Array<{
    name: string;
    latitude?: number;
    longitude?: number;
    lat?: number;
    lon?: number;
    capacity?: number;
  }>;
  fireStations?: Array<{
    name: string;
    latitude?: number;
    longitude?: number;
    lat?: number;
    lon?: number;
  }>;
  policeStations?: Array<{
    name: string;
    latitude?: number;
    longitude?: number;
    lat?: number;
    lon?: number;
  }>;
  communityReports?: Array<{
    id: string;
    latitude: number;
    longitude: number;
    emergency_type: string;
    description: string;
  }>;
  scenarios?: {
    stable?: ScenarioPrediction;
    moderate?: ScenarioPrediction;
    severe?: ScenarioPrediction;
  };
  satelliteContext?: SatelliteContext;
  height?: string;
  isLightMode?: boolean;
}

export const IncidentMap: React.FC<IncidentMapProps> = ({
  userLocation,
  incidentLocation,
  dangerZones,
  routes = [],
  activeRouteId,
  selectedStrategy,
  autoFitRoute = true,
  activeNavigating = false,
  fitTrigger,
  onSelectRoute,
  onStartNavigation,
  shelters = [],
  hospitals = [],
  fireStations = [],
  policeStations = [],
  communityReports = [],
  scenarios,
  satelliteContext,
  height = '560px',
  isLightMode = false,
}) => {
  const [layersOpen, setLayersOpen] = useState(false);
  const [showZones, setShowZones] = useState(true);
  const [showPlume, setShowPlume] = useState(true);
  const [showModeA, setShowModeA] = useState(true);
  const [showModeB, setShowModeB] = useState(true);
  const [showModeC, setShowModeC] = useState(true);
  const [showShelters, setShowShelters] = useState(true);
  const [showHospitals, setShowHospitals] = useState(true);
  const [showEmergencyUnits, setShowEmergencyUnits] = useState(true);
  const [selectedScenarioView, setSelectedScenarioView] = useState<'none' | 'stable' | 'moderate' | 'severe'>('none');
  const [inspectedRoute, setInspectedRoute] = useState<RouteItem | null>(null);

  const normIncidentType = String(incidentLocation?.type || '').toLowerCase().trim();
  const hasValidIncidentType = Boolean(
    normIncidentType && normIncidentType !== 'none' && normIncidentType !== 'false_alarm'
  );
  const isVerifiedActive =
    incidentLocation?.is_true_emergency === true ||
    (incidentLocation?.is_true_emergency === undefined &&
      (incidentLocation?.risk_score || 0) > 0 &&
      (!incidentLocation?.verification_status || incidentLocation.verification_status === 'CONFIRMED'));

  const isIncidentActive = Boolean(
    incidentLocation &&
      incidentLocation.latitude &&
      incidentLocation.longitude &&
      hasValidIncidentType &&
      isVerifiedActive
  );

  // Only center on incident coordinates when an emergency is actually active; otherwise stay at user's live GPS
  const centerLat = (isIncidentActive ? incidentLocation?.latitude : undefined) || userLocation.latitude || 12.9716;
  const centerLon = (isIncidentActive ? incidentLocation?.longitude : undefined) || userLocation.longitude || 77.5946;

  const classifyRouteMode = (r: RouteItem): 'mode_c' | 'mode_b' | 'mode_a' => {
    const s = (r.strategy || '').toLowerCase();
    const t = (r.route_type || '').toLowerCase();
    if (s.includes('future') || s.includes('mode_c') || t.includes('future') || t.includes('mode_c') || t === 'alternative_2') {
      return 'mode_c';
    }
    if (s.includes('current') || s.includes('mode_b') || t.includes('current') || t.includes('mode_b') || t === 'alternative_1') {
      return 'mode_b';
    }
    return 'mode_a';
  };

  // Selected route lookup (matches by ID first, then explicit strategy, then Mode C default)
  useEffect(() => {
    if (routes.length > 0) {
      const byId = activeRouteId ? routes.find((r) => r.id && r.id === activeRouteId) : undefined;
      const byStrategy = selectedStrategy
        ? routes.find((r) => classifyRouteMode(r) === selectedStrategy)
        : undefined;
      const defaultBest = routes.find((r) => classifyRouteMode(r) === 'mode_c') || routes[0];
      setInspectedRoute(byId || byStrategy || defaultBest || null);
    } else {
      setInspectedRoute(null);
    }
  }, [activeRouteId, selectedStrategy, routes]);

  // Selected scenario polygon lookup
  const activeScenarioPolygon =
    selectedScenarioView === 'stable'
      ? scenarios?.stable?.polygon_coordinates
      : selectedScenarioView === 'moderate'
      ? scenarios?.moderate?.polygon_coordinates
      : selectedScenarioView === 'severe'
      ? scenarios?.severe?.polygon_coordinates
      : null;

  return (
    <div
      className={`relative rounded-xl overflow-hidden transition-all duration-150 ${
        isLightMode
          ? 'light-map border border-slate-200/90 bg-slate-100 shadow-sm'
          : 'border border-slate-800/80 bg-[#060A13] shadow-lg'
      }`}
      style={{ height }}
    >
      {/* 1. Top-Left Status HUD Overlay (Zero overlap with bottomright zoom controls) */}
      <div className="absolute top-3 left-3 z-[1000] pointer-events-none flex flex-col gap-2 max-w-sm">
        {isIncidentActive ? (
          <div
            className={`pointer-events-auto px-3.5 py-2.5 rounded-lg text-xs space-y-1 border transition-all ${
              isLightMode
                ? 'bg-white/95 backdrop-blur-sm text-slate-900 border-slate-200/90 border-l-[3px] border-l-rose-600 shadow-sm'
                : 'glass-panel text-white border-rose-500/50 shadow-rose-950/40'
            }`}
          >
            <div className="flex items-center justify-between gap-3">
              <span className="flex items-center gap-1.5 font-semibold tracking-wider uppercase font-mono text-[11px] text-rose-600">
                <span className="w-2 h-2 rounded-full bg-rose-600 animate-pulse" />
                {incidentLocation?.type || 'Hazard'} Incident
              </span>
              <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold border border-slate-200 tabular-nums">
                {incidentLocation?.incident_id || 'ACTIVE'}
              </span>
            </div>

            <div className="flex items-center gap-3 font-mono text-[11px] tabular-nums">
              <span className={isLightMode ? 'text-slate-600' : 'text-slate-300'}>
                {incidentLocation?.latitude.toFixed(4)}, {incidentLocation?.longitude.toFixed(4)}
              </span>
              <span className="font-semibold text-amber-600">
                Risk {Math.round(incidentLocation?.risk_score || 0)}/100
              </span>
            </div>
          </div>
        ) : (
          <div
            className={`pointer-events-auto px-3 py-2 rounded-lg text-xs space-y-0.5 border transition-all ${
              isLightMode
                ? 'bg-white/95 backdrop-blur-sm text-slate-700 border-slate-200/90 border-l-[3px] border-l-emerald-600 shadow-sm'
                : 'glass-panel text-slate-300 border-slate-800'
            }`}
          >
            <div className="flex items-center gap-2 font-mono font-semibold text-[11px]">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-600" />
              <span className={isLightMode ? 'text-slate-900' : 'text-white'}>SECTOR MONITORED</span>
              <span className="text-[10px] text-slate-400 font-normal">· Normal Baseline</span>
            </div>
            <div className="font-mono text-[10px] text-slate-500 tabular-nums">
              {centerLat.toFixed(4)}, {centerLon.toFixed(4)}
            </div>
          </div>
        )}

        {/* Satellite overpass badge if present */}
        {satelliteContext && satelliteContext.available && (
          <div
            className={`pointer-events-auto px-2.5 py-1.5 rounded-lg text-[10px] font-mono border flex items-center gap-2 shadow-sm ${
              isLightMode
                ? 'bg-white/95 text-slate-700 border-slate-200/90'
                : 'glass-card text-sky-300 border-sky-500/30'
            }`}
          >
            <Satellite className="w-3 h-3 text-[#1D4ED8]" />
            <span>{satelliteContext.provenance || 'NASA FIRMS VIIRS'}</span>
            {satelliteContext.spread_analysis?.spread_detected && (
              <span className="text-rose-600 font-semibold tabular-nums">
                +{satelliteContext.spread_analysis.growth_rate_pct}%
              </span>
            )}
          </div>
        )}
      </div>

      {/* 2. Top-Right Floating Layer Switcher Dock */}
      <div className="absolute top-3 right-3 z-[1000] flex flex-col items-end gap-2">
        <button
          onClick={() => setLayersOpen(!layersOpen)}
          className={`px-3 py-1.5 rounded-lg border font-mono text-xs flex items-center gap-2 transition-all duration-150 shadow-sm ${
            isLightMode
              ? layersOpen
                ? 'border-[#1D4ED8] text-[#1D4ED8] bg-white'
                : 'border-slate-200/90 bg-white/95 text-slate-700 hover:text-slate-900'
              : layersOpen
              ? 'border-sky-500 text-sky-300 bg-slate-900/90'
              : 'border-slate-700/60 text-slate-200 hover:text-white glass-panel'
          }`}
        >
          <Layers className="w-3.5 h-3.5" />
          <span className="font-semibold">Layers</span>
          <span className={`text-[10px] px-1.5 py-0 rounded tabular-nums ${isLightMode ? 'bg-slate-100 text-slate-700 font-semibold' : 'bg-slate-800 text-slate-300'}`}>
            {[showZones, showPlume, showModeA, showModeB, showModeC, showShelters, showHospitals].filter(Boolean).length}
          </span>
        </button>

        {layersOpen && (
          <div
            className={`p-3.5 rounded-lg border shadow-lg w-64 text-xs space-y-2.5 animate-in fade-in slide-in-from-top-2 duration-150 ${
              isLightMode
                ? 'bg-white text-slate-800 border-slate-200/90'
                : 'glass-panel-elevated text-slate-200 border-slate-700/80'
            }`}
          >
            <div className={`text-[11px] font-mono font-bold uppercase tracking-wider border-b pb-1 flex justify-between ${isLightMode ? 'text-slate-500 border-slate-200' : 'text-slate-400 border-slate-800'}`}>
              <span>Tactical Overlays</span>
              <button onClick={() => setLayersOpen(false)} className="text-slate-400 hover:text-slate-600">✕</button>
            </div>

            {/* Danger Zones & Plume */}
            <div className="space-y-1.5">
              <label className={`flex items-center justify-between cursor-pointer ${isLightMode ? 'text-slate-700 hover:text-slate-900' : 'text-slate-200 hover:text-white'}`}>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-rose-500" />
                  Concentric Danger Zones (A/B/C)
                </span>
                <input
                  type="checkbox"
                  checked={showZones}
                  onChange={(e) => setShowZones(e.target.checked)}
                  className="rounded bg-slate-950 border-slate-700 text-sky-500 focus:ring-0"
                />
              </label>

              <label className={`flex items-center justify-between cursor-pointer ${isLightMode ? 'text-slate-700 hover:text-slate-900' : 'text-slate-200 hover:text-white'}`}>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-pink-500" />
                  Atmospheric Downwind Plume
                </span>
                <input
                  type="checkbox"
                  checked={showPlume}
                  onChange={(e) => setShowPlume(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600 focus:ring-0"
                />
              </label>
            </div>

            {/* 3 Evacuation Routes */}
            <div className={`pt-1.5 border-t space-y-1.5 ${isLightMode ? 'border-slate-200' : 'border-slate-800/80'}`}>
              <div className="text-[10px] font-mono text-slate-400 uppercase">Evacuation Corridors</div>

              <label className={`flex items-center justify-between cursor-pointer ${isLightMode ? 'text-slate-700 hover:text-slate-900' : 'text-slate-200 hover:text-white'}`}>
                <span className="flex items-center gap-1.5">
                  <span className="w-3 h-1 bg-rose-500 rounded-sm" />
                  Mode A: Shortest Route
                </span>
                <input
                  type="checkbox"
                  checked={showModeA}
                  onChange={(e) => setShowModeA(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600 focus:ring-0"
                />
              </label>

              <label className={`flex items-center justify-between cursor-pointer ${isLightMode ? 'text-slate-700 hover:text-slate-900' : 'text-slate-200 hover:text-white'}`}>
                <span className="flex items-center gap-1.5">
                  <span className="w-3 h-1 bg-amber-500 rounded-sm" />
                  Mode B: Current-Risk
                </span>
                <input
                  type="checkbox"
                  checked={showModeB}
                  onChange={(e) => setShowModeB(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600 focus:ring-0"
                />
              </label>

              <label className={`flex items-center justify-between cursor-pointer ${isLightMode ? 'text-slate-700 hover:text-slate-900' : 'text-slate-200 hover:text-white'}`}>
                <span className="flex items-center gap-1.5">
                  <span className="w-3 h-1 bg-emerald-500 rounded-sm" />
                  Mode C: Future-Scenario Safe
                </span>
                <input
                  type="checkbox"
                  checked={showModeC}
                  onChange={(e) => setShowModeC(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600 focus:ring-0"
                />
              </label>
            </div>

            {/* Facilities & Pins */}
            <div className={`pt-1.5 border-t space-y-1.5 ${isLightMode ? 'border-slate-200' : 'border-slate-800/80'}`}>
              <div className="text-[10px] font-mono text-slate-400 uppercase">Emergency Facilities</div>

              <label className={`flex items-center justify-between cursor-pointer ${isLightMode ? 'text-slate-700 hover:text-slate-900' : 'text-slate-200 hover:text-white'}`}>
                <span className="flex items-center gap-1.5">🛡️ Safe Shelters</span>
                <input
                  type="checkbox"
                  checked={showShelters}
                  onChange={(e) => setShowShelters(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600 focus:ring-0"
                />
              </label>

              <label className={`flex items-center justify-between cursor-pointer ${isLightMode ? 'text-slate-700 hover:text-slate-900' : 'text-slate-200 hover:text-white'}`}>
                <span className="flex items-center gap-1.5">🏥 Hospitals & Trauma</span>
                <input
                  type="checkbox"
                  checked={showHospitals}
                  onChange={(e) => setShowHospitals(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600 focus:ring-0"
                />
              </label>

              <label className={`flex items-center justify-between cursor-pointer ${isLightMode ? 'text-slate-700 hover:text-slate-900' : 'text-slate-200 hover:text-white'}`}>
                <span className="flex items-center gap-1.5">🚒 Responder Units</span>
                <input
                  type="checkbox"
                  checked={showEmergencyUnits}
                  onChange={(e) => setShowEmergencyUnits(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600 focus:ring-0"
                />
              </label>
            </div>

            {/* Scenario Prediction Overlay Selector */}
            {scenarios && (
              <div className="pt-1.5 border-t border-slate-800/80">
                <div className="text-[10px] font-mono text-slate-400 uppercase mb-1">What-If Projection</div>
                <div className="grid grid-cols-4 gap-1">
                  {(['none', 'stable', 'moderate', 'severe'] as const).map((sc) => (
                    <button
                      key={sc}
                      onClick={() => setSelectedScenarioView(sc)}
                      className={`px-1.5 py-1 rounded text-[10px] font-mono uppercase transition-all ${
                        selectedScenarioView === sc
                          ? 'bg-purple-600 text-white font-bold'
                          : 'bg-slate-900 text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      {sc}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* 3. Bottom-Left Floating Route Inspector Card */}
      {inspectedRoute && (
        <div
          className={`absolute bottom-3 left-3 z-[1000] px-3.5 py-3 rounded-lg border max-w-xs w-full text-xs space-y-2 animate-in fade-in duration-150 ${
            isLightMode
              ? 'bg-white/95 backdrop-blur-sm text-slate-800 border-slate-200/90 shadow-md'
              : 'glass-panel text-white border-slate-700/70 shadow-2xl'
          }`}
        >
          <div className="flex items-center justify-between">
            <span
              className={`font-mono text-[10px] uppercase font-bold px-2 py-0.5 rounded ${
                inspectedRoute.safety_status === 'SAFE'
                  ? isLightMode
                    ? 'bg-emerald-50 text-emerald-700 border border-emerald-300'
                    : 'bg-emerald-950 text-emerald-300 border border-emerald-800'
                  : inspectedRoute.safety_status === 'CAUTION'
                  ? isLightMode
                    ? 'bg-amber-50 text-amber-700 border border-amber-300'
                    : 'bg-amber-950 text-amber-300 border border-amber-800'
                  : isLightMode
                  ? 'bg-rose-50 text-rose-700 border border-rose-300'
                  : 'bg-rose-950 text-rose-300 border border-rose-800'
              }`}
            >
              {inspectedRoute.safety_status} ROUTE
            </span>
            <span className={`font-semibold truncate max-w-[170px] ${isLightMode ? 'text-slate-800' : 'text-slate-300'}`}>
              {inspectedRoute.destination_name}
            </span>
          </div>

          <div className={`grid grid-cols-3 gap-2 font-mono text-[11px] tabular-nums pt-1 border-t ${isLightMode ? 'border-slate-100' : 'border-slate-800'}`}>
            <div>
              <span className={`text-[10px] block ${isLightMode ? 'text-slate-500' : 'text-slate-400'}`}>Distance</span>
              <span className={`font-bold ${isLightMode ? 'text-slate-900' : 'text-white'}`}>{(inspectedRoute.distance_m / 1000).toFixed(2)} km</span>
            </div>
            <div>
              <span className={`text-[10px] block ${isLightMode ? 'text-slate-500' : 'text-slate-400'}`}>Est. Time</span>
              <span className={`font-bold ${isLightMode ? 'text-slate-900' : 'text-white'}`}>{inspectedRoute.estimated_time_min.toFixed(1)} min</span>
            </div>
            <div>
              <span className={`text-[10px] block ${isLightMode ? 'text-slate-500' : 'text-slate-400'}`}>Hazard Exp.</span>
              <span
                className={`font-bold ${
                  (inspectedRoute.hazard_exposure_pct || 0) > 0 ? 'text-rose-500' : 'text-emerald-600'
                }`}
              >
                {inspectedRoute.hazard_exposure_pct || 0}%
              </span>
            </div>
          </div>

          {onStartNavigation && (
            <button
              type="button"
              onClick={() => onStartNavigation(inspectedRoute)}
              className={`mt-1 flex items-center justify-center gap-1.5 w-full py-1.5 px-3 rounded-md font-semibold text-[11px] transition-all duration-150 ease-out ${
                activeNavigating
                  ? 'bg-emerald-700 text-white'
                  : 'bg-[#1D4ED8] hover:bg-blue-800 text-white'
              }`}
            >
              <Navigation className="w-3 h-3" />
              <span>{activeNavigating ? 'Navigating Corridor' : 'Launch Navigation'}</span>
            </button>
          )}

          {inspectedRoute.google_maps_url && (
            <a
              href={inspectedRoute.google_maps_url}
              target="_blank"
              rel="noopener noreferrer"
              className={`mt-1 flex items-center justify-center gap-1.5 w-full py-1.5 px-3 rounded-md font-medium text-[11px] border transition-colors duration-150 ${
                isLightMode
                  ? 'bg-slate-50 hover:bg-slate-100 text-slate-700 border-slate-200'
                  : 'bg-slate-900 hover:bg-slate-800 text-slate-200 border-slate-700'
              }`}
            >
              <span>Open in Google Maps</span>
              <ExternalLink className="w-2.5 h-2.5 opacity-75" />
            </a>
          )}
        </div>
      )}

      {/* 4. Core Leaflet Interactive Map Viewport */}
      <MapContainer
        center={[centerLat, centerLon]}
        zoom={14}
        zoomControl={false}
        scrollWheelZoom={true}
        className="w-full h-full"
      >
        <ZoomControl position="bottomright" />
        <MapViewportController
          center={[centerLat, centerLon]}
          zoom={14}
          inspectedRoute={inspectedRoute}
          userLocation={userLocation}
          incidentLocation={incidentLocation}
          isIncidentActive={isIncidentActive}
          autoFitRoute={autoFitRoute}
          activeNavigating={activeNavigating}
          fitTrigger={fitTrigger}
        />

        {/* OpenStreetMap Tiles */}
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          maxZoom={19}
        />

        {/* User GPS Verified Marker */}
        {userLocation.latitude && userLocation.longitude && (
          <>
            <Marker position={[userLocation.latitude, userLocation.longitude]} icon={userIcon}>
              <Popup>
                <div className="text-xs space-y-1">
                  <div className="font-bold text-sky-400 font-mono">👤 Verified Evacuee Position</div>
                  <div className="font-mono text-slate-300">
                    {userLocation.latitude.toFixed(5)}, {userLocation.longitude.toFixed(5)}
                  </div>
                  {userLocation.accuracy_m && (
                    <div className="text-[11px] text-slate-400">Accuracy: ±{Math.round(userLocation.accuracy_m)}m</div>
                  )}
                  <div className="text-[10px] text-slate-500 font-mono">Source: {userLocation.source || 'HTML5 GPS'}</div>
                </div>
              </Popup>
            </Marker>
            {userLocation.accuracy_m && userLocation.accuracy_m < 800 && (
              <Circle
                center={[userLocation.latitude, userLocation.longitude]}
                radius={userLocation.accuracy_m}
                pathOptions={{
                  color: '#38BDF8',
                  weight: 1.2,
                  fillColor: '#38BDF8',
                  fillOpacity: 0.08,
                  dashArray: '3, 3',
                }}
              />
            )}
          </>
        )}

        {/* Incident Epicenter Marker (Rendered ONLY when a verified emergency is active) */}
        {isIncidentActive && incidentLocation && incidentLocation.latitude && incidentLocation.longitude && (
          <Marker position={[incidentLocation.latitude, incidentLocation.longitude]} icon={getIncidentIcon(incidentLocation.type)}>
            <Popup>
              <div className="text-xs space-y-1.5">
                <div className="font-bold text-rose-400 uppercase font-mono flex items-center gap-1">
                  <AlertTriangle className="w-3.5 h-3.5 text-rose-500" />
                  Active {(incidentLocation.type || 'Disaster').replace(/_/g, ' ')} Epicenter
                </div>
                <div className="font-mono text-slate-200">
                  {incidentLocation.latitude.toFixed(5)}, {incidentLocation.longitude.toFixed(5)}
                </div>
                <div className="text-[11px] text-amber-300 font-medium">
                  Zone A Immediate Danger Core
                </div>
              </div>
            </Popup>
          </Marker>
        )}

        {/* Concentric Danger Perimeters (Zone A/B/C) */}
        {showZones && isIncidentActive && incidentLocation && dangerZones && (
          <>
            {/* Zone C: Caution Perimeter (Yellow) */}
            <Circle
              center={[incidentLocation.latitude, incidentLocation.longitude]}
              radius={dangerZones.caution_radius_m || 600}
              pathOptions={{
                color: '#EAB308',
                weight: 1.5,
                dashArray: '4, 4',
                fillColor: '#EAB308',
                fillOpacity: 0.06,
              }}
            />
            {/* Zone B: High Risk Buffer (Orange) */}
            <Circle
              center={[incidentLocation.latitude, incidentLocation.longitude]}
              radius={dangerZones.high_risk_radius_m || 300}
              pathOptions={{
                color: '#F97316',
                weight: 1.8,
                fillColor: '#F97316',
                fillOpacity: 0.14,
              }}
            />
            {/* Zone A: Immediate Danger Perimeter (Red) */}
            <Circle
              center={[incidentLocation.latitude, incidentLocation.longitude]}
              radius={dangerZones.immediate_danger_radius_m || 150}
              pathOptions={{
                color: '#EF4444',
                weight: 2.5,
                fillColor: '#EF4444',
                fillOpacity: 0.28,
              }}
            />
          </>
        )}

        {/* Downwind Smoke / Plume Dispersion Cone */}
        {showPlume && isIncidentActive && dangerZones?.plume_polygon_coordinates && dangerZones.plume_polygon_coordinates.length > 2 && (
          <Polygon
            positions={dangerZones.plume_polygon_coordinates}
            pathOptions={{
              color: '#FB7185',
              weight: 1.5,
              fillColor: '#F43F5E',
              fillOpacity: 0.20,
              dashArray: '5, 5',
            }}
          />
        )}

        {/* What-If Projected Scenario Polygon */}
        {activeScenarioPolygon && activeScenarioPolygon.length > 2 && (
          <Polygon
            positions={activeScenarioPolygon}
            pathOptions={{
              color: '#C084FC',
              weight: 2.2,
              fillColor: '#A855F7',
              fillOpacity: 0.22,
              dashArray: '6, 6',
            }}
          />
        )}

        {/* Evacuation Routes (Mode A, B, C) */}
        {routes.map((route, idx) => {
          if (!route.path_coordinates || route.path_coordinates.length < 2) return null;

          const mode = classifyRouteMode(route);
          const isModeC = mode === 'mode_c';
          const isModeB = mode === 'mode_b';
          const isModeA = mode === 'mode_a';

          if (isModeA && !showModeA) return null;
          if (isModeB && !showModeB) return null;
          if (isModeC && !showModeC) return null;

          const isSelected = inspectedRoute
            ? (inspectedRoute.id && route.id ? inspectedRoute.id === route.id : classifyRouteMode(inspectedRoute) === mode)
            : isModeC;

          let color = '#2563EB';
          const weight = isSelected ? 6.5 : 3.0;
          const opacity = isSelected ? 0.98 : 0.42;
          let dashArray: string | undefined = undefined;

          if (isModeC) {
            color = '#10B981'; // Emerald
          } else if (isModeB) {
            color = '#F59E0B'; // Amber
          } else if (isModeA) {
            color = '#EF4444'; // Crimson
            dashArray = isSelected ? '8, 6' : '4, 6';
          }

          return (
            <React.Fragment key={route.id || `route-${mode}-${idx}`}>
              {isSelected && (
                <Polyline
                  positions={route.path_coordinates}
                  pathOptions={{
                    color: '#FFFFFF',
                    weight: 10,
                    opacity: 0.75,
                    lineCap: 'round',
                    lineJoin: 'round',
                  }}
                />
              )}
              <Polyline
                positions={route.path_coordinates}
                pathOptions={{
                  color,
                  weight,
                  opacity,
                  dashArray,
                  lineCap: 'round',
                  lineJoin: 'round',
                }}
                eventHandlers={{
                  click: () => {
                    setInspectedRoute(route);
                    if (onSelectRoute) {
                      onSelectRoute(route.id || mode);
                    }
                  },
                }}
              >
                <Popup>
                  <div className="text-xs space-y-1 font-mono">
                    <div className="font-bold uppercase">{route.strategy || route.route_type}</div>
                    <div>Dest: {route.destination_name}</div>
                    <div>Distance: {(route.distance_m / 1000).toFixed(2)} km</div>
                    <div>ETA: {route.estimated_time_min.toFixed(1)} min</div>
                    <div>
                      Safety: <span className="font-bold">{route.safety_status}</span> ({route.safety_score}%)
                    </div>
                  </div>
                </Popup>
              </Polyline>
            </React.Fragment>
          );
        })}

        {/* Selected Route Start, Intermediate Waypoints & Safe Destination Pins */}
        {inspectedRoute && inspectedRoute.path_coordinates && inspectedRoute.path_coordinates.length >= 2 && (() => {
          const pts = inspectedRoute.path_coordinates;
          const startPt = pts[0];
          const endPt =
            inspectedRoute.destination_lat && inspectedRoute.destination_lon
              ? ([inspectedRoute.destination_lat, inspectedRoute.destination_lon] as [number, number])
              : pts[pts.length - 1];
          const midPts =
            pts.length >= 4
              ? [pts[Math.floor(pts.length / 3)], pts[Math.floor((2 * pts.length) / 3)]]
              : pts.length === 3
              ? [pts[1]]
              : [];
          return (
            <>
              <Circle
                center={startPt}
                radius={28}
                pathOptions={{
                  color: '#2563EB',
                  weight: 3,
                  fillColor: '#FFFFFF',
                  fillOpacity: 1,
                }}
              >
                <Popup>
                  <div className="text-xs font-mono space-y-0.5">
                    <div className="font-bold text-blue-600">Route Origin</div>
                    <div>
                      {startPt[0].toFixed(5)}, {startPt[1].toFixed(5)}
                    </div>
                  </div>
                </Popup>
              </Circle>

              {midPts.map((wp, wIdx) => (
                <Circle
                  key={`wp-${wIdx}`}
                  center={wp}
                  radius={20}
                  pathOptions={{
                    color: '#0F172A',
                    weight: 2,
                    fillColor: '#38BDF8',
                    fillOpacity: 0.95,
                  }}
                >
                  <Popup>
                    <div className="text-xs font-mono space-y-0.5">
                      <div className="font-bold text-sky-600">Corridor Waypoint #{wIdx + 1}</div>
                      <div>
                        {wp[0].toFixed(5)}, {wp[1].toFixed(5)}
                      </div>
                      {inspectedRoute.blocked_roads_avoided && inspectedRoute.blocked_roads_avoided.length > 0 && (
                        <div className="text-[10px] text-amber-600">
                          Bypassing hazard zones ({inspectedRoute.blocked_roads_avoided.length})
                        </div>
                      )}
                    </div>
                  </Popup>
                </Circle>
              ))}

              <Marker position={endPt} icon={shelterIcon}>
                <Popup>
                  <div className="text-xs font-mono space-y-1">
                    <div className="font-bold text-emerald-600">Safe Destination</div>
                    <div className="font-semibold">{inspectedRoute.destination_name}</div>
                    <div>
                      {endPt[0].toFixed(5)}, {endPt[1].toFixed(5)}
                    </div>
                  </div>
                </Popup>
              </Marker>
            </>
          );
        })()}

        {/* Safe Shelters Pins */}
        {showShelters &&
          shelters.map((s, idx) => {
            const sLat = s.latitude || s.lat;
            const sLon = s.longitude || s.lon;
            if (!sLat || !sLon) return null;
            return (
              <Marker key={`shelter-${idx}`} position={[sLat, sLon]} icon={shelterIcon}>
                <Popup>
                  <div className="text-xs space-y-1">
                    <div className="font-bold text-emerald-400 font-mono">🛡️ {s.name}</div>
                    <div className="text-slate-300 font-mono">Designated Assembly Shelter</div>
                    {s.capacity && (
                      <div className="text-[11px] text-slate-400">
                        Capacity: {s.current_load || 0}/{s.capacity} civilian capacity
                      </div>
                    )}
                  </div>
                </Popup>
              </Marker>
            );
          })}

        {/* Hospitals Pins */}
        {showHospitals &&
          hospitals.map((h, idx) => {
            const hLat = h.latitude || h.lat;
            const hLon = h.longitude || h.lon;
            if (!hLat || !hLon) return null;
            return (
              <Marker key={`hosp-${idx}`} position={[hLat, hLon]} icon={hospitalIcon}>
                <Popup>
                  <div className="text-xs space-y-1">
                    <div className="font-bold text-rose-400 font-mono">🏥 {h.name}</div>
                    <div className="text-slate-300">Level 1 Emergency Trauma Facility</div>
                  </div>
                </Popup>
              </Marker>
            );
          })}

        {/* Emergency Units (Fire & Police) */}
        {showEmergencyUnits && (
          <>
            {fireStations.map((f, idx) => {
              const fLat = f.latitude || f.lat;
              const fLon = f.longitude || f.lon;
              if (!fLat || !fLon) return null;
              return (
                <Marker key={`fire-${idx}`} position={[fLat, fLon]} icon={fireIcon}>
                  <Popup>
                    <div className="text-xs space-y-1">
                      <div className="font-bold text-amber-400 font-mono">🚒 {f.name}</div>
                      <div className="text-slate-300">Fire & HazMat Rescue Station</div>
                    </div>
                  </Popup>
                </Marker>
              );
            })}

            {policeStations.map((p, idx) => {
              const pLat = p.latitude || p.lat;
              const pLon = p.longitude || p.lon;
              if (!pLat || !pLon) return null;
              return (
                <Marker key={`police-${idx}`} position={[pLat, pLon]} icon={policeIcon}>
                  <Popup>
                    <div className="text-xs space-y-1">
                      <div className="font-bold text-indigo-400 font-mono">🚓 {p.name}</div>
                      <div className="text-slate-300">Perimeter Control & Escort Station</div>
                    </div>
                  </Popup>
                </Marker>
              );
            })}
          </>
        )}

        {/* Community Field Reports */}
        {communityReports.map((r) => (
          <Marker key={`rep-${r.id}`} position={[r.latitude, r.longitude]} icon={reportIcon}>
            <Popup>
              <div className="text-xs space-y-1">
                <div className="font-bold text-amber-400 font-mono">⚠️ Field Report: {r.emergency_type}</div>
                <div className="text-slate-300">{r.description}</div>
                <div className="text-[10px] text-amber-300 font-mono uppercase">Status: Unverified Citizen Report</div>
              </div>
            </Popup>
          </Marker>
        ))}
      </MapContainer>
    </div>
  );
};
