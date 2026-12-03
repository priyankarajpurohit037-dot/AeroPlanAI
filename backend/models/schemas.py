"""
AeroPlan-Agent :: Pydantic request/response schemas
"""
from typing import Optional, List, Any, Dict
from pydantic import BaseModel, ConfigDict


class WeatherOut(BaseModel):
    temperature_c: float
    humidity_pct: float
    wind_speed_ms: float
    rainfall_mm: Optional[float] = 0.0
    visibility_m: Optional[float] = 10000.0
    condition: Optional[str] = "clear"


class DetectionOut(BaseModel):
    label: str
    confidence: float
    bbox: List[float]


class RouteOut(BaseModel):
    route_type: str
    algorithm: str
    destination_name: str
    destination_lat: Optional[float] = None
    destination_lon: Optional[float] = None
    distance_m: Optional[float]
    estimated_time_min: Optional[float] = None
    path_coordinates: Optional[List[List[float]]] = None
    travel_mode: Optional[str] = "driving"
    safety_score: Optional[float] = 100.0
    safety_status: Optional[str] = "SAFE"
    safety_audit: Optional[Dict[str, Any]] = None
    strategy: Optional[str] = None
    google_maps_url: Optional[str] = None
    route_source: Optional[str] = None
    is_simulated: Optional[bool] = False
    hazard_exposure_pct: Optional[float] = None
    downwind_plume_intersect: Optional[bool] = None


class EmergencyRunRequest(BaseModel):
    latitude: float
    longitude: float
    image_path: Optional[str] = None          # path to uploaded / captured frame
    source: str = "webcam"                     # webcam | upload | satellite
    travel_mode: Optional[str] = "driving"     # driving | walking
    user_latitude: Optional[float] = None
    user_longitude: Optional[float] = None
    alert_phone: Optional[str] = None
    trapped_no_exit: bool = False


class EmergencyOut(BaseModel):
    id: str
    incident_id: Optional[str] = None
    emergency_type: str
    status: str
    response_status: Optional[str] = "detected"
    verification_status: Optional[str] = None  # CONFIRMED | UNCONFIRMED | REJECTED
    is_true_emergency: Optional[bool] = False
    confidence: float
    severity: str
    risk_score: float
    latitude: Optional[float]
    longitude: Optional[float]
    affected_area_m2: Optional[float]
    affected_population_estimate: Optional[int]
    reasoning: Optional[str]
    evidence_url: Optional[str] = None
    assigned_department: Optional[str] = None
    assigned_team: Optional[str] = None
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[str] = None
    escalation_level: Optional[int] = 0
    created_at: Optional[str] = None
    scene_summary: Optional[str] = None
    verification_notes: Optional[List[str]] = []
    confidence_breakdown: Optional[Dict[str, Any]] = None
    danger_zones: Optional[Dict[str, Any]] = None
    detections: List[DetectionOut] = []
    routes: List[RouteOut] = []

    class Config:
        from_attributes = True


class CommunityReportCreate(BaseModel):
    incident_type: Optional[str] = "other"
    emergency_type: Optional[str] = None
    description: Optional[str] = ""
    latitude: float
    longitude: float
    reported_by: Optional[str] = "Citizen Reporter"
    severity: Optional[str] = "medium"
    image_path: Optional[str] = None
    alert_phone: Optional[str] = None
    trapped_no_exit: bool = False


class CommunityReportOut(BaseModel):
    id: str
    incident_type: str
    emergency_type: Optional[str] = None
    description: Optional[str] = ""
    latitude: float
    longitude: float
    image_path: Optional[str] = None
    status: str = "unverified"
    verification_status: Optional[str] = "UNVERIFIED"
    is_verified: bool = False
    reported_by: Optional[str] = "Citizen Reporter"
    severity: Optional[str] = "medium"
    trapped_no_exit: bool = False
    auto_sos: Optional[Dict[str, Any]] = None
    notification_delivery: Optional[Dict[str, Any]] = None
    emergency_dial_number: Optional[str] = None
    created_at: str

    class Config:
        from_attributes = True


class RouteRecalculateRequest(BaseModel):
    user_latitude: Optional[float] = None
    user_longitude: Optional[float] = None
    origin_latitude: Optional[float] = None
    origin_longitude: Optional[float] = None
    incident_latitude: float
    incident_longitude: float
    incident_type: Optional[str] = "fire"
    emergency_type: Optional[str] = None
    travel_mode: Optional[str] = "driving"     # driving | walking
    wind_direction_deg: Optional[float] = None
    wind_speed_ms: Optional[float] = None
    danger_radius_m: Optional[float] = 300.0
    danger_zones: Optional[Dict[str, Any]] = None


class RouteRecalculateResponse(BaseModel):
    primary_route: Optional[Dict[str, Any]] = None
    alternative_routes: List[Dict[str, Any]] = []
    routes: List[Dict[str, Any]] = []
    fastest_route: Optional[Dict[str, Any]] = None
    safest_route: Optional[Dict[str, Any]] = None
    routing_modes: Optional[Dict[str, Any]] = None
    selected_shelter: Optional[Dict[str, Any]] = None
    danger_zones: Optional[Dict[str, Any]] = None
    recalculated_at: str = ""
    reassessment_triggers: List[str] = []
    reassessment_summary: Optional[str] = None
    suppressed_jitter: List[str] = []


class RouteSafetyEvaluationRequest(BaseModel):
    path_coordinates: List[List[float]]
    incident_latitude: float
    incident_longitude: float
    danger_radius_m: Optional[float] = 120.0
    danger_zones: Optional[Dict[str, Any]] = None


class RouteSafetyEvaluationResponse(BaseModel):
    status: str
    safety_score: float
    reason: str
    intersects_zone_a: bool = False
    intersects_zone_b: bool = False
    intersects_zone_c: bool = False
    intersects_plume: bool = False
    min_distance_epicenter_m: float = 0.0
    min_distance_high_risk_m: float = 0.0


class HazardStateResponse(BaseModel):
    incident_id: Optional[str] = None
    incident_type: str = "none"
    hazard_type: Optional[str] = "none"
    latitude: float = 12.9716
    longitude: float = 77.5946
    confidence: float = 0.0
    severity: str = "none"
    risk_score: float = 0.0
    affected_area_m2: float = 0.0
    hazard_zones: Optional[Dict[str, Any]] = None
    wind_direction: float = 45.0
    weather_status: str = "LIVE"
    route_status: str = "SAFE"
    observation_count: int = 0
    consecutive_detections: int = 0
    hazard_growth_rate: float = 0.0
    growth_rate_pct: float = 0.0
    incident_trend: str = "STABLE"
    trend: str = "STABLE"
    trend_icon: str = "➡️"
    trend_disclaimer: str = ""
    is_active: bool = False
    last_updated: str = ""
    history: List[Dict[str, Any]] = []



class AgentGraphResult(BaseModel):
    model_config = {"protected_namespaces": ()}

    emergency: Optional[EmergencyOut]
    reasoning_chain: List[Dict[str, Any]] = []
    alerts_dispatched: List[Dict[str, Any]] = []
    annotated_image_base64: Optional[str] = ""
    scene_analysis: Optional[Dict[str, Any]] = None
    model_status: Optional[Dict[str, Any]] = None
    weather: Optional[Dict[str, Any]] = None
    satellite: Optional[Dict[str, Any]] = None
    agent_logs: Optional[List[Dict[str, Any]]] = []
    image_quality: Optional[Dict[str, Any]] = None
    danger_zones: Optional[Dict[str, Any]] = None
    routes: Optional[List[Dict[str, Any]]] = []
    primary_route: Optional[Dict[str, Any]] = None
    routing_modes: Optional[Dict[str, Any]] = None
    scenarios: Optional[Dict[str, Any]] = None
    reassessment_triggers: List[str] = []
    needs_reassessment: bool = False
    suppressed_jitter: List[str] = []
    reassessment_summary: Optional[str] = None
    route_history: List[Dict[str, Any]] = []
    verification_status: Optional[str] = None
    trapped_no_exit: bool = False
    auto_sos: Optional[Dict[str, Any]] = None
    survival_guidance: List[str] = []


# --- Camera Monitoring Schemas ---
class CameraCreate(BaseModel):
    name: str
    stream_type: str = "webcam"      # webcam, rtsp, file, synthetic
    stream_url: Optional[str] = "0"
    latitude: float
    longitude: float
    fps: Optional[float] = 1.0
    frame_interval_sec: Optional[float] = 2.0
    is_enabled: Optional[bool] = True


class CameraUpdate(BaseModel):
    name: Optional[str] = None
    stream_url: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    fps: Optional[float] = None
    frame_interval_sec: Optional[float] = None
    is_enabled: Optional[bool] = None
    status: Optional[str] = None


class CameraOut(BaseModel):
    id: str
    name: str
    stream_type: str
    stream_url: Optional[str] = None
    latitude: float
    longitude: float
    fps: float
    frame_interval_sec: float
    is_enabled: bool
    status: str
    last_heartbeat: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str

    class Config:
        from_attributes = True


# --- Citizen Assistance Schemas ---
class AssistanceRequestCreate(BaseModel):
    incident_id: Optional[str] = None
    requester_name: str
    contact: str
    alert_phone: Optional[str] = None
    latitude: float
    longitude: float
    urgency: Optional[str] = "medium"         # critical, high, medium, low
    category: Optional[str] = "evacuation"    # medical, trapped, evacuation, supplies
    condition_notes: Optional[str] = None
    people_count: Optional[int] = 1


class AssistanceRequestUpdate(BaseModel):
    urgency: Optional[str] = None
    status: Optional[str] = None
    responder_id: Optional[str] = None
    condition_notes: Optional[str] = None


class AssistanceRequestOut(BaseModel):
    id: str
    incident_id: Optional[str] = None
    requester_name: str
    contact: str
    latitude: float
    longitude: float
    urgency: str
    category: str
    condition_notes: Optional[str] = None
    people_count: int
    status: str
    responder_id: Optional[str] = None
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


# --- Emergency Resources & Responders ---
class EmergencyResourceCreate(BaseModel):
    name: str
    resource_type: str                        # hospital, fire_station, police_station, shelter, ambulance
    latitude: float
    longitude: float
    capacity: Optional[int] = 50
    current_load: Optional[int] = 0
    operational_status: Optional[str] = "active"
    contact: Optional[str] = None
    address: Optional[str] = None


class EmergencyResourceOut(BaseModel):
    id: str
    name: str
    resource_type: str
    latitude: float
    longitude: float
    capacity: int
    current_load: int
    operational_status: str
    contact: Optional[str] = None
    address: Optional[str] = None

    class Config:
        from_attributes = True


class ResponderAssignmentCreate(BaseModel):
    responder_id: str
    responder_name: str
    role: str = "firefighter"
    incident_id: Optional[str] = None
    assistance_request_id: Optional[str] = None
    notes: Optional[str] = None
    commander_approved: Optional[bool] = None
    send_external_alert: Optional[bool] = False
    alert_phone: Optional[str] = None


class ResponderAssignmentOut(BaseModel):
    id: str
    responder_id: str
    responder_name: str
    role: str
    incident_id: Optional[str] = None
    assistance_request_id: Optional[str] = None
    status: str
    notes: Optional[str] = None
    assigned_at: str

    class Config:
        from_attributes = True


# --- Incident Lifecycle & Audit Timeline ---
class TimelineEventCreate(BaseModel):
    incident_id: str
    stage: str
    agent_name: str
    event_title: str
    description: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None


class TimelineEventOut(BaseModel):
    id: str
    incident_id: str
    timestamp: str
    stage: str
    agent_name: str
    event_title: str
    description: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True


# --- Scenario Prediction Schemas ---
class ScenarioPredictionOut(BaseModel):
    scenario_type: str                        # stable, moderate, severe
    wind_speed_ms: float
    wind_direction_deg: float
    projected_radius_m: float
    projected_area_m2: float
    estimated_spread_rate_m_min: float
    uncertainty_metrics: Optional[Dict[str, Any]] = None
    polygon_coordinates: Optional[List[List[float]]] = None


# --- Geolocation Telemetry Schemas ---
class GeolocationCaptureRequest(BaseModel):
    latitude: float
    longitude: float
    accuracy_m: Optional[float] = None
    location_source: Optional[str] = "navigator.geolocation.getCurrentPosition"
    captured_at: Optional[str] = None


class GeolocationCaptureOut(BaseModel):
    status: str
    latitude: float
    longitude: float
    accuracy_m: Optional[float] = None
    location_source: str
    captured_at: str
    reverse_geocoded_name: Optional[str] = None


class FrameDetectionResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    detections: List[DetectionOut] = []
    person_count: int = 0
    hazard_cues: List[str] = []
    frame_width: int
    frame_height: int
    model_status: Optional[Dict[str, Any]] = None
    note: str
    verification_status: Optional[str] = None
    auto_escalation: Optional[Dict[str, Any]] = None




