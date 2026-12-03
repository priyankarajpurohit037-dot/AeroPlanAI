"""
AeroPlan-Agent :: Shared multi-agent state (LangGraph)

Every agent node reads from and writes to this single TypedDict, which is
threaded through the graph. This is the "shared memory / blackboard" the
agents reason over collaboratively.
"""
from typing import TypedDict, List, Dict, Any, Optional


class AeroPlanState(TypedDict, total=False):
    # --- inputs ---
    latitude: float
    longitude: float
    source: str                       # webcam | upload | satellite
    image_path: Optional[str]
    _frame: Optional[Any]
    _precomputed_detections: Optional[List[Dict[str, Any]]]
    user_latitude: Optional[float]
    user_longitude: Optional[float]
    travel_mode: Optional[str]        # driving | walking

    # --- Monitoring Agent outputs ---
    frame_available: bool
    weather: Dict[str, Any]
    satellite_context: Dict[str, Any]

    # --- Vision Analysis Agent outputs ---
    detections: List[Dict[str, Any]]

    # --- Verification Agent outputs ---
    is_true_emergency: bool
    verification_status: str           # CONFIRMED | UNCONFIRMED | REJECTED
    emergency_confidence: float
    emergency_type: str
    verification_notes: List[str]
    _defer_external_twilio: Optional[bool]

    # --- Risk Assessment Agent outputs ---
    severity: str                      # low | medium | high | critical
    risk_score: float
    affected_population_estimate: int
    affected_area_m2: float

    # --- Geospatial Intelligence Agent outputs ---
    nearby_hospitals: List[Dict[str, Any]]
    nearby_fire_stations: List[Dict[str, Any]]
    nearby_police_stations: List[Dict[str, Any]]
    safe_zones: List[Dict[str, Any]]
    blocked_roads: List[Any]
    danger_zones: Optional[Dict[str, Any]]

    # --- Emergency Planning Agent outputs ---
    primary_route: Dict[str, Any]
    alternative_route: Dict[str, Any]
    alternative_routes: Optional[List[Dict[str, Any]]]
    routes: Optional[List[Dict[str, Any]]]
    selected_shelter: Dict[str, Any]
    recommendations: List[str]
    dispatch_units: List[str]

    # --- Explainable AI Agent outputs ---
    reasoning_chain: List[Dict[str, Any]]
    explanation: str

    # --- Alerts ---
    alerts_dispatched: List[Dict[str, Any]]

    # --- bookkeeping ---
    agent_logs: List[Dict[str, Any]]
    emergency_id: Optional[str]
    incident_id: Optional[str]
    camera_id: Optional[str]
    camera_status: Optional[str]
    incident_stage: Optional[str]

    # --- Vision & Scene Understanding outputs ---
    raw_detections: List[Dict[str, Any]]
    scene_analysis: Dict[str, Any]
    scene_summary: Optional[str]
    emergency_candidates: List[Dict[str, Any]]
    confidence_breakdown: Dict[str, Any]
    annotated_image_base64: Optional[str]
    model_status: Dict[str, Any]
    image_quality: Optional[Dict[str, Any]]
    assistance_candidates: Optional[List[Dict[str, Any]]]

    # --- Hazard Prediction Agent outputs ---
    scenarios: Optional[Dict[str, Any]]  # stable, moderate, severe

    # --- Evacuation Planning outputs ---
    routing_modes: Optional[Dict[str, Any]]  # mode_a_shortest, mode_b_current_risk, mode_c_future_scenario

    # --- Dynamic Reassessment outputs ---
    reassessment_triggers: Optional[List[str]]
    needs_reassessment: Optional[bool]
    suppressed_jitter: Optional[List[str]]
    reassessment_summary: Optional[str]
    route_history: Optional[List[Dict[str, Any]]]

    # --- Rescue Coordination outputs ---
    rescue_priorities: Optional[List[Dict[str, Any]]]
    responder_dispatches: Optional[List[Dict[str, Any]]]
    nearby_resources: Optional[List[Dict[str, Any]]]

    # --- Notification outputs ---
    notification_status: Optional[Dict[str, Any]]

    # --- Satellite Multi-Temporal & Dynamic Tracking ---
    satellite_spread: Optional[Dict[str, Any]]
    previous_satellite_obs: Optional[Dict[str, Any]]

    # --- Route History & Geolocation Telemetry ---
    route_history: Optional[List[Dict[str, Any]]]
    geolocation_metadata: Optional[Dict[str, Any]]

