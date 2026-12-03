"""
AeroPlan-Agent :: ORM Models
Tables: emergencies, detections, weather_snapshots, routes, alerts, agent_logs
"""
import uuid
import datetime as dt
from sqlalchemy import (
    Column, String, Float, Integer, Boolean, DateTime, Text, ForeignKey, JSON
)
from sqlalchemy.orm import relationship
from backend.core.database import Base


def gen_uuid():
    return str(uuid.uuid4())


class Emergency(Base):
    __tablename__ = "emergencies"

    id = Column(String, primary_key=True, default=gen_uuid)
    emergency_type = Column(String, nullable=False)          # fire, flood, accident, ...
    status = Column(String, default="verified")               # verified, false_alarm, resolved
    response_status = Column(String, default="detected")      # detected, verified, notified, acknowledged, assigned, en_route, on_scene, resolved
    confidence = Column(Float, default=0.0)
    severity = Column(String, default="low")                  # low/medium/high/critical
    risk_score = Column(Float, default=0.0)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    affected_area_m2 = Column(Float, nullable=True)
    affected_population_estimate = Column(Integer, nullable=True)
    source = Column(String, default="webcam")                 # webcam, upload, video_upload, cctv, satellite
    reasoning = Column(Text, nullable=True)                    # explainable-AI narrative
    evidence_path = Column(String, nullable=True)              # path to saved snapshot/frame visual evidence
    assigned_department = Column(String, nullable=True)        # fire_department, ndrf, ambulance, police
    assigned_team = Column(String, nullable=True)
    acknowledged_by = Column(String, nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)
    escalated_at = Column(DateTime, nullable=True)
    escalation_level = Column(Integer, default=0)
    created_at = Column(DateTime, default=dt.datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)

    detections = relationship("Detection", back_populates="emergency", cascade="all, delete-orphan")
    routes = relationship("Route", back_populates="emergency", cascade="all, delete-orphan")
    alerts = relationship("Alert", back_populates="emergency", cascade="all, delete-orphan")
    logs = relationship("AgentLog", back_populates="emergency", cascade="all, delete-orphan")
    timeline = relationship("IncidentTimeline", back_populates="emergency", cascade="all, delete-orphan")
    scenarios = relationship("ScenarioPrediction", back_populates="emergency", cascade="all, delete-orphan")
    assistance_requests = relationship("AssistanceRequest", back_populates="emergency", cascade="all, delete-orphan")


class Detection(Base):
    __tablename__ = "detections"

    id = Column(String, primary_key=True, default=gen_uuid)
    emergency_id = Column(String, ForeignKey("emergencies.id"))
    label = Column(String, nullable=False)
    confidence = Column(Float, nullable=False)
    bbox = Column(JSON, nullable=True)                         # [x1,y1,x2,y2]
    frame_source = Column(String, default="webcam")
    created_at = Column(DateTime, default=dt.datetime.utcnow)

    emergency = relationship("Emergency", back_populates="detections")


class WeatherSnapshot(Base):
    __tablename__ = "weather_snapshots"

    id = Column(String, primary_key=True, default=gen_uuid)
    latitude = Column(Float)
    longitude = Column(Float)
    temperature_c = Column(Float)
    humidity_pct = Column(Float)
    wind_speed_ms = Column(Float)
    rainfall_mm = Column(Float, nullable=True)
    visibility_m = Column(Float, nullable=True)
    condition = Column(String, nullable=True)
    raw_payload = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=dt.datetime.utcnow)


class Route(Base):
    __tablename__ = "routes"

    id = Column(String, primary_key=True, default=gen_uuid)
    emergency_id = Column(String, ForeignKey("emergencies.id"))
    route_type = Column(String, default="primary")             # primary, alternative
    algorithm = Column(String, default="dijkstra")              # dijkstra, astar
    origin_lat = Column(Float)
    origin_lon = Column(Float)
    destination_name = Column(String)
    destination_lat = Column(Float)
    destination_lon = Column(Float)
    distance_m = Column(Float, nullable=True)
    path_coordinates = Column(JSON, nullable=True)              # list of [lat, lon]
    blocked_roads_avoided = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=dt.datetime.utcnow)

    emergency = relationship("Emergency", back_populates="routes")


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(String, primary_key=True, default=gen_uuid)
    emergency_id = Column(String, ForeignKey("emergencies.id"))
    channel = Column(String, nullable=False)                    # sms/email/dashboard/voice
    recipient_type = Column(String, nullable=False)             # police/fire/ambulance/ndrf/public
    message = Column(Text, nullable=False)
    simulated = Column(Boolean, default=True)
    status = Column(String, default="sent")
    created_at = Column(DateTime, default=dt.datetime.utcnow)

    emergency = relationship("Emergency", back_populates="alerts")


class AgentLog(Base):
    __tablename__ = "agent_logs"

    id = Column(String, primary_key=True, default=gen_uuid)
    emergency_id = Column(String, ForeignKey("emergencies.id"), nullable=True)
    agent_name = Column(String, nullable=False)
    action = Column(String, nullable=False)
    input_summary = Column(Text, nullable=True)
    output_summary = Column(Text, nullable=True)
    duration_ms = Column(Float, nullable=True)
    created_at = Column(DateTime, default=dt.datetime.utcnow)

    emergency = relationship("Emergency", back_populates="logs")


class CommunityReport(Base):
    __tablename__ = "community_reports"

    id = Column(String, primary_key=True, default=gen_uuid)
    incident_type = Column(String, nullable=False)          # fire, flood, accident, etc.
    description = Column(Text, nullable=True)
    image_path = Column(String, nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    status = Column(String, default="unverified")           # unverified, verified, rejected
    is_verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=dt.datetime.utcnow)


class Camera(Base):
    __tablename__ = "cameras"

    id = Column(String, primary_key=True, default=gen_uuid)
    name = Column(String, nullable=False)
    stream_type = Column(String, default="webcam")          # webcam, rtsp, file, synthetic
    stream_url = Column(String, nullable=True)               # e.g., rtsp://..., path/to/video.mp4, or 0
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    fps = Column(Float, default=1.0)
    frame_interval_sec = Column(Float, default=2.0)
    is_enabled = Column(Boolean, default=True)
    status = Column(String, default="idle")                  # idle, running, error, stopped
    last_heartbeat = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=dt.datetime.utcnow)
    updated_at = Column(DateTime, default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow)


class AssistanceRequest(Base):
    __tablename__ = "assistance_requests"

    id = Column(String, primary_key=True, default=gen_uuid)
    incident_id = Column(String, ForeignKey("emergencies.id"), nullable=True)
    requester_name = Column(String, nullable=False)
    contact = Column(String, nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    urgency = Column(String, default="medium")               # critical, high, medium, low
    category = Column(String, default="evacuation")          # medical, trapped, evacuation, supplies
    condition_notes = Column(Text, nullable=True)
    people_count = Column(Integer, default=1)
    status = Column(String, default="pending")               # pending, acknowledged, dispatched, en_route, on_scene, resolved, cancelled
    responder_id = Column(String, nullable=True)
    acknowledged_by = Column(String, nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)
    evidence_path = Column(String, nullable=True)
    escalation_count = Column(Integer, default=0)
    escalated_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=dt.datetime.utcnow)
    updated_at = Column(DateTime, default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow)

    emergency = relationship("Emergency", back_populates="assistance_requests")


class EmergencyResource(Base):
    __tablename__ = "emergency_resources"

    id = Column(String, primary_key=True, default=gen_uuid)
    name = Column(String, nullable=False)
    resource_type = Column(String, nullable=False)           # hospital, fire_station, police_station, shelter, ambulance
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    capacity = Column(Integer, default=50)
    current_load = Column(Integer, default=0)
    operational_status = Column(String, default="active")    # active, busy, offline
    contact = Column(String, nullable=True)
    address = Column(String, nullable=True)
    created_at = Column(DateTime, default=dt.datetime.utcnow)


class ResponderAssignment(Base):
    __tablename__ = "responder_assignments"

    id = Column(String, primary_key=True, default=gen_uuid)
    responder_id = Column(String, nullable=False)
    responder_name = Column(String, nullable=False)
    role = Column(String, default="firefighter")              # firefighter, paramedic, police, search_and_rescue
    incident_id = Column(String, ForeignKey("emergencies.id"), nullable=True)
    assistance_request_id = Column(String, ForeignKey("assistance_requests.id"), nullable=True)
    status = Column(String, default="dispatched")            # dispatched, en_route, on_scene, completed, available
    notes = Column(Text, nullable=True)
    assigned_at = Column(DateTime, default=dt.datetime.utcnow)
    updated_at = Column(DateTime, default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow)


class IncidentTimeline(Base):
    __tablename__ = "incident_timelines"

    id = Column(String, primary_key=True, default=gen_uuid)
    incident_id = Column(String, ForeignKey("emergencies.id"), nullable=False)
    timestamp = Column(DateTime, default=dt.datetime.utcnow)
    stage = Column(String, nullable=False)                   # detected, under_verification, confirmed, response_initiated, monitoring, resolved, false_alarm
    agent_name = Column(String, nullable=False)
    event_title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    metadata_json = Column(JSON, nullable=True)

    emergency = relationship("Emergency", back_populates="timeline")


class ScenarioPrediction(Base):
    __tablename__ = "scenario_predictions"

    id = Column(String, primary_key=True, default=gen_uuid)
    incident_id = Column(String, ForeignKey("emergencies.id"), nullable=False)
    timestamp = Column(DateTime, default=dt.datetime.utcnow)
    scenario_type = Column(String, nullable=False)           # stable, moderate, severe
    wind_speed_ms = Column(Float, default=0.0)
    wind_direction_deg = Column(Float, default=0.0)
    projected_radius_m = Column(Float, default=0.0)
    projected_area_m2 = Column(Float, default=0.0)
    estimated_spread_rate_m_min = Column(Float, default=0.0)
    uncertainty_metrics = Column(JSON, nullable=True)
    polygon_coordinates = Column(JSON, nullable=True)

    emergency = relationship("Emergency", back_populates="scenarios")

