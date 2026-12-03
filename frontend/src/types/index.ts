export interface Detection {
  label: string;
  confidence: number;
  bbox: [number, number, number, number]; // [x1, y1, x2, y2]
  color?: string;
}

export interface LiveAutoEscalation {
  triggered: boolean;
  cooldown_active: boolean;
  cooldown_remaining_sec?: number;
  incident_id?: string;
  assistance_request_id?: string;
  hazard_type?: string;
  severity?: string;
  risk_score?: number;
  people_count?: number;
  verification_status?: 'CONFIRMED' | 'UNCONFIRMED' | 'REJECTED' | string;
  verification_notes?: string[];
  assigned_unit?: {
    id?: string;
    responder_id?: string;
    responder_name?: string;
    unit_type?: string;
    station_name?: string;
    station_type?: string;
    station_contact?: string;
    distance_m?: number;
    status?: string;
  } | null;
  trapped_no_exit?: boolean;
  survival_guidance?: string[];
  target_phone?: string;
  department?: string;
  evidence_url?: string | null;
  response_status?: string;
  notification_delivery?: NotificationDeliveryResult;
  emergency?: EmergencyData;
  danger_zones?: DangerZones;
  routes?: RouteItem[];
  primary_route?: RouteItem;
  routing_modes?: RoutingModes;
  scenarios?: Record<string, ScenarioPrediction>;
  weather?: WeatherContext;
  reasoning_chain?: Array<{
    step: number;
    agent: string;
    finding: string;
    confidence: number;
    timestamp?: string;
  }>;
  agent_logs?: AgentLog[];
  escalated_at?: string;
}

export interface FrameDetectionResult {
  detections: Detection[];
  person_count: number;
  hazard_cues: string[];
  frame_width: number;
  frame_height: number;
  model_status?: {
    vision_weights: string;
    device: string;
    detector: string;
    heuristic_fallback: boolean;
  };
  note: string;
  auto_escalation?: LiveAutoEscalation | null;
  verification_status?: 'CONFIRMED' | 'UNCONFIRMED' | 'REJECTED' | string;
}

export interface WeatherContext {
  status: string;
  provider?: string;
  source?: string;
  temperature_c?: number;
  humidity_pct?: number;
  wind_speed_ms?: number;
  wind_direction_deg?: number;
  rainfall_mm?: number;
  condition?: string;
  source_provenance?: string;
}

export interface SatelliteContext {
  data_source: string;
  provenance: string;
  is_realtime_feed: boolean;
  revisit_interval_hours: number;
  query_coordinates: { latitude: number; longitude: number };
  query_timestamp: string;
  hotspot_count: number;
  available: boolean;
  spread_analysis?: {
    spread_detected: boolean;
    growth_rate_pct: number;
    spread_rate_m_min: number;
    expansion_heading_deg: number;
    confidence: number;
    method: string;
    provenance: string;
  };
  observation_summary: string;
}

export interface DangerZones {
  immediate_danger_radius_m: number;
  high_risk_radius_m: number;
  caution_radius_m: number;
  plume_spread_angle_deg?: number;
  plume_length_m?: number;
  downwind_bearing_deg?: number;
  plume_polygon_coordinates?: [number, number][];
  downwind_cone?: {
    active?: boolean;
    bearing_deg?: number;
    distance_m?: number;
    spread_deg?: number;
    polygon_coordinates?: [number, number][];
    coordinates?: [number, number][];
  };
}

export interface RouteItem {
  id?: string;
  route_type: string;
  strategy?: string;
  travel_mode?: 'driving' | 'walking' | string;
  distance_m: number;
  estimated_time_min: number;
  safety_status: 'SAFE' | 'CAUTION' | 'UNSAFE';
  safety_score: number;
  destination_name: string;
  destination_lat: number;
  destination_lon: number;
  path_coordinates: [number, number][];
  blocked_roads_avoided?: string[];
  google_maps_url?: string;
  hazard_exposure_pct?: number;
  downwind_plume_intersect?: boolean;
}

export interface RoutingModes {
  mode_a_shortest?: RouteItem;
  mode_b_current_risk?: RouteItem;
  mode_c_future_scenario?: RouteItem;
}

export interface EmergencyData {
  incident_id: string;
  emergency_id?: string;
  emergency_type: string;
  severity: 'low' | 'medium' | 'high' | 'critical' | 'none';
  risk_score: number;
  confidence: number;
  verification_status?: 'CONFIRMED' | 'UNCONFIRMED' | 'REJECTED' | string;
  is_true_emergency: boolean;
  response_status?: string;
  latitude: number;
  longitude: number;
  affected_area_m2?: number;
  affected_population_estimate?: number;
  source: string;
  reasoning?: string;
  evidence_url?: string | null;
  assigned_department?: string | null;
  assigned_team?: string | null;
  acknowledged_by?: string | null;
  acknowledged_at?: string | null;
  escalation_level?: number;
  created_at?: string | null;
  routes?: RouteItem[];
  danger_zones?: DangerZones;
  nearby_shelters?: Array<{ name: string; latitude?: number; longitude?: number; lat?: number; lon?: number; capacity?: number; current_load?: number; distance_m?: number }>;
  nearby_hospitals?: Array<{ name: string; latitude?: number; longitude?: number; lat?: number; lon?: number; capacity?: number; current_load?: number; distance_m?: number }>;
  nearby_fire_stations?: Array<{ name: string; latitude?: number; longitude?: number; lat?: number; lon?: number }>;
  nearby_police_stations?: Array<{ name: string; latitude?: number; longitude?: number; lat?: number; lon?: number }>;
}

export interface ScenarioPrediction {
  scenario_type: 'stable' | 'moderate' | 'severe';
  label: string;
  projected_radius_m: number;
  projected_area_m2: number;
  estimated_spread_rate_m_min: number;
  growth_multiplier: number;
  wind_speed_ms: number;
  wind_direction_deg: number;
  polygon_coordinates?: [number, number][];
  uncertainty_metrics?: {
    confidence_level_pct: number;
    radius_margin_m: number;
    assumptions: string[];
  };
}

export interface AgentLog {
  agent_name: string;
  action: string;
  input_summary: string;
  output_summary: string;
  duration_ms: number;
}

export interface AgentGraphResult {
  emergency: EmergencyData;
  reasoning_chain: Array<{ step: number; agent: string; finding: string; confidence: number; timestamp?: string }>;
  alerts_dispatched: Array<{ id?: string; channel: string; recipient_type: string; message: string; simulated: boolean; status: string; sent_at?: string }>;
  annotated_image_base64?: string;
  scene_analysis?: {
    people_detected_count?: number;
    vehicles_detected_count?: number;
    multivehicle_collision_detected?: boolean;
    flood_coverage_ratio?: number;
    preliminary_welfare_assistance_locations?: Array<{ description: string; bbox: number[] }>;
    spatial_summary?: string;
  };
  model_status?: {
    vision_weights: string;
    device: string;
    detector: string;
    heuristic_fallback: boolean;
  };
  weather?: WeatherContext;
  satellite?: SatelliteContext;
  agent_logs?: AgentLog[];
  danger_zones?: DangerZones;
  routes?: RouteItem[];
  primary_route?: RouteItem;
  routing_modes?: RoutingModes;
  scenarios?: {
    stable?: ScenarioPrediction;
    moderate?: ScenarioPrediction;
    severe?: ScenarioPrediction;
  };
  reassessment_triggers?: string[];
  needs_reassessment?: boolean;
  suppressed_jitter?: string[];
  reassessment_summary?: string;
  verification_status?: 'CONFIRMED' | 'UNCONFIRMED' | 'REJECTED' | string;
  trapped_no_exit?: boolean;
  auto_sos?: {
    triggered: boolean;
    cooldown_active: boolean;
    assistance_request_id?: string;
    sos_id?: string;
    target_phone?: string;
    verification_status?: string;
    trapped_no_exit?: boolean;
    notification_delivery?: NotificationDeliveryResult;
  } | null;
  survival_guidance?: string[];
  route_history?: Array<{
    archived_at: string;
    trigger_reasons: string[];
    route_summary: Partial<RouteItem> & { destination?: string };
  }>;
}

export interface NotificationChannelStatus {
  status: 'SENT' | 'FAILED' | 'NOT_CONFIGURED' | 'SIMULATED' | 'BLOCKED_SHORTCODE' | string;
  twilio_status?: 'SENT' | 'FAILED' | 'TWILIO_NOT_CONFIGURED' | 'SIMULATED' | string;
  provider?: string;
  error_reason?: string | null;
  sid?: string | null;
}

export interface NotificationDeliveryResult {
  target_phone?: string | null;
  target_phone_configured?: boolean;
  configured: boolean;
  simulation_mode?: boolean;
  department?: string;
  timestamp?: string;
  missing_credentials?: string[];
  sms: NotificationChannelStatus;
  whatsapp?: NotificationChannelStatus;
  voice_call: NotificationChannelStatus;
}

export interface IncidentTrackingStatus {
  incident_id: string;
  emergency_type: string;
  status: string;
  response_status: string;
  severity: string;
  risk_score: number;
  latitude?: number;
  longitude?: number;
  evidence_url?: string | null;
  assigned_department?: string | null;
  assigned_team?: string | null;
  acknowledged_by?: string | null;
  acknowledged_at?: string | null;
  escalation_level: number;
  escalated_at?: string | null;
  created_at?: string | null;
  resolved_at?: string | null;
  channel_summary: Record<string, string>;
  alerts: AlertLogItem[];
  assignments: Array<{
    id: string;
    responder_name: string;
    role: string;
    status: string;
    notes?: string;
    assigned_at?: string;
  }>;
  timeline: Array<{
    stage: string;
    agent_name: string;
    event_title: string;
    description?: string;
    timestamp?: string;
  }>;
}

export interface AlertLogItem {
  id: string;
  emergency_id?: string | null;
  channel: string;
  recipient_type: string;
  message: string;
  simulated: boolean;
  status: string;
  created_at: string;
}

export interface AssistanceRequest {
  id: string;
  incident_id?: string;
  requester_name: string;
  contact: string;
  latitude: number;
  longitude: number;
  urgency: 'critical' | 'high' | 'medium' | 'low';
  category: 'medical' | 'trapped' | 'evacuation' | 'supplies';
  people_count: number;
  condition_notes?: string;
  status: 'pending' | 'assigned' | 'dispatched' | 'en_route' | 'in_progress' | 'resolved';
  responder_id?: string;
  created_at: string;
  updated_at?: string;
  deduplicated?: boolean;
  notification_delivery?: NotificationDeliveryResult;
  emergency_dial_number?: string;
}

export interface Camera {
  id: string;
  name: string;
  stream_type: 'webcam' | 'rtsp' | 'file' | 'synthetic';
  stream_url?: string;
  latitude: number;
  longitude: number;
  fps: number;
  frame_interval_sec: number;
  is_enabled: boolean;
  status:
    | 'idle'
    | 'starting'
    | 'running'
    | 'active'
    | 'reconnecting'
    | 'error'
    | 'stopped'
    | 'failed'
    | 'not_configured';
  last_heartbeat?: string;
  error_message?: string;
  person_count?: number;
  hazard_cues?: string[];
  created_at: string;
}

export interface CommunityReport {
  id: string;
  emergency_type: string;
  description: string;
  latitude: number;
  longitude: number;
  reported_by: string;
  verification_status: 'UNVERIFIED';
  created_at: string;
}

export interface SystemHealth {
  status: 'healthy' | 'degraded';
  timestamp: string;
  subsystems: Record<string, { status: string; detail?: string }>;
}

export interface MapLayerState {
  showZones: boolean;
  showPlume: boolean;
  showModeA: boolean;
  showModeB: boolean;
  showModeC: boolean;
  showShelters: boolean;
  showHospitals: boolean;
  showSatelliteSpread: boolean;
  activeScenarioView: 'none' | 'stable' | 'moderate' | 'severe';
  showCommunityReports: boolean;
}

export interface AgentDescriptor {
  id: number;
  name: string;
  code: string;
  domain: string;
  roleDescription: string;
  status: 'idle' | 'running' | 'completed' | 'bypassed' | 'warning';
  icon: string;
}
