"""
AeroPlan-Agent :: /emergency routes
Triggers the LangGraph multi-agent pipeline and persists results.
Provides route recalculation, route safety evaluation, hazard state tracking,
and citizen community reporting with strict UNVERIFIED labeling.
"""
import datetime as dt
import html
import os
import re
import time
import uuid
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.database import get_db
from backend.models import db_models
from backend.models.schemas import (
    EmergencyRunRequest,
    AgentGraphResult,
    RouteRecalculateRequest,
    RouteRecalculateResponse,
    CommunityReportCreate,
    CommunityReportOut,
    RouteSafetyEvaluationRequest,
    RouteSafetyEvaluationResponse,
    HazardStateResponse,
    GeolocationCaptureRequest,
    GeolocationCaptureOut,
    FrameDetectionResponse,
    DetectionOut,
)
from backend.agents.graph import run_pipeline
from backend.services.hazard_tracker import hazard_tracker

router = APIRouter(prefix="/api/emergency", tags=["emergency"])

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
ALLOWED_EXTENSIONS = ALLOWED_IMAGE_EXTENSIONS | ALLOWED_VIDEO_EXTENSIONS
MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB


def _build_evidence_url(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    basename = os.path.basename(str(path))
    if not basename:
        return None
    return f"/api/emergency/evidence/{basename}"


def _save_frame_evidence(frame: Any, inc_id: str) -> Optional[str]:
    """Saves an in-memory OpenCV BGR frame to uploads/ for audit & alert links."""
    if frame is None:
        return None
    try:
        import cv2
        os.makedirs("uploads", exist_ok=True)
        safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", inc_id)
        out_path = f"uploads/ev_{safe_id}.jpg"
        ok = cv2.imwrite(out_path, frame)
        return out_path if ok else None
    except Exception:
        return None


def _extract_best_video_frame(video_path: str) -> Optional[str]:
    """Extracts up to 6 frames from an uploaded video and picks the strongest hazard frame."""
    try:
        import cv2
        from backend.ml import detector
        from backend.ml.labels import EMERGENCY_CLASSES, normalize_label

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return None

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        indices = (
            sorted({int(total_frames * r) for r in (0.1, 0.25, 0.4, 0.55, 0.75, 0.9)})
            if total_frames >= 6
            else list(range(min(6, max(1, total_frames))))
        )

        best_frame = None
        best_score = -1.0
        for idx in indices:
            if total_frames > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ret, frm = cap.read()
            if not ret or frm is None:
                continue
            if best_frame is None:
                best_frame = frm
            try:
                dets = detector.detect(frm) or []
                hazard_score = max(
                    (
                        float(d.get("confidence", 0.0))
                        for d in dets
                        if normalize_label(str(d.get("label", ""))) in EMERGENCY_CLASSES
                    ),
                    default=0.0,
                )
                if hazard_score > best_score:
                    best_score = hazard_score
                    best_frame = frm
            except Exception:
                pass
        cap.release()

        if best_frame is None:
            return None
        os.makedirs("uploads", exist_ok=True)
        out_path = f"uploads/video_frame_{uuid.uuid4().hex[:10]}.jpg"
        cv2.imwrite(out_path, best_frame)
        return out_path
    except Exception:
        return None

INDOOR_TRAPPED_SURVIVAL_STEPS: List[str] = [
    "Stay low to the floor below rising heat and toxic smoke.",
    "Seal door cracks, vents, and gaps with wet towels, clothing, or tape to block smoke entry.",
    "Test closed doors with the back of your hand before touching handles — do not open hot doors.",
    "Move to a room with an exterior window and signal rescuers with a flashlight or bright cloth (do not jump).",
    "Cover your nose and mouth with damp fabric and keep your phone line active for responder dispatch.",
]

SUPPORTED_REPORT_HAZARDS = {
    "fire", "smoke", "flood", "road_blocked", "blocked_road", "accident", "road_accident",
    "collapsed_building", "fallen_tree", "structural_collapse", "obstruction", "trapped", "trapped_no_exit",
}


def _validate_coordinates(lat: float, lon: float, field_name: str = "coordinates"):
    if lat is None or lon is None:
        return
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {field_name}: latitude and longitude must be valid floating-point numbers.",
        )
    if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lon_f <= 180.0):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {field_name}: latitude must be between -90 and 90, longitude between -180 and 180 (got lat={lat_f}, lon={lon_f}).",
        )


def _sanitize_text(text: str, max_len: int = 1000) -> str:
    if not text:
        return ""
    clean = html.escape(str(text).strip())
    return clean[:max_len]


def _create_hazard_sos_and_dispatch(
    hazard_label: str,
    severity: str,
    risk_score: float,
    person_count: int,
    lat: float,
    lon: float,
    incident_id: Optional[str],
    alert_phone: Optional[str],
    trapped_no_exit: bool,
    source_label: str,
    notes: Optional[str],
    db: Session,
    evidence_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Creates an active SOS record, triggers multi-channel SMS, WhatsApp & Voice Call dispatch,
    persists honest alert status records, and broadcasts WebSocket updates with cooldown deduplication.
    """
    from backend.services.alert_service import (
        dispatch_twilio_alert,
        get_emergency_dial_number,
        identify_emergency_department,
        normalize_phone_number,
        persist_alert_records,
    )
    from backend.api.routes_ws import ws_manager, emit_alert_dispatched

    target_phone = get_emergency_dial_number(alert_phone)
    explicit_phone_norm = normalize_phone_number(alert_phone) if alert_phone else ""
    mode_tag = "trapped" if trapped_no_exit else "evac"
    cache_key = f"{hazard_label}|{lat:.3f}|{lon:.3f}|{explicit_phone_norm or 'default'}|{mode_tag}"
    now_mono = time.monotonic()
    cached = _live_camera_escalation_cache.get(cache_key)
    if cached and (now_mono - cached["ts"]) < _LIVE_CAMERA_ESCALATION_COOLDOWN_SEC:
        remaining = int(round(_LIVE_CAMERA_ESCALATION_COOLDOWN_SEC - (now_mono - cached["ts"])))
        payload = dict(cached["payload"])
        payload["triggered"] = False
        payload["cooldown_active"] = True
        payload["cooldown_remaining_sec"] = max(1, remaining)
        return payload

    now_utc = dt.datetime.utcnow()
    hazard_display = hazard_label.replace("_", " ").upper()
    sos_urgency = "critical" if (trapped_no_exit or severity == "critical" or hazard_label == "fire") else "high"
    sos_category = "trapped" if trapped_no_exit else "evacuation"
    sos_notes = notes or (
        f"TRAPPED NO EXIT ({hazard_display}): User cannot safely exit hazard area. Immediate rescue dispatch requested."
        if trapped_no_exit
        else f"AUTO-ESCALATED ({source_label}): {hazard_display} detected ({person_count} person(s) observed)."
    )

    sos_req = db_models.AssistanceRequest(
        incident_id=incident_id,
        requester_name="Trapped Occupant Alert" if trapped_no_exit else f"Auto-Hazard Alert ({source_label})",
        contact=target_phone,
        latitude=lat,
        longitude=lon,
        urgency=sos_urgency,
        category=sos_category,
        condition_notes=sos_notes,
        people_count=max(1, person_count),
        evidence_path=evidence_path,
        status="pending",
    )
    db.add(sos_req)
    db.commit()
    db.refresh(sos_req)

    department = identify_emergency_department(hazard_label)
    evidence_url = _build_evidence_url(evidence_path)
    summary_msg = (
        f"{'TRAPPED NO-EXIT URGENT RESCUE' if trapped_no_exit else 'INSTANT HAZARD ALERT'}: "
        f"{hazard_display} at GPS {lat:.5f}, {lon:.5f}. People visible: {person_count}. "
        f"Risk {risk_score:.0f}/100 ({severity.upper()})."
    )
    voice_msg = (
        f"AeroGuardian A I Emergency Alert for {department}. "
        + ("Person trapped with no safe exit. " if trapped_no_exit else "")
        + f"{hazard_display} detected. {person_count} person or people affected. Dispatch responders immediately."
    )
    delivery = dispatch_twilio_alert(
        target_phone=alert_phone,
        summary=summary_msg,
        latitude=lat,
        longitude=lon,
        voice_announcement=voice_msg,
        recipient_type=source_label,
        incident_id=incident_id,
        hazard_type=hazard_label,
        severity=severity,
        evidence_url=evidence_url,
    )
    persisted_alerts = persist_alert_records(delivery["records"], emergency_id=incident_id, db=db)

    sos_payload = {
        "id": sos_req.id,
        "incident_id": sos_req.incident_id,
        "requester_name": sos_req.requester_name,
        "contact": sos_req.contact,
        "latitude": sos_req.latitude,
        "longitude": sos_req.longitude,
        "urgency": sos_req.urgency,
        "category": sos_req.category,
        "people_count": sos_req.people_count,
        "condition_notes": sos_req.condition_notes,
        "status": sos_req.status,
        "responder_id": sos_req.responder_id,
        "evidence_url": evidence_url,
        "created_at": sos_req.created_at.isoformat() if sos_req.created_at else now_utc.isoformat(),
        "updated_at": sos_req.updated_at.isoformat() if sos_req.updated_at else now_utc.isoformat(),
        "notification_delivery": delivery,
        "emergency_dial_number": target_phone,
    }
    try:
        ws_manager.broadcast_sync("assistance_request", sos_payload)
        for alert_item in persisted_alerts:
            emit_alert_dispatched(alert_item)
    except Exception:
        pass

    result_payload = {
        "triggered": True,
        "cooldown_active": False,
        "cooldown_remaining_sec": int(_LIVE_CAMERA_ESCALATION_COOLDOWN_SEC),
        "incident_id": incident_id,
        "assistance_request_id": sos_req.id,
        "sos_id": sos_req.id,
        "hazard_type": hazard_label,
        "severity": severity,
        "risk_score": risk_score,
        "people_count": person_count,
        "trapped_no_exit": trapped_no_exit,
        "target_phone": delivery.get("target_phone") or target_phone,
        "notification_delivery": delivery,
        "escalated_at": now_utc.isoformat(),
    }
    _live_camera_escalation_cache[cache_key] = {
        "ts": now_mono,
        "payload": result_payload,
    }
    return result_payload


def _finalize_pipeline_response(
    result: Dict[str, Any],
    lat: float,
    lon: float,
    alert_phone: Optional[str],
    trapped_no_exit: bool,
    source_label: str,
    db: Session,
) -> AgentGraphResult:
    """Shared finalizer for /run and /run-upload: tracks hazard, persists, triggers auto-SOS on hazard/trapped, emits WS."""
    from backend.ml.labels import EMERGENCY_CLASSES

    try:
        hazard_tracker.record_observation(
            incident_id=result.get("incident_id") or result.get("emergency_id") or "active",
            hazard_type=result.get("emergency_type", "none"),
            severity=result.get("severity", "none"),
            risk_score=result.get("risk_score", 0.0),
            affected_area_m2=result.get("affected_area_m2", 0.0),
            danger_radius_m=result.get("danger_zones", {}).get("immediate_danger_radius_m", 200.0) if result.get("danger_zones") else 200.0,
            wind_direction_deg=result.get("weather", {}).get("wind_direction_deg", 0.0) if result.get("weather") else 0.0,
            wind_speed_ms=result.get("weather", {}).get("wind_speed_ms", 0.0) if result.get("weather") else 0.0,
            is_emergency=result.get("is_true_emergency", False),
            confidence=result.get("emergency_confidence", 0.0),
        )
    except Exception:
        pass

    emergency_out = _persist(result, db)
    inc_id = result.get("incident_id") or result.get("emergency_id", "INC-LIVE")
    verification_status = result.get("verification_status") or ("CONFIRMED" if result.get("is_true_emergency") else "REJECTED")

    det_labels = {
        str(d.get("label", "")).lower().replace(" ", "_")
        for d in (result.get("detections") or result.get("raw_detections") or [])
    }
    has_hazard_cue = bool(det_labels & EMERGENCY_CLASSES) or bool(result.get("emergency_candidates")) or bool(result.get("is_true_emergency"))

    auto_sos = None
    if has_hazard_cue or trapped_no_exit:
        cands = det_labels & EMERGENCY_CLASSES
        hazard_lbl = (
            result.get("emergency_type")
            if result.get("emergency_type") not in (None, "", "none")
            else (next(iter(sorted(cands)), "fire") if cands else "trapped_no_exit")
        )
        people_cnt = int((result.get("scene_analysis") or {}).get("people_detected_count") or 1)
        sev = result.get("severity") if result.get("severity") not in (None, "", "none") else ("critical" if trapped_no_exit else "high")
        r_score = float(result.get("risk_score") or (85.0 if trapped_no_exit else 70.0))
        auto_sos = _create_hazard_sos_and_dispatch(
            hazard_label=hazard_lbl,
            severity=sev,
            risk_score=r_score,
            person_count=people_cnt,
            lat=lat,
            lon=lon,
            incident_id=inc_id,
            alert_phone=alert_phone,
            trapped_no_exit=trapped_no_exit,
            source_label=source_label,
            notes=None,
            db=db,
            evidence_path=result.get("image_path"),
        )
        auto_sos["verification_status"] = verification_status

    try:
        from backend.api.routes_ws import emit_incident_update
        ws_payload = dict(result)
        ws_payload["emergency"] = emergency_out.model_dump()
        ws_payload["verification_status"] = verification_status
        emit_incident_update(inc_id, "confirmed" if result.get("is_true_emergency") else "false_alarm", ws_payload)
    except Exception:
        pass

    response_obj = AgentGraphResult(
        emergency=emergency_out,
        reasoning_chain=result.get("reasoning_chain", []),
        alerts_dispatched=result.get("alerts_dispatched", []),
        annotated_image_base64=result.get("annotated_image_base64", ""),
        scene_analysis=result.get("scene_analysis"),
        model_status=result.get("model_status"),
        weather=result.get("weather"),
        satellite=result.get("satellite_context"),
        agent_logs=result.get("agent_logs", []),
        image_quality=result.get("image_quality"),
        danger_zones=result.get("danger_zones"),
        routes=result.get("routes", []),
        primary_route=result.get("primary_route"),
        routing_modes=result.get("routing_modes"),
        scenarios=result.get("scenarios"),
        reassessment_triggers=result.get("reassessment_triggers") or [],
        needs_reassessment=bool(result.get("needs_reassessment", False)),
        suppressed_jitter=result.get("suppressed_jitter") or [],
        reassessment_summary=result.get("reassessment_summary"),
        route_history=result.get("route_history") or [],
        verification_status=verification_status,
        trapped_no_exit=trapped_no_exit,
        auto_sos=auto_sos,
        survival_guidance=list(INDOOR_TRAPPED_SURVIVAL_STEPS) if trapped_no_exit else [],
    )
    if result.get("is_true_emergency") or trapped_no_exit:
        global _latest_active_snapshot
        _latest_active_snapshot = response_obj.model_dump()
    return response_obj


@router.post("/run", response_model=AgentGraphResult)
def run_emergency_pipeline(payload: EmergencyRunRequest, db: Session = Depends(get_db)):
    _validate_coordinates(payload.latitude, payload.longitude, "incident location")
    if payload.user_latitude is not None and payload.user_longitude is not None:
        _validate_coordinates(payload.user_latitude, payload.user_longitude, "user location")

    result = run_pipeline(
        latitude=payload.latitude,
        longitude=payload.longitude,
        source=payload.source,
        image_path=payload.image_path,
        travel_mode=payload.travel_mode or "driving",
        user_latitude=payload.user_latitude,
        user_longitude=payload.user_longitude,
        defer_external_twilio=True,
    )
    return _finalize_pipeline_response(
        result=result,
        lat=float(payload.user_latitude if payload.user_latitude is not None else payload.latitude),
        lon=float(payload.user_longitude if payload.user_longitude is not None else payload.longitude),
        alert_phone=payload.alert_phone,
        trapped_no_exit=bool(payload.trapped_no_exit),
        source_label="pipeline_run",
        db=db,
    )


@router.post("/run-upload", response_model=AgentGraphResult)
async def run_with_upload(
    latitude: float = Form(...),
    longitude: float = Form(...),
    file: UploadFile = File(...),
    travel_mode: str = Form("driving"),
    user_latitude: float = Form(None),
    user_longitude: float = Form(None),
    alert_phone: Optional[str] = Form(None),
    trapped_no_exit: bool = Form(False),
    db: Session = Depends(get_db),
):
    _validate_coordinates(latitude, longitude, "incident location")
    if user_latitude is not None and user_longitude is not None:
        _validate_coordinates(user_latitude, user_longitude, "user location")

    # 1. Validate file extension (supports photos and video clips)
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported media format '{ext}'. Allowed formats: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    # 2. Read and validate file size
    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed limit of 20MB (got {len(contents)/(1024*1024):.1f}MB).",
        )

    # 3. Sanitize filename to prevent path traversal
    safe_basename = re.sub(r"[^a-zA-Z0-9_.-]", "_", os.path.basename(file.filename or "upload.jpg"))
    os.makedirs("uploads", exist_ok=True)
    path = f"uploads/{dt.datetime.utcnow().timestamp()}_{safe_basename}"
    with open(path, "wb") as f:
        f.write(contents)

    analysis_image_path = path
    media_source = "upload"
    if ext in ALLOWED_VIDEO_EXTENSIONS:
        extracted_frame = _extract_best_video_frame(path)
        if not extracted_frame:
            raise HTTPException(
                status_code=400,
                detail="Unable to extract readable video frames from uploaded video file.",
            )
        analysis_image_path = extracted_frame
        media_source = "video_upload"

    result = run_pipeline(
        latitude=latitude,
        longitude=longitude,
        source=media_source,
        image_path=analysis_image_path,
        travel_mode=travel_mode,
        user_latitude=user_latitude,
        user_longitude=user_longitude,
        defer_external_twilio=True,
    )
    result["image_path"] = analysis_image_path
    return _finalize_pipeline_response(
        result=result,
        lat=float(user_latitude if user_latitude is not None else latitude),
        lon=float(user_longitude if user_longitude is not None else longitude),
        alert_phone=alert_phone,
        trapped_no_exit=bool(trapped_no_exit),
        source_label="video_upload_report" if ext in ALLOWED_VIDEO_EXTENSIONS else "upload_report",
        db=db,
    )


_LIVE_CAMERA_ESCALATION_COOLDOWN_SEC = 90.0
_live_camera_escalation_cache: Dict[str, Dict[str, Any]] = {}
_latest_active_snapshot: Optional[Dict[str, Any]] = None


def _select_and_dispatch_nearby_emergency(
    hazard_label: str,
    lat: float,
    lon: float,
    incident_id: str,
    assistance_request_id: str,
    pipeline_res: Dict[str, Any],
    db: Session,
) -> Dict[str, Any]:
    """
    Finds the nearest matching emergency facility (fire station, hospital, police, or rescue depot)
    from DB + OSM geospatial results and automatically creates a ResponderAssignment dispatch.
    """
    from backend.api.routes_rescue import _ensure_seed_resources
    from backend.api.routes_ws import ws_manager
    from backend.services.hazard_propagation import haversine_distance_m

    _ensure_seed_resources()

    preferred_types = {
        "fire": ("fire_station", "hospital", "police_station"),
        "smoke": ("fire_station", "hospital", "police_station"),
        "flood": ("fire_station", "police_station", "hospital"),
        "structural_collapse": ("fire_station", "hospital", "police_station"),
        "collapsed_building": ("fire_station", "hospital", "police_station"),
        "road_accident": ("hospital", "police_station", "fire_station"),
        "obstruction": ("police_station", "fire_station", "hospital"),
        "blocked_road": ("police_station", "fire_station", "hospital"),
        "fallen_tree": ("police_station", "fire_station", "hospital"),
    }.get(hazard_label, ("fire_station", "hospital", "police_station"))

    role_by_type = {
        "fire_station": ("firefighter", "Fire & Rescue Engine"),
        "hospital": ("paramedic", "ALS Trauma Ambulance"),
        "police_station": ("police", "Emergency Response Unit"),
        "shelter": ("search_and_rescue", "Civil Relief Unit"),
    }

    chosen_station: Optional[Dict[str, Any]] = None
    try:
        db_resources = db.query(db_models.EmergencyResource).all()
        candidates: List[Dict[str, Any]] = []
        for res in db_resources:
            if res.resource_type == "shelter":
                continue
            dist_m = round(haversine_distance_m(lat, lon, res.latitude, res.longitude), 1)
            candidates.append({
                "id": res.id,
                "name": res.name,
                "type": res.resource_type,
                "distance_m": dist_m,
                "contact": res.contact or "+91-80-22971500",
                "address": res.address or "",
                "latitude": res.latitude,
                "longitude": res.longitude,
            })

        for ptype in preferred_types:
            typed = [c for c in candidates if c["type"] == ptype]
            if typed:
                typed.sort(key=lambda x: x["distance_m"])
                chosen_station = typed[0]
                break

        if not chosen_station and candidates:
            candidates.sort(key=lambda x: x["distance_m"])
            chosen_station = candidates[0]
    except Exception:
        chosen_station = None

    # Fall back to OSM geospatial stations if DB resource table was empty
    if not chosen_station:
        osm_pools = {
            "fire_station": pipeline_res.get("nearby_fire_stations") or [],
            "hospital": pipeline_res.get("nearby_hospitals") or [],
            "police_station": pipeline_res.get("nearby_police_stations") or [],
        }
        for ptype in preferred_types:
            pool = osm_pools.get(ptype) or []
            if pool:
                item = pool[0]
                s_lat = float(item.get("latitude", lat))
                s_lon = float(item.get("longitude", lon))
                chosen_station = {
                    "id": item.get("id") or f"osm-{ptype}",
                    "name": item.get("name") or ptype.replace("_", " ").title(),
                    "type": ptype,
                    "distance_m": round(item.get("distance_m") or haversine_distance_m(lat, lon, s_lat, s_lon), 1),
                    "contact": item.get("contact") or "112",
                    "address": item.get("address") or "",
                    "latitude": s_lat,
                    "longitude": s_lon,
                }
                break

    if not chosen_station:
        chosen_station = {
            "id": "res-central-dispatch",
            "name": "Central Emergency Operations Unit",
            "type": preferred_types[0],
            "distance_m": 1200.0,
            "contact": "+919110816100",
            "address": "Central Dispatch",
            "latitude": lat,
            "longitude": lon,
        }

    role, unit_label = role_by_type.get(chosen_station["type"], ("firefighter", "Emergency Response Unit"))
    responder_name = f"{unit_label} · {chosen_station['name']}"
    assignment = db_models.ResponderAssignment(
        responder_id=str(chosen_station["id"]),
        responder_name=responder_name,
        role=role,
        incident_id=incident_id,
        assistance_request_id=assistance_request_id,
        status="dispatched",
        notes=(
            f"Auto-dispatched after VerificationAgent confirmation for {hazard_label.upper()} "
            f"({chosen_station['distance_m']:.0f}m from incident)."
        ),
    )
    db.add(assignment)

    sos_req = db.query(db_models.AssistanceRequest).filter(db_models.AssistanceRequest.id == assistance_request_id).first()
    if sos_req:
        sos_req.status = "dispatched"
        sos_req.responder_id = assignment.id

    db.commit()
    db.refresh(assignment)

    dispatch_payload = {
        "id": assignment.id,
        "responder_id": assignment.responder_id,
        "responder_name": assignment.responder_name,
        "unit_type": unit_label,
        "station_name": chosen_station["name"],
        "station_type": chosen_station["type"],
        "station_contact": chosen_station["contact"],
        "distance_m": chosen_station["distance_m"],
        "role": assignment.role,
        "incident_id": assignment.incident_id,
        "assistance_request_id": assignment.assistance_request_id,
        "status": assignment.status,
        "notes": assignment.notes,
        "assigned_at": assignment.assigned_at.isoformat() if assignment.assigned_at else dt.datetime.utcnow().isoformat(),
    }
    try:
        ws_manager.broadcast_sync("responder_assigned", dispatch_payload)
    except Exception:
        pass
    return dispatch_payload


def _build_live_camera_escalation(
    hazard_set: set,
    normalized_dets: List[DetectionOut],
    person_count: int,
    latitude: Optional[float],
    longitude: Optional[float],
    alert_phone: Optional[str],
    db: Session,
    trapped_no_exit: bool = False,
    raw_dets: Optional[List[Dict[str, Any]]] = None,
    frame: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Runs the full 14-agent verification & planning pipeline on live-camera hazards,
    and on confirmed/unconfirmed emergencies automatically creates an active incident,
    dispatches the nearest emergency responder unit, creates an SOS, and triggers Twilio Call + SMS.
    """
    from backend.services.alert_service import (
        get_emergency_dial_number,
        normalize_phone_number,
    )
    from backend.api.routes_ws import emit_incident_update

    settings = get_settings()
    lat = float(latitude) if latitude is not None else float(settings.DEFAULT_LAT)
    lon = float(longitude) if longitude is not None else float(settings.DEFAULT_LON)

    # Prioritize fire > smoke > flood > other hazard class
    priority_order = ("fire", "smoke", "flood", "collapsed_building", "structural_collapse", "fallen_tree", "blocked_road", "road_accident", "crowd_hazard")
    primary_hazard = next((h for h in priority_order if h in hazard_set), sorted(hazard_set)[0])

    target_phone = get_emergency_dial_number(alert_phone)
    explicit_phone_norm = normalize_phone_number(alert_phone) if alert_phone else ""
    mode_tag = "trapped" if trapped_no_exit else "evac"
    cache_key = f"{primary_hazard}|{lat:.3f}|{lon:.3f}|{explicit_phone_norm or 'default'}|{mode_tag}"
    now_mono = time.monotonic()
    cached = _live_camera_escalation_cache.get(cache_key)
    if cached and (now_mono - cached["ts"]) < _LIVE_CAMERA_ESCALATION_COOLDOWN_SEC:
        remaining = int(round(_LIVE_CAMERA_ESCALATION_COOLDOWN_SEC - (now_mono - cached["ts"])))
        payload = dict(cached["payload"])
        payload["triggered"] = False
        payload["cooldown_active"] = True
        payload["cooldown_remaining_sec"] = max(1, remaining)
        return payload

    inc_id = f"INC-CAM-{int(dt.datetime.utcnow().timestamp())}-{uuid.uuid4().hex[:6].upper()}"
    now_utc = dt.datetime.utcnow()

    precomputed = (
        [dict(d) for d in raw_dets]
        if raw_dets is not None
        else [d.model_dump() for d in normalized_dets]
    )
    pipeline_res = run_pipeline(
        latitude=lat,
        longitude=lon,
        source="live_camera_auto",
        incident_id=inc_id,
        travel_mode="driving",
        user_latitude=lat,
        user_longitude=lon,
        defer_external_twilio=True,
        frame=frame,
        precomputed_detections=precomputed,
    )

    verification_status = pipeline_res.get("verification_status") or (
        "CONFIRMED" if pipeline_res.get("is_true_emergency") else "REJECTED"
    )
    verification_notes = pipeline_res.get("verification_notes") or []

    # Respect VerificationAgent ruling when not a confirmed emergency unless user pressed Trapped SOS
    if not pipeline_res.get("is_true_emergency") and not trapped_no_exit:
        try:
            _persist(pipeline_res, db)
        except Exception:
            pass
        return {
            "triggered": False,
            "cooldown_active": False,
            "incident_id": inc_id,
            "hazard_type": primary_hazard,
            "people_count": person_count,
            "verification_status": verification_status,
            "verification_notes": verification_notes,
            "reasoning_chain": pipeline_res.get("reasoning_chain", []),
            "agent_logs": pipeline_res.get("agent_logs", []),
            "escalated_at": now_utc.isoformat(),
        }

    # Ensure pipeline outputs reflect confirmed/trapped emergency state for persistence and dispatch
    if not pipeline_res.get("is_true_emergency") and trapped_no_exit:
        pipeline_res["is_true_emergency"] = True
        pipeline_res["emergency_type"] = primary_hazard
        pipeline_res["severity"] = "critical"
        pipeline_res["risk_score"] = max(float(pipeline_res.get("risk_score") or 0.0), 85.0)

    hazard_confs = [float(d.confidence) for d in normalized_dets if d.label in hazard_set]
    max_conf = max(hazard_confs) if hazard_confs else float(pipeline_res.get("emergency_confidence") or 0.75)
    risk_score = round(float(pipeline_res.get("risk_score") or (85.0 if primary_hazard == "fire" else 74.0)), 1)
    severity = str(pipeline_res.get("severity") or ("critical" if (trapped_no_exit or primary_hazard == "fire" or risk_score >= 82.0) else "high"))
    if trapped_no_exit:
        severity = "critical"

    from backend.services.alert_service import identify_emergency_department

    resolved_hazard = pipeline_res.get("emergency_type") or primary_hazard
    evidence_path = _save_frame_evidence(frame, inc_id)
    evidence_url = _build_evidence_url(evidence_path)
    department = identify_emergency_department(resolved_hazard)

    if evidence_path:
        pipeline_res["image_path"] = evidence_path
    pipeline_res["assigned_department"] = department
    pipeline_res["response_status"] = "notified"

    emergency_out = _persist(pipeline_res, db)

    try:
        hazard_tracker.record_observation(
            incident_id=inc_id,
            hazard_type=resolved_hazard,
            severity=severity,
            risk_score=risk_score,
            affected_area_m2=float(pipeline_res.get("affected_area_m2") or 45000.0),
            danger_radius_m=float((pipeline_res.get("danger_zones") or {}).get("immediate_danger_radius_m", 200.0)),
            wind_direction_deg=float((pipeline_res.get("weather") or {}).get("wind_direction_deg", 0.0)),
            wind_speed_ms=float((pipeline_res.get("weather") or {}).get("wind_speed_ms", 0.0)),
            is_emergency=True,
            confidence=float(pipeline_res.get("emergency_confidence") or max_conf),
        )
    except Exception:
        pass

    sos_res = _create_hazard_sos_and_dispatch(
        hazard_label=resolved_hazard,
        severity=severity,
        risk_score=risk_score,
        person_count=person_count,
        lat=lat,
        lon=lon,
        incident_id=inc_id,
        alert_phone=alert_phone,
        trapped_no_exit=trapped_no_exit,
        source_label="live_camera_auto_sos",
        notes=None,
        db=db,
        evidence_path=evidence_path,
    )

    assigned_unit = _select_and_dispatch_nearby_emergency(
        hazard_label=resolved_hazard,
        lat=lat,
        lon=lon,
        incident_id=inc_id,
        assistance_request_id=sos_res["assistance_request_id"],
        pipeline_res=pipeline_res,
        db=db,
    )

    # Record auto-dispatched unit/department back onto Emergency row
    try:
        em_row = db.query(db_models.Emergency).filter(db_models.Emergency.id == inc_id).first()
        if em_row:
            em_row.assigned_department = department
            if assigned_unit and assigned_unit.get("responder_name"):
                em_row.assigned_team = assigned_unit["responder_name"]
                em_row.response_status = "assigned"
            else:
                em_row.response_status = "notified"
            db.commit()
    except Exception:
        pass

    delivery = sos_res["notification_delivery"]
    danger_zones = pipeline_res.get("danger_zones")
    weather_data = pipeline_res.get("weather")
    routes_out = [
        r.model_dump() if hasattr(r, "model_dump") else r
        for r in (pipeline_res.get("routes") or [])
    ]
    primary_route = pipeline_res.get("primary_route")
    routing_modes = pipeline_res.get("routing_modes")
    scenarios = pipeline_res.get("scenarios")

    emergency_dict = emergency_out.model_dump() if hasattr(emergency_out, "model_dump") else {
        "id": inc_id,
        "incident_id": inc_id,
        "emergency_type": pipeline_res.get("emergency_type") or primary_hazard,
        "status": "verified",
        "verification_status": verification_status,
        "is_true_emergency": True,
        "confidence": round(max_conf, 3),
        "severity": severity,
        "risk_score": risk_score,
        "latitude": lat,
        "longitude": lon,
        "source": "live_camera_auto",
        "affected_area_m2": pipeline_res.get("affected_area_m2") or 45000.0,
        "affected_population_estimate": pipeline_res.get("affected_population_estimate") or max(person_count, 1) * 15,
        "reasoning": pipeline_res.get("explanation") or "",
        "danger_zones": danger_zones,
        "routes": routes_out,
        "created_at": now_utc.isoformat(),
    }
    emergency_dict["verification_status"] = verification_status
    emergency_dict["is_true_emergency"] = True
    emergency_dict["evidence_url"] = evidence_url or emergency_dict.get("evidence_url")
    emergency_dict["assigned_department"] = department
    emergency_dict["assigned_team"] = assigned_unit.get("responder_name") if assigned_unit else emergency_dict.get("assigned_team")
    emergency_dict["response_status"] = "assigned" if assigned_unit else "notified"

    try:
        emit_incident_update(
            inc_id,
            "confirmed",
            {
                "verification_status": verification_status,
                "verification_notes": verification_notes,
                "emergency": emergency_dict,
                "primary_route": primary_route,
                "routing_modes": routing_modes,
                "danger_zones": danger_zones,
                "weather": weather_data,
                "routes": routes_out,
                "scenarios": scenarios,
                "assigned_unit": assigned_unit,
            },
        )
    except Exception:
        pass

    escalation_payload = {
        "triggered": True,
        "cooldown_active": False,
        "cooldown_remaining_sec": int(_LIVE_CAMERA_ESCALATION_COOLDOWN_SEC),
        "incident_id": inc_id,
        "assistance_request_id": sos_res["assistance_request_id"],
        "hazard_type": pipeline_res.get("emergency_type") or primary_hazard,
        "severity": severity,
        "risk_score": risk_score,
        "people_count": person_count,
        "verification_status": verification_status,
        "verification_notes": verification_notes,
        "confidence_breakdown": pipeline_res.get("confidence_breakdown"),
        "assigned_unit": assigned_unit,
        "trapped_no_exit": trapped_no_exit,
        "survival_guidance": list(INDOOR_TRAPPED_SURVIVAL_STEPS) if trapped_no_exit else [],
        "target_phone": sos_res["target_phone"],
        "department": department,
        "evidence_url": evidence_url,
        "response_status": "assigned" if assigned_unit else "notified",
        "notification_delivery": delivery,
        "emergency": emergency_dict,
        "danger_zones": danger_zones,
        "routes": routes_out,
        "primary_route": primary_route,
        "routing_modes": routing_modes,
        "scenarios": scenarios,
        "weather": weather_data,
        "reasoning_chain": pipeline_res.get("reasoning_chain", []),
        "agent_logs": pipeline_res.get("agent_logs", []),
        "escalated_at": now_utc.isoformat(),
    }
    _live_camera_escalation_cache[cache_key] = {
        "ts": now_mono,
        "payload": escalation_payload,
    }
    global _latest_active_snapshot
    _latest_active_snapshot = {
        "emergency": emergency_dict,
        "reasoning_chain": pipeline_res.get("reasoning_chain", []),
        "alerts_dispatched": pipeline_res.get("alerts_dispatched", []),
        "weather": weather_data,
        "satellite": pipeline_res.get("satellite_context"),
        "agent_logs": pipeline_res.get("agent_logs", []),
        "danger_zones": danger_zones,
        "routes": routes_out,
        "primary_route": primary_route,
        "routing_modes": routing_modes,
        "scenarios": scenarios,
        "verification_status": verification_status,
        "trapped_no_exit": trapped_no_exit,
        "auto_sos": {
            "triggered": True,
            "cooldown_active": False,
            "assistance_request_id": sos_res["assistance_request_id"],
            "target_phone": sos_res["target_phone"],
            "verification_status": verification_status,
            "trapped_no_exit": trapped_no_exit,
            "notification_delivery": delivery,
        },
        "assigned_unit": assigned_unit,
    }
    return escalation_payload


@router.post("/detect-frame", response_model=FrameDetectionResponse)
async def detect_live_frame(
    file: UploadFile = File(...),
    latitude: Optional[float] = Form(None),
    longitude: Optional[float] = Form(None),
    auto_escalate: bool = Form(True),
    alert_phone: Optional[str] = Form(None),
    trapped_no_exit: bool = Form(False),
    db: Session = Depends(get_db),
):
    """
    Real-time frame detection endpoint for live webcam preview.
    Runs backend object/hazard inference and, when hazards (fire/smoke/etc.) are
    detected with auto_escalate enabled, immediately triggers incident escalation,
    auto-SOS alert creation, and Twilio SMS/Voice dispatch with cooldown deduplication.
    """
    import cv2
    import numpy as np
    from backend.ml import detector
    from backend.ml.labels import normalize_label, PERSON_CLASSES, EMERGENCY_CLASSES

    if latitude is not None and longitude is not None:
        _validate_coordinates(latitude, longitude, "camera location")

    ext = os.path.splitext(file.filename or "frame.jpg")[1].lower()
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image format '{ext}'. Allowed formats: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="Empty frame payload.")
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"Frame exceeds maximum allowed limit of 20MB (got {len(contents)/(1024*1024):.1f}MB).",
        )

    np_arr = np.frombuffer(contents, np.uint8)
    frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(status_code=400, detail="Invalid or corrupted image frame.")

    raw_dets = detector.detect(frame) or []
    normalized_dets: List[DetectionOut] = []
    person_count = 0
    hazard_set = set()

    for d in raw_dets:
        bbox = d.get("bbox")
        if not bbox or len(bbox) < 4:
            continue
        lbl = normalize_label(str(d.get("label", "object")))
        conf = float(d.get("confidence", 0.0))
        is_person = lbl in PERSON_CLASSES or lbl == "pedestrian"
        is_hazard = lbl in EMERGENCY_CLASSES
        if is_person:
            person_count += 1
        if is_hazard:
            hazard_set.add(lbl)
        normalized_dets.append(
            DetectionOut(
                label=lbl,
                confidence=round(conf, 2),
                bbox=[float(v) for v in bbox[:4]],
            )
        )

    auto_escalation = None
    frame_note = "Preliminary visual presence cues for human review only; no injury inferred."
    if auto_escalate and (hazard_set or trapped_no_exit):
        max_hazard_conf = max((float(d.confidence) for d in normalized_dets if d.label in hazard_set), default=0.8)
        max_fire_conf = max((float(d.confidence) for d in normalized_dets if d.label == "fire"), default=0.0)
        should_escalate_now = bool(trapped_no_exit or max_hazard_conf >= 0.78 or max_fire_conf >= 0.70)
        if not should_escalate_now and hazard_set:
            streak_lat = float(latitude) if latitude is not None else 12.9716
            streak_lon = float(longitude) if longitude is not None else 77.5946
            streak_key = f"streak|{','.join(sorted(hazard_set))}|{streak_lat:.3f}|{streak_lon:.3f}"
            now_mono = time.monotonic()
            prev_streak = _live_camera_escalation_cache.get(streak_key)
            if prev_streak and (now_mono - prev_streak.get("ts", 0.0)) <= 10.0:
                count = int(prev_streak.get("count", 1)) + 1
            else:
                count = 1
            _live_camera_escalation_cache[streak_key] = {"ts": now_mono, "count": count}
            if count >= 2:
                should_escalate_now = True
            else:
                frame_note = "Preliminary visual hazard cue observed; awaiting multi-frame confirmation before auto-dispatch."

        if should_escalate_now:
            auto_escalation = _build_live_camera_escalation(
                hazard_set=hazard_set or {"trapped_no_exit"},
                normalized_dets=normalized_dets,
                person_count=person_count,
                latitude=latitude,
                longitude=longitude,
                alert_phone=alert_phone,
                db=db,
                trapped_no_exit=bool(trapped_no_exit),
                raw_dets=raw_dets,
                frame=frame,
            )

    h, w = frame.shape[:2]
    ver_status = (
        auto_escalation.get("verification_status")
        if auto_escalation
        else ("UNCONFIRMED" if hazard_set else None)
    )
    return FrameDetectionResponse(
        detections=normalized_dets,
        person_count=person_count,
        hazard_cues=sorted(hazard_set),
        frame_width=int(w),
        frame_height=int(h),
        model_status=detector.get_model_status(),
        note=frame_note,
        verification_status=ver_status,
        auto_escalation=auto_escalation,
    )


@router.post("/recalculate-route", response_model=RouteRecalculateResponse)
def recalculate_route(req: RouteRecalculateRequest):
    """
    Dynamically recalculates safe evacuation routes avoiding active hazard perimeters
    when user location, conditions, or travel mode change.
    Returns primary, alternative, fastest, and safest evacuation options.
    """
    from backend.services import osm_service, routing_service
    from backend.services.hazard_propagation import calculate_danger_zones

    origin_lat = req.user_latitude if req.user_latitude is not None else (
        req.origin_latitude if req.origin_latitude is not None else req.incident_latitude
    )
    origin_lon = req.user_longitude if req.user_longitude is not None else (
        req.origin_longitude if req.origin_longitude is not None else req.incident_longitude
    )

    _validate_coordinates(origin_lat, origin_lon, "origin location")
    _validate_coordinates(req.incident_latitude, req.incident_longitude, "incident location")

    inc_type = req.emergency_type or req.incident_type or "fire"
    danger_zones = req.danger_zones
    if not danger_zones:
        danger_zones = calculate_danger_zones(
            center_lat=req.incident_latitude,
            center_lon=req.incident_longitude,
            emergency_type=inc_type,
            severity="high",
            danger_radius_m=req.danger_radius_m or 200.0,
            wind_direction_deg=req.wind_direction_deg or 45.0,
        )

    shelters = osm_service.identify_safe_zones(origin_lat, origin_lon)
    mode = req.travel_mode or "driving"
    G = osm_service.get_road_network(origin_lat, origin_lon, network_type=mode)
    danger_r = float(danger_zones.get("immediate_danger_radius_m", req.danger_radius_m or 200.0))
    scenario_coords = (danger_zones.get("downwind_cone") or {}).get("polygon_coordinates") or (
        danger_zones.get("downwind_cone") or {}
    ).get("coordinates")

    plan = routing_service.plan_evacuation(
        G,
        origin=(origin_lat, origin_lon),
        shelters=shelters,
        travel_mode=mode,
        incident_coords=(req.incident_latitude, req.incident_longitude),
        danger_radius_m=danger_r,
        scenario_polygon_coords=scenario_coords,
        danger_zones=danger_zones,
    )

    fastest = plan.get("fastest_route") or plan.get("primary")
    safest = plan.get("safest_route") or plan.get("alternative") or plan.get("primary")

    safest_score = float((safest or {}).get("safety_score", 100.0))
    fastest_score = float((fastest or {}).get("safety_score", 100.0))
    safest_dest = (safest or plan.get("shelter") or {}).get("name") or (safest or {}).get("destination_name", "Safe Shelter")
    wind_deg = req.wind_direction_deg if req.wind_direction_deg is not None else 45.0
    triggers = [
        f"DYNAMIC_ROUTE_RECALCULATION: Evaluated {mode} corridors around GPS ({origin_lat:.4f}, {origin_lon:.4f}) avoiding {inc_type.upper()} Zone A ({danger_r:.0f}m) and {wind_deg:.0f}° downwind plume.",
    ]
    if safest and fastest and safest.get("destination_name") != fastest.get("destination_name"):
        triggers.append(
            f"SAFETY_PRIORITIZATION: Safest corridor to {safest_dest} (safety {safest_score:.0f}%) differentiated from fastest path (safety {fastest_score:.0f}%)."
        )
    suppressed_jitter = []
    reassess_summary = (
        f"Recalculated {len(plan.get('all_routes', []))} {mode} evacuation corridor(s) avoiding {inc_type} danger perimeter ({danger_r:.0f}m) and plume vector ({wind_deg:.0f}°); primary destination: {safest_dest}."
    )

    try:
        from backend.api.routes_ws import emit_reassessment_trigger
        emit_reassessment_trigger(
            "INC-ACTIVE",
            triggers,
            {
                "primary_route": plan["primary"],
                "routes": plan["all_routes"],
                "summary": reassess_summary,
                "suppressed_jitter": suppressed_jitter,
            },
        )
    except Exception:
        pass

    return RouteRecalculateResponse(
        primary_route=plan["primary"],
        alternative_routes=[plan["alternative"], plan["alternative_2"]],
        routes=plan["all_routes"],
        selected_shelter=plan["shelter"],
        danger_zones=danger_zones,
        recalculated_at=dt.datetime.utcnow().isoformat(),
        fastest_route=fastest,
        safest_route=safest,
        routing_modes=plan.get("modes"),
        reassessment_triggers=triggers,
        reassessment_summary=reassess_summary,
        suppressed_jitter=suppressed_jitter,
    )


@router.post("/evaluate-route-safety", response_model=RouteSafetyEvaluationResponse)
def evaluate_route_endpoint(req: RouteSafetyEvaluationRequest):
    """
    Evaluates an arbitrary evacuation path against active hazard perimeters and downwind plume.
    Returns status (SAFE, CAUTION, UNSAFE), score, and intersection flags.
    """
    from backend.services.hazard_propagation import evaluate_route_safety, calculate_danger_zones

    _validate_coordinates(req.incident_latitude, req.incident_longitude, "incident location")

    danger_zones = req.danger_zones
    if not danger_zones:
        danger_zones = calculate_danger_zones(
            center_lat=req.incident_latitude,
            center_lon=req.incident_longitude,
            emergency_type=req.emergency_type or "fire",
            severity="high",
            danger_radius_m=req.danger_radius_m or 200.0,
            wind_direction_deg=req.wind_direction_deg or 0.0,
        )

    eval_res = evaluate_route_safety(
        route_coords=req.route_coordinates,
        danger_zones=danger_zones,
        incident_coords=(req.incident_latitude, req.incident_longitude),
        danger_radius_m=req.danger_radius_m or float(danger_zones.get("immediate_danger_radius_m", 200.0)),
    )

    return RouteSafetyEvaluationResponse(
        status=eval_res.status,
        safety_score=float(eval_res.score),
        reason=eval_res.reason,
        min_distance_to_hazard_m=eval_res.min_distance_to_hazard_m,
        intersects_zone_a=eval_res.intersects_zone_a,
        intersects_zone_b=eval_res.intersects_zone_b,
        intersects_zone_c=eval_res.intersects_zone_c,
        intersects_plume=eval_res.intersects_plume,
        evaluated_at=dt.datetime.utcnow().isoformat(),
    )


@router.get("/hazard-state", response_model=HazardStateResponse)
def get_hazard_state():
    """
    Returns the real-time temporal tracking state of the active hazard,
    including consecutive detections, growth rate, and incident trend.
    """
    return hazard_tracker.get_state_response()


@router.post("/community-report", response_model=CommunityReportOut, status_code=201)
def create_community_report(report: CommunityReportCreate, db: Session = Depends(get_db)):
    """
    Accepts citizen incident reports, persisting them strictly as UNVERIFIED for operator verification
    while immediately triggering automatic SOS + Twilio SMS/Voice alert dispatch for reported hazards.
    """
    _validate_coordinates(report.latitude, report.longitude, "report location")

    clean_type = _sanitize_text(report.emergency_type or report.incident_type or "other", max_len=60)
    clean_desc = _sanitize_text(report.description or "", max_len=2000)
    clean_reporter = _sanitize_text(report.reported_by or "Citizen Reporter", max_len=120)
    clean_severity = _sanitize_text(report.severity or "medium", max_len=30)

    row = db_models.CommunityReport(
        incident_type=clean_type,
        description=clean_desc,
        image_path=report.image_path,
        latitude=report.latitude,
        longitude=report.longitude,
        status="unverified",
        is_verified=False,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    auto_sos = None
    delivery = None
    dial_number = None
    norm_type = clean_type.lower().replace(" ", "_")
    if norm_type in SUPPORTED_REPORT_HAZARDS or report.trapped_no_exit:
        auto_sos = _create_hazard_sos_and_dispatch(
            hazard_label=norm_type if norm_type != "other" else "trapped_no_exit",
            severity="critical" if (report.trapped_no_exit or norm_type in ("fire", "trapped_no_exit")) else clean_severity.lower(),
            risk_score=85.0 if report.trapped_no_exit else 72.0,
            person_count=1,
            lat=float(report.latitude),
            lon=float(report.longitude),
            incident_id=None,
            alert_phone=report.alert_phone,
            trapped_no_exit=bool(report.trapped_no_exit),
            source_label="community_report_auto_sos",
            notes=clean_desc or None,
            db=db,
        )
        delivery = auto_sos.get("notification_delivery")
        dial_number = auto_sos.get("target_phone")

    return CommunityReportOut(
        id=row.id,
        incident_type=row.incident_type,
        emergency_type=row.incident_type,
        description=row.description or "",
        latitude=row.latitude,
        longitude=row.longitude,
        image_path=row.image_path,
        status=row.status,
        verification_status="UNVERIFIED",
        is_verified=row.is_verified,
        reported_by=clean_reporter,
        severity=clean_severity,
        trapped_no_exit=bool(report.trapped_no_exit),
        auto_sos=auto_sos,
        notification_delivery=delivery,
        emergency_dial_number=dial_number,
        created_at=row.created_at.isoformat(),
    )


@router.get("/community-reports", response_model=List[CommunityReportOut])
def list_community_reports(limit: int = 50, db: Session = Depends(get_db)):
    rows = db.query(db_models.CommunityReport).order_by(db_models.CommunityReport.created_at.desc()).limit(limit).all()
    return [
        CommunityReportOut(
            id=r.id,
            incident_type=r.incident_type,
            emergency_type=r.incident_type,
            description=r.description or "",
            latitude=r.latitude,
            longitude=r.longitude,
            image_path=r.image_path,
            status=r.status,
            verification_status="UNVERIFIED",
            is_verified=r.is_verified,
            reported_by="Citizen Reporter",
            severity="medium",
            created_at=r.created_at.isoformat(),
        )
        for r in rows
    ]


_latest_device_geolocation = {
    "status": "awaiting_capture",
    "latitude": None,
    "longitude": None,
    "accuracy_m": None,
    "location_source": "Not configured",
    "captured_at": None,
}


@router.post("/capture-geolocation", response_model=GeolocationCaptureOut)
def capture_real_geolocation(payload: GeolocationCaptureRequest):
    """
    Captures verified real device/browser geolocation via navigator.geolocation.
    Stores coordinate metadata without silently defaulting to hardcoded demo locations.
    """
    _validate_coordinates(payload.latitude, payload.longitude, "geolocation")
    now_utc = payload.captured_at or (dt.datetime.utcnow().isoformat() + "Z")

    global _latest_device_geolocation
    _latest_device_geolocation = {
        "status": "captured",
        "latitude": round(float(payload.latitude), 6),
        "longitude": round(float(payload.longitude), 6),
        "accuracy_m": round(float(payload.accuracy_m), 1) if payload.accuracy_m is not None else None,
        "location_source": payload.location_source or "navigator.geolocation.getCurrentPosition",
        "captured_at": now_utc,
    }

    return GeolocationCaptureOut(
        status="success",
        latitude=_latest_device_geolocation["latitude"],
        longitude=_latest_device_geolocation["longitude"],
        accuracy_m=_latest_device_geolocation["accuracy_m"],
        location_source=_latest_device_geolocation["location_source"],
        captured_at=now_utc,
        reverse_geocoded_name=f"Verified GPS Fix ({payload.latitude:.4f}, {payload.longitude:.4f})",
    )


@router.get("/latest-geolocation", response_model=Dict[str, Any])
def get_latest_device_geolocation():
    """Returns the most recently captured real browser/device geolocation telemetry."""
    return _latest_device_geolocation


@router.post("/report-html")
def get_report_html(result_payload: Dict[str, Any]):
    from fastapi.responses import HTMLResponse
    from backend.utils.report_generator import generate_html_incident_report
    html_content = generate_html_incident_report(result_payload)
    return HTMLResponse(content=html_content, status_code=200)


@router.get("/latest-active")
def get_latest_active_emergency(db: Session = Depends(get_db)):
    """Returns the latest verified emergency snapshot for cross-tab Command Desk synchronization."""
    if _latest_active_snapshot:
        snap_em = _latest_active_snapshot.get("emergency") or {}
        if snap_em.get("is_true_emergency") and snap_em.get("emergency_type") not in (None, "", "none"):
            return _latest_active_snapshot

    latest = (
        db.query(db_models.Emergency)
        .filter(
            db_models.Emergency.status == "verified",
            db_models.Emergency.emergency_type.isnot(None),
            db_models.Emergency.emergency_type != "none",
        )
        .order_by(db_models.Emergency.created_at.desc())
        .first()
    )
    if not latest:
        return None

    from backend.services.hazard_propagation import calculate_danger_zones
    from backend.services import weather_service

    try:
        weather_data = weather_service.get_current_weather(latest.latitude, latest.longitude)
    except Exception:
        weather_data = {"wind_speed_ms": 3.5, "wind_direction_deg": 45.0, "condition": "Clear"}

    danger_zones = calculate_danger_zones(
        incident_lat=latest.latitude,
        incident_lon=latest.longitude,
        emergency_type=latest.emergency_type,
        severity=latest.severity,
        weather=weather_data,
        affected_area_m2=latest.affected_area_m2 or 0.0,
    )
    logs = (
        db.query(db_models.AgentLog)
        .filter(db_models.AgentLog.emergency_id == latest.id)
        .order_by(db_models.AgentLog.id.asc())
        .all()
    )
    routes = (
        db.query(db_models.Route)
        .filter(db_models.Route.emergency_id == latest.id)
        .all()
    )
    return {
        "emergency": {
            "id": latest.id,
            "incident_id": latest.id,
            "emergency_type": latest.emergency_type,
            "status": latest.status,
            "response_status": getattr(latest, "response_status", "notified") or "notified",
            "verification_status": "CONFIRMED",
            "is_true_emergency": True,
            "confidence": latest.confidence or 0.8,
            "severity": latest.severity,
            "risk_score": latest.risk_score or 0.0,
            "latitude": latest.latitude,
            "longitude": latest.longitude,
            "affected_area_m2": latest.affected_area_m2,
            "affected_population_estimate": latest.affected_population_estimate,
            "source": latest.source or "live_camera_auto",
            "reasoning": latest.reasoning or "",
            "evidence_url": _build_evidence_url(getattr(latest, "evidence_path", None)),
            "assigned_department": getattr(latest, "assigned_department", None),
            "assigned_team": getattr(latest, "assigned_team", None),
            "acknowledged_by": getattr(latest, "acknowledged_by", None),
            "acknowledged_at": latest.acknowledged_at.isoformat() if getattr(latest, "acknowledged_at", None) else None,
            "escalation_level": getattr(latest, "escalation_level", 0) or 0,
            "created_at": latest.created_at.isoformat() if latest.created_at else None,
        },
        "reasoning_chain": [],
        "alerts_dispatched": [],
        "weather": weather_data,
        "danger_zones": danger_zones,
        "routes": [
            {
                "id": r.id,
                "route_type": r.route_type,
                "algorithm": r.algorithm,
                "destination_name": r.destination_name,
                "destination_lat": r.destination_lat,
                "destination_lon": r.destination_lon,
                "distance_m": r.distance_m,
                "estimated_time_min": round((r.distance_m or 0.0) / 500.0, 1),
                "path_coordinates": r.path_coordinates or [],
                "safety_score": 85.0,
            }
            for r in routes
        ],
        "agent_logs": [
            {
                "agent_name": l.agent_name,
                "action": l.action,
                "input_summary": l.input_summary,
                "output_summary": l.output_summary,
                "duration_ms": l.duration_ms or 0.0,
            }
            for l in logs
        ],
        "verification_status": "CONFIRMED",
    }


@router.get("/evidence/{filename}")
def get_evidence_image(filename: str):
    """Serves captured camera or uploaded visual evidence safely by basename."""
    safe_name = os.path.basename(filename)
    if safe_name != filename or ".." in filename or not safe_name:
        raise HTTPException(status_code=400, detail="Invalid evidence filename.")
    file_path = os.path.abspath(os.path.join("uploads", safe_name))
    uploads_root = os.path.abspath("uploads")
    if not file_path.startswith(uploads_root) or not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="Evidence image not found.")
    return FileResponse(file_path)


@router.get("/{incident_id}/status")
def get_incident_tracking_status(incident_id: str, db: Session = Depends(get_db)):
    """
    Citizen-facing real-time response tracker showing verification, SMS/WhatsApp/Voice delivery,
    acknowledgement, department & team assignment, escalation count, and timeline steps.
    """
    em = db.query(db_models.Emergency).filter(db_models.Emergency.id == incident_id).first()
    if not em:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")

    alerts = (
        db.query(db_models.Alert)
        .filter(db_models.Alert.emergency_id == incident_id)
        .order_by(db_models.Alert.created_at.desc())
        .all()
    )
    requests = (
        db.query(db_models.AssistanceRequest)
        .filter(db_models.AssistanceRequest.incident_id == incident_id)
        .order_by(db_models.AssistanceRequest.created_at.desc())
        .all()
    )
    assignments = (
        db.query(db_models.ResponderAssignment)
        .filter(db_models.ResponderAssignment.incident_id == incident_id)
        .order_by(db_models.ResponderAssignment.assigned_at.desc())
        .all()
    )
    timeline = (
        db.query(db_models.IncidentTimeline)
        .filter(db_models.IncidentTimeline.incident_id == incident_id)
        .order_by(db_models.IncidentTimeline.timestamp.asc())
        .all()
    )

    from backend.services.alert_service import identify_emergency_department
    channel_summary: Dict[str, str] = {}
    for al in alerts:
        ch = str(al.channel).lower()
        if ch not in channel_summary:
            channel_summary[ch] = al.status

    return {
        "incident_id": em.id,
        "emergency_type": em.emergency_type,
        "status": em.status,
        "response_status": getattr(em, "response_status", None) or ("notified" if em.status == "verified" else "detected"),
        "severity": em.severity,
        "risk_score": em.risk_score,
        "latitude": em.latitude,
        "longitude": em.longitude,
        "evidence_url": _build_evidence_url(getattr(em, "evidence_path", None)),
        "assigned_department": getattr(em, "assigned_department", None) or identify_emergency_department(em.emergency_type),
        "assigned_team": getattr(em, "assigned_team", None) or (assignments[0].responder_name if assignments else None),
        "acknowledged_by": getattr(em, "acknowledged_by", None),
        "acknowledged_at": em.acknowledged_at.isoformat() if getattr(em, "acknowledged_at", None) else None,
        "escalation_level": getattr(em, "escalation_level", 0) or 0,
        "escalated_at": em.escalated_at.isoformat() if getattr(em, "escalated_at", None) else None,
        "created_at": em.created_at.isoformat() if em.created_at else None,
        "resolved_at": em.resolved_at.isoformat() if em.resolved_at else None,
        "channel_summary": channel_summary,
        "alerts": [
            {
                "id": a.id,
                "channel": a.channel,
                "recipient_type": a.recipient_type,
                "status": a.status,
                "simulated": a.simulated,
                "message": a.message,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in alerts[:20]
        ],
        "assignments": [
            {
                "id": asg.id,
                "responder_name": asg.responder_name,
                "role": asg.role,
                "status": asg.status,
                "notes": asg.notes,
                "assigned_at": asg.assigned_at.isoformat() if asg.assigned_at else None,
            }
            for asg in assignments
        ],
        "assistance_requests": [
            {
                "id": req.id,
                "requester_name": req.requester_name,
                "status": req.status,
                "urgency": req.urgency,
                "acknowledged_by": getattr(req, "acknowledged_by", None),
                "responder_id": req.responder_id,
            }
            for req in requests
        ],
        "timeline": [
            {
                "stage": e.stage,
                "agent_name": e.agent_name,
                "event_title": e.event_title,
                "description": e.description,
                "timestamp": e.timestamp.isoformat() if e.timestamp else None,
            }
            for e in timeline
        ],
    }


@router.get("/history")
def get_history(limit: int = 50, db: Session = Depends(get_db)):
    rows = (
        db.query(db_models.Emergency)
        .order_by(db_models.Emergency.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "emergency_type": r.emergency_type,
            "status": r.status,
            "response_status": getattr(r, "response_status", "detected") or "detected",
            "severity": r.severity,
            "risk_score": r.risk_score,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "source": r.source,
            "confidence": r.confidence,
            "reasoning": r.reasoning,
            "evidence_url": _build_evidence_url(getattr(r, "evidence_path", None)),
            "assigned_department": getattr(r, "assigned_department", None),
            "assigned_team": getattr(r, "assigned_team", None),
            "acknowledged_by": getattr(r, "acknowledged_by", None),
            "escalation_level": getattr(r, "escalation_level", 0) or 0,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/{incident_id}/timeline")
def get_incident_timeline(incident_id: str, db: Session = Depends(get_db)):
    """Retrieves auditable lifecycle timeline events for the incident."""
    events = (
        db.query(db_models.IncidentTimeline)
        .filter(db_models.IncidentTimeline.incident_id == incident_id)
        .order_by(db_models.IncidentTimeline.timestamp.asc())
        .all()
    )
    return [
        {
            "id": e.id,
            "incident_id": e.incident_id,
            "timestamp": e.timestamp.isoformat() if e.timestamp else None,
            "stage": e.stage,
            "agent_name": e.agent_name,
            "event_title": e.event_title,
            "description": e.description,
            "metadata_json": e.metadata_json,
        }
        for e in events
    ]


@router.get("/{incident_id}/scenarios")
def get_incident_scenarios(incident_id: str, db: Session = Depends(get_db)):
    """Retrieves predictive hazard spread scenarios (Stable, Moderate, Severe) for the incident."""
    scenarios = (
        db.query(db_models.ScenarioPrediction)
        .filter(db_models.ScenarioPrediction.incident_id == incident_id)
        .order_by(db_models.ScenarioPrediction.timestamp.desc())
        .all()
    )
    return [
        {
            "id": s.id,
            "incident_id": s.incident_id,
            "timestamp": s.timestamp.isoformat() if s.timestamp else None,
            "scenario_type": s.scenario_type,
            "wind_speed_ms": s.wind_speed_ms,
            "wind_direction_deg": s.wind_direction_deg,
            "projected_radius_m": s.projected_radius_m,
            "projected_area_m2": s.projected_area_m2,
            "estimated_spread_rate_m_min": s.estimated_spread_rate_m_min,
            "uncertainty_metrics": s.uncertainty_metrics,
            "polygon_coordinates": s.polygon_coordinates,
        }
        for s in scenarios
    ]


def _persist(result: dict, db: Session):
    from backend.models.schemas import EmergencyOut, DetectionOut, RouteOut
    from backend.services.alert_service import identify_emergency_department

    is_true = bool(result.get("is_true_emergency"))
    status = "verified" if is_true else "false_alarm"
    inc_id = result.get("incident_id") or result.get("emergency_id")
    dept = result.get("assigned_department") or (
        identify_emergency_department(result.get("emergency_type")) if is_true else None
    )
    resp_status = result.get("response_status") or ("notified" if is_true else "false_alarm")
    ev_path = result.get("image_path")
    em = db_models.Emergency(
        id=inc_id,
        emergency_type=result.get("emergency_type", "none"),
        status=status,
        response_status=resp_status,
        confidence=result.get("emergency_confidence", 0.0),
        severity=result.get("severity", "none"),
        risk_score=result.get("risk_score", 0.0),
        latitude=result.get("latitude"),
        longitude=result.get("longitude"),
        affected_area_m2=result.get("affected_area_m2"),
        affected_population_estimate=result.get("affected_population_estimate"),
        source=result.get("source", "webcam"),
        reasoning=result.get("explanation", ""),
        evidence_path=ev_path,
        assigned_department=dept,
        assigned_team=result.get("assigned_team"),
    )
    db.add(em)
    db.flush()

    for d in result.get("detections", []):
        db.add(db_models.Detection(
            emergency_id=em.id, label=d["label"], confidence=d["confidence"],
            bbox=d["bbox"], frame_source=result.get("source", "webcam"),
        ))

    weather = result.get("weather", {})
    if weather:
        db.add(db_models.WeatherSnapshot(
            latitude=result.get("latitude"), longitude=result.get("longitude"),
            temperature_c=weather.get("temperature_c"), humidity_pct=weather.get("humidity_pct"),
            wind_speed_ms=weather.get("wind_speed_ms"), rainfall_mm=weather.get("rainfall_mm"),
            visibility_m=weather.get("visibility_m"), condition=weather.get("condition"),
            raw_payload=weather.get("raw_payload"),
        ))

    routes_out = []
    routes_to_persist = result.get("routes") or []
    if not routes_to_persist:
        if result.get("primary_route"):
            routes_to_persist.append(result["primary_route"])
        if result.get("alternative_route"):
            routes_to_persist.append(result["alternative_route"])

    for r in routes_to_persist:
        if r and r.get("distance_m") is not None:
            rtype = r.get("route_type", "primary")
            dest_name = r.get("destination_name") or result.get("selected_shelter", {}).get("name", "Shelter")
            db.add(db_models.Route(
                emergency_id=em.id, route_type=rtype, algorithm=r.get("algorithm", "dijkstra"),
                origin_lat=result.get("latitude"), origin_lon=result.get("longitude"),
                destination_name=dest_name,
                destination_lat=result.get("selected_shelter", {}).get("latitude"),
                destination_lon=result.get("selected_shelter", {}).get("longitude"),
                distance_m=r.get("distance_m"), path_coordinates=r.get("path_coordinates"),
                blocked_roads_avoided=result.get("blocked_roads", []),
            ))
            dest_lat = r.get("destination_lat") or (r.get("path_coordinates")[-1][0] if r.get("path_coordinates") else result.get("selected_shelter", {}).get("latitude"))
            dest_lon = r.get("destination_lon") or (r.get("path_coordinates")[-1][1] if r.get("path_coordinates") else result.get("selected_shelter", {}).get("longitude"))
            routes_out.append(RouteOut(
                route_type=rtype, algorithm=r.get("algorithm", "dijkstra"),
                destination_name=dest_name,
                destination_lat=dest_lat,
                destination_lon=dest_lon,
                distance_m=r.get("distance_m"),
                estimated_time_min=r.get("estimated_time_min"),
                path_coordinates=r.get("path_coordinates"),
                travel_mode=r.get("travel_mode", "driving"),
                safety_score=r.get("safety_score", 100.0),
                google_maps_url=r.get("google_maps_url"),
                route_source=r.get("route_source"),
                is_simulated=r.get("is_simulated", False),
                safety_status=r.get("safety_status", "SAFE"),
                safety_audit=r.get("safety_audit"),
                strategy=r.get("strategy"),
                hazard_exposure_pct=r.get("hazard_exposure_pct"),
                downwind_plume_intersect=r.get("downwind_plume_intersect"),
            ))

    for a in result.get("alerts_dispatched", []):
        if not a.get("persisted"):
            db.add(db_models.Alert(
                emergency_id=em.id, channel=a["channel"], recipient_type=a["recipient_type"],
                message=a["message"], simulated=bool(a.get("simulated", True)), status=a.get("status", "SIMULATED"),
            ))

    for log in result.get("agent_logs", []):
        db.add(db_models.AgentLog(
            emergency_id=em.id, agent_name=log["agent_name"], action=log["action"],
            input_summary=log.get("input_summary"), output_summary=log.get("output_summary"),
            duration_ms=log.get("duration_ms"),
        ))

    # Persist Incident Timeline event
    stage_name = "confirmed" if result.get("is_true_emergency") else "false_alarm"
    db.add(db_models.IncidentTimeline(
        incident_id=em.id,
        stage=stage_name,
        agent_name="MultiAgentCoordinator",
        event_title=f"Incident {stage_name.replace('_', ' ').title()}",
        description=result.get("explanation", "")[:500] if result.get("explanation") else f"Emergency type: {em.emergency_type}",
        metadata_json={
            "severity": em.severity,
            "risk_score": em.risk_score,
            "confidence": em.confidence,
            "routes_count": len(routes_out),
            "alerts_count": len(result.get("alerts_dispatched", [])),
        },
    ))

    # Persist Scenario Predictions
    scenarios = result.get("scenarios") or {}
    for stype in ("stable", "moderate", "severe"):
        s_data = scenarios.get(stype)
        if s_data:
            db.add(db_models.ScenarioPrediction(
                incident_id=em.id,
                scenario_type=stype,
                wind_speed_ms=float(s_data.get("wind_speed_ms", 0.0)),
                wind_direction_deg=float(s_data.get("wind_direction_deg", 0.0)),
                projected_radius_m=float(s_data.get("projected_radius_m", 0.0)),
                projected_area_m2=float(s_data.get("projected_area_m2", 0.0)),
                estimated_spread_rate_m_min=float(s_data.get("estimated_spread_rate_m_min", 0.0)),
                uncertainty_metrics=s_data.get("uncertainty_metrics"),
                polygon_coordinates=s_data.get("polygon_coordinates"),
            ))

    db.commit()
    db.refresh(em)

    return EmergencyOut(
        id=em.id,
        incident_id=em.id,
        emergency_type=em.emergency_type,
        status=em.status,
        response_status=em.response_status,
        verification_status=result.get("verification_status") or ("CONFIRMED" if result.get("is_true_emergency") else "REJECTED"),
        is_true_emergency=result.get("is_true_emergency", False),
        confidence=em.confidence,
        severity=em.severity,
        risk_score=em.risk_score,
        latitude=em.latitude,
        longitude=em.longitude,
        affected_area_m2=em.affected_area_m2,
        affected_population_estimate=em.affected_population_estimate,
        reasoning=em.reasoning,
        evidence_url=_build_evidence_url(em.evidence_path),
        assigned_department=em.assigned_department,
        assigned_team=em.assigned_team,
        acknowledged_by=em.acknowledged_by,
        acknowledged_at=em.acknowledged_at.isoformat() if em.acknowledged_at else None,
        escalation_level=em.escalation_level or 0,
        created_at=em.created_at.isoformat() if em.created_at else None,
        scene_summary=result.get("scene_analysis", {}).get("scene_summary"),
        verification_notes=result.get("verification_notes", []),
        confidence_breakdown=result.get("confidence_breakdown"),
        danger_zones=result.get("danger_zones"),
        detections=[DetectionOut(label=d["label"], confidence=d["confidence"], bbox=d["bbox"])
                    for d in result.get("detections", [])],
        routes=routes_out,
    )
