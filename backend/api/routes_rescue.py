"""
AeroPlan-Agent :: Rescue Coordination & Emergency Response Endpoints
"""
import datetime as dt
import math
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.database import get_db, get_db_session
from backend.models.db_models import AssistanceRequest, EmergencyResource, ResponderAssignment, Emergency
from backend.models.schemas import (
    AssistanceRequestCreate,
    AssistanceRequestUpdate,
    AssistanceRequestOut,
    EmergencyResourceCreate,
    EmergencyResourceOut,
    ResponderAssignmentCreate,
    ResponderAssignmentOut,
)
from backend.services.alert_service import (
    dispatch_twilio_alert,
    get_alert_channel_status,
    get_communication_mode,
    get_emergency_dial_number,
    identify_emergency_department,
    is_twilio_configured,
    persist_alert_records,
    set_communication_mode,
)

router = APIRouter(prefix="/api/rescue", tags=["rescue"])

SOS_DEDUP_WINDOW_SECONDS = 600  # 10-minute active/pending deduplication window


def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


class ExternalAlertDispatchRequest(BaseModel):
    commander_approved: bool = False
    target_phone: Optional[str] = None
    summary: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    incident_id: Optional[str] = None
    assistance_request_id: Optional[str] = None


def _ensure_seed_resources():
    """Seeds reference emergency resources in Bangalore if none exist."""
    try:
        with get_db_session() as db:
            if db.query(EmergencyResource).count() == 0:
                seeds = [
                    EmergencyResource(
                        id="res-hosp-bowring",
                        name="Bowring and Lady Curzon Hospital",
                        resource_type="hospital",
                        latitude=12.9822,
                        longitude=77.6053,
                        capacity=250,
                        current_load=85,
                        operational_status="active",
                        contact="+91-80-25591325",
                        address="Lady Curzon Rd, Shivaji Nagar, Bengaluru",
                    ),
                    EmergencyResource(
                        id="res-fire-mgroad",
                        name="Mayo Hall Fire Station (Station 01)",
                        resource_type="fire_station",
                        latitude=12.9734,
                        longitude=77.6080,
                        capacity=12,
                        current_load=4,
                        operational_status="active",
                        contact="+91-80-22971500",
                        address="MG Road, Craig Park Layout, Bengaluru",
                    ),
                    EmergencyResource(
                        id="res-police-cubbon",
                        name="Cubbon Park Police Station",
                        resource_type="police_station",
                        latitude=12.9778,
                        longitude=77.5990,
                        capacity=30,
                        current_load=8,
                        operational_status="active",
                        contact="+91-80-22942583",
                        address="Kasturba Rd, Sampangi Rama Nagar, Bengaluru",
                    ),
                    EmergencyResource(
                        id="res-shelter-kanteerava",
                        name="Kanteerava Indoor Stadium Civil Relief Shelter",
                        resource_type="shelter",
                        latitude=12.9698,
                        longitude=77.5926,
                        capacity=1500,
                        current_load=120,
                        operational_status="active",
                        contact="+91-80-22271818",
                        address="Kasturba Rd, Bengaluru",
                    ),
                ]
                db.add_all(seeds)
                db.commit()
    except Exception:
        pass


def _serialize_assistance_request(req: AssistanceRequest) -> Dict[str, Any]:
    return {
        "id": req.id,
        "incident_id": req.incident_id,
        "requester_name": req.requester_name,
        "contact": req.contact,
        "latitude": req.latitude,
        "longitude": req.longitude,
        "urgency": req.urgency,
        "category": req.category,
        "condition_notes": req.condition_notes,
        "people_count": req.people_count,
        "status": req.status,
        "responder_id": req.responder_id,
        "acknowledged_by": getattr(req, "acknowledged_by", None),
        "acknowledged_at": req.acknowledged_at.isoformat() if getattr(req, "acknowledged_at", None) else None,
        "escalation_count": getattr(req, "escalation_count", 0) or 0,
        "evidence_url": f"/api/emergency/evidence/{req.evidence_path.split('/')[-1]}" if getattr(req, "evidence_path", None) else None,
        "created_at": req.created_at.isoformat() if req.created_at else None,
        "updated_at": req.updated_at.isoformat() if req.updated_at else None,
    }


class CommunicationModeRequest(BaseModel):
    mode: str  # "simulation" | "auto" | "live"


class IncidentAcknowledgeRequest(BaseModel):
    responder_name: str = "Emergency Command Desk"
    team_name: Optional[str] = None
    department: Optional[str] = None
    notes: Optional[str] = None


class IncidentStatusUpdateRequest(BaseModel):
    response_status: str  # acknowledged | assigned | en_route | on_scene | resolved
    assigned_team: Optional[str] = None
    assigned_department: Optional[str] = None
    updated_by: Optional[str] = "Command Desk"
    notes: Optional[str] = None


class IncidentEscalateRequest(BaseModel):
    target_phone: Optional[str] = None
    reason: Optional[str] = None
    escalated_by: Optional[str] = "Auto-Escalation Monitor"


@router.get("/alert-config", response_model=Dict[str, Any])
def get_rescue_alert_config():
    """Returns safe non-secret alert configuration status across SMS, WhatsApp & Voice."""
    dial_number = get_emergency_dial_number()
    twilio_ok = is_twilio_configured()
    channels = get_alert_channel_status()
    return {
        **channels,
        "twilio_configured": twilio_ok,
        "twilio_status": "CONFIGURED" if twilio_ok else "NOT_CONFIGURED",
        "default_alert_phone_configured": bool(dial_number and dial_number != "112"),
        "default_alert_phone": dial_number,
        "emergency_dial_number": dial_number,
    }


@router.post("/alert-config/mode", response_model=Dict[str, Any])
def update_alert_communication_mode(payload: CommunicationModeRequest):
    """Switches external communications safely between 'simulation' and 'live'/'auto' modes."""
    try:
        active_mode = set_communication_mode(payload.mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "status": "updated",
        "communication_mode": active_mode,
        "channels": get_alert_channel_status(),
    }


@router.post("/alerts/dispatch", response_model=Dict[str, Any])
def dispatch_external_emergency_alert(payload: ExternalAlertDispatchRequest, db: Session = Depends(get_db)):
    """
    Responder-initiated external SMS & Voice Call dispatch via Twilio.
    Strictly enforces human commander approval prior to external alert transmission.
    """
    if payload.commander_approved is not True:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Human commander authorization required before dispatching external SMS/Voice alerts.",
        )

    settings = get_settings()
    lat = payload.latitude if payload.latitude is not None else settings.DEFAULT_LAT
    lon = payload.longitude if payload.longitude is not None else settings.DEFAULT_LON

    if payload.assistance_request_id:
        req = db.query(AssistanceRequest).filter(AssistanceRequest.id == payload.assistance_request_id).first()
        if req:
            lat = req.latitude
            lon = req.longitude

    delivery = dispatch_twilio_alert(
        target_phone=payload.target_phone,
        summary=payload.summary.strip() or "Commander-authorized emergency alert",
        latitude=lat,
        longitude=lon,
        recipient_type="commander_dispatch",
        incident_id=payload.incident_id,
    )
    persisted = persist_alert_records(delivery["records"], emergency_id=payload.incident_id, db=db)
    return {
        "status": "processed",
        "delivery": delivery,
        "alerts": persisted,
    }


@router.post("/assistance", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
def submit_assistance_request(
    payload: AssistanceRequestCreate,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Submits a citizen emergency assistance request with GPS coordinates and urgency.
    Deduplicates repeated identical SOS submissions within a 30-second window and
    triggers automated Twilio SMS/Voice alert dispatch when configured.
    """
    norm_name = payload.requester_name.strip()
    norm_contact = payload.contact.strip()
    norm_urgency = (payload.urgency or "medium").strip().lower()
    norm_category = (payload.category or "evacuation").strip().lower()
    norm_notes = (payload.condition_notes or "").strip()
    norm_people = int(payload.people_count or 1)
    lat = float(payload.latitude)
    lon = float(payload.longitude)
    dial_number = get_emergency_dial_number(payload.alert_phone)

    cutoff = dt.datetime.utcnow() - dt.timedelta(seconds=SOS_DEDUP_WINDOW_SECONDS)
    recent_active = (
        db.query(AssistanceRequest)
        .filter(
            AssistanceRequest.status.in_(["pending", "assigned", "dispatched", "en_route", "in_progress"]),
            AssistanceRequest.created_at >= cutoff,
        )
        .order_by(AssistanceRequest.created_at.desc())
        .all()
    )

    for existing in recent_active:
        same_reporter = (
            existing.requester_name.strip().lower() == norm_name.lower()
            and existing.contact.strip() == norm_contact
        )
        same_desc_and_loc = (
            bool(norm_notes)
            and (existing.condition_notes or "").strip().lower() == norm_notes.lower()
            and _haversine_meters(float(existing.latitude), float(existing.longitude), lat, lon) <= 50.0
        )
        if same_reporter or same_desc_and_loc:
            existing.updated_at = dt.datetime.utcnow()
            existing.urgency = norm_urgency
            existing.people_count = norm_people
            if norm_notes:
                existing.condition_notes = norm_notes
            db.commit()
            db.refresh(existing)
            response.status_code = status.HTTP_200_OK
            result = _serialize_assistance_request(existing)
            result["deduplicated"] = True
            result["emergency_dial_number"] = dial_number
            return result

    req = AssistanceRequest(
        incident_id=payload.incident_id,
        requester_name=norm_name,
        contact=norm_contact,
        latitude=lat,
        longitude=lon,
        urgency=norm_urgency,
        category=norm_category,
        condition_notes=norm_notes or None,
        people_count=norm_people,
        status="pending",
    )
    db.add(req)
    db.commit()
    db.refresh(req)

    # Trigger automated SMS & Voice dispatch (records SENT / FAILED / NOT_CONFIGURED honestly)
    summary = (
        f"{norm_urgency.upper()} SOS ({norm_category}) from {norm_name} "
        f"({norm_people} person{'s' if norm_people != 1 else ''})"
        + (f" — {norm_notes}" if norm_notes else "")
    )
    voice_msg = (
        f"AeroPlan AI Emergency Alert. {norm_urgency} SOS received from {norm_name}, "
        f"category {norm_category}, {norm_people} person or people. "
        f"Callback number {norm_contact}."
    )
    delivery = dispatch_twilio_alert(
        target_phone=payload.alert_phone,
        summary=summary,
        latitude=lat,
        longitude=lon,
        voice_announcement=voice_msg,
        recipient_type="sos_emergency_contact",
    )
    persist_alert_records(delivery["records"], emergency_id=req.incident_id, db=db)

    result = _serialize_assistance_request(req)
    result["deduplicated"] = False
    result["notification_delivery"] = delivery
    result["emergency_dial_number"] = dial_number

    try:
        from backend.api.routes_ws import ws_manager
        ws_manager.broadcast_sync("assistance_request", result)
    except Exception:
        pass

    return result


@router.get("/assistance", response_model=List[Dict[str, Any]])
def list_assistance_requests(
    incident_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    urgency_filter: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Retrieves assistance requests for responder triage, optionally filtered and deduplicated."""
    q = db.query(AssistanceRequest)
    if incident_id:
        q = q.filter(AssistanceRequest.incident_id == incident_id)
    if status_filter:
        sf = status_filter.strip().lower()
        if sf in ("assigned", "dispatched", "en_route"):
            q = q.filter(AssistanceRequest.status.in_(["assigned", "dispatched", "en_route"]))
        else:
            q = q.filter(AssistanceRequest.status == status_filter)
    if urgency_filter:
        q = q.filter(AssistanceRequest.urgency == urgency_filter)

    records = q.order_by(AssistanceRequest.created_at.desc()).all()
    results = []
    seen_ids = set()
    seen_signatures = set()
    for r in records:
        sig = (
            (r.requester_name or "").strip().lower(),
            (r.contact or "").strip(),
            (r.condition_notes or "").strip().lower(),
            round(float(r.latitude), 4),
            round(float(r.longitude), 4),
        )
        if r.id in seen_ids or sig in seen_signatures:
            continue
        seen_ids.add(r.id)
        seen_signatures.add(sig)
        results.append(_serialize_assistance_request(r))
    return results


@router.delete("/assistance/{request_id}")
def delete_assistance_request(request_id: str, db: Session = Depends(get_db)):
    """Deletes an assistance request and linked responder assignments (used for test/queue cleanup)."""
    req = db.query(AssistanceRequest).filter(AssistanceRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Assistance request not found.")
    db.query(ResponderAssignment).filter(ResponderAssignment.assistance_request_id == request_id).delete(
        synchronize_session=False
    )
    db.delete(req)
    db.commit()
    return {"status": "deleted", "id": request_id}


@router.patch("/assistance/{request_id}", response_model=Dict[str, Any])
def update_assistance_request(request_id: str, payload: AssistanceRequestUpdate, db: Session = Depends(get_db)):
    """Updates status or assigned responder for an assistance request."""
    req = db.query(AssistanceRequest).filter(AssistanceRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Assistance request not found.")

    if payload.urgency:
        req.urgency = payload.urgency
    if payload.status:
        req.status = payload.status
    if payload.responder_id is not None:
        req.responder_id = payload.responder_id
    if payload.condition_notes:
        req.condition_notes = payload.condition_notes

    req.updated_at = dt.datetime.utcnow()
    db.commit()
    db.refresh(req)

    return {
        "id": req.id,
        "status": req.status,
        "urgency": req.urgency,
        "responder_id": req.responder_id,
        "updated_at": req.updated_at.isoformat() if req.updated_at else None,
    }


@router.post("/responders/assign", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
def assign_responder(payload: ResponderAssignmentCreate, db: Session = Depends(get_db)):
    """Dispatches and assigns an emergency responder unit to an incident or assistance task."""
    if payload.send_external_alert and payload.commander_approved is not True:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Human commander authorization required before dispatching external SMS/Voice alerts.",
        )

    assignment = ResponderAssignment(
        responder_id=payload.responder_id,
        responder_name=payload.responder_name,
        role=payload.role,
        incident_id=payload.incident_id,
        assistance_request_id=payload.assistance_request_id,
        notes=payload.notes,
        status="dispatched",
    )
    db.add(assignment)

    settings = get_settings()
    target_lat = settings.DEFAULT_LAT
    target_lon = settings.DEFAULT_LON
    target_summary = f"Unit {payload.responder_name} dispatched ({payload.role})"

    # If linked to an assistance request, update its status to dispatched
    linked_req = None
    if payload.assistance_request_id:
        req = db.query(AssistanceRequest).filter(AssistanceRequest.id == payload.assistance_request_id).first()
        if req:
            req.status = "dispatched"
            req.responder_id = payload.responder_id
            req.acknowledged_by = req.acknowledged_by or payload.responder_name
            req.acknowledged_at = req.acknowledged_at or dt.datetime.utcnow()
            req.updated_at = dt.datetime.utcnow()
            target_lat = req.latitude
            target_lon = req.longitude
            target_summary = f"Unit {payload.responder_name} dispatched to assist {req.requester_name} ({req.category})"
            linked_req = req

    if payload.incident_id:
        em = db.query(Emergency).filter(Emergency.id == payload.incident_id).first()
        if em:
            em.assigned_team = payload.responder_name
            em.assigned_department = em.assigned_department or identify_emergency_department(em.emergency_type)
            em.acknowledged_by = em.acknowledged_by or payload.responder_name
            em.acknowledged_at = em.acknowledged_at or dt.datetime.utcnow()
            if em.response_status in (None, "", "detected", "verified", "notified", "acknowledged"):
                em.response_status = "assigned"
            if em.latitude is not None and em.longitude is not None:
                target_lat = em.latitude
                target_lon = em.longitude
            _record_timeline_event(
                db,
                incident_id=em.id,
                stage="assigned",
                actor=payload.responder_name,
                title=f"Team Assigned: {payload.responder_name}",
                desc=payload.notes or f"Dispatched {payload.role} unit.",
            )

    db.commit()
    db.refresh(assignment)
    if linked_req is not None:
        db.refresh(linked_req)
        try:
            from backend.api.routes_ws import ws_manager
            ws_manager.broadcast_sync("assistance_request", _serialize_assistance_request(linked_req))
        except Exception:
            pass
    if payload.incident_id:
        _sync_snapshot_and_broadcast(payload.incident_id, db)

    delivery = None
    if payload.send_external_alert:
        delivery = dispatch_twilio_alert(
            target_phone=payload.alert_phone,
            summary=target_summary,
            latitude=target_lat,
            longitude=target_lon,
            recipient_type="commander_dispatch",
        )
        persist_alert_records(delivery["records"], emergency_id=payload.incident_id, db=db)

    return {
        "id": assignment.id,
        "responder_id": assignment.responder_id,
        "responder_name": assignment.responder_name,
        "role": assignment.role,
        "incident_id": assignment.incident_id,
        "assistance_request_id": assignment.assistance_request_id,
        "status": assignment.status,
        "assistance_status": linked_req.status if linked_req else None,
        "notes": assignment.notes,
        "assigned_at": assignment.assigned_at.isoformat() if assignment.assigned_at else None,
        "notification_delivery": delivery,
    }


@router.get("/responders/assignments", response_model=List[Dict[str, Any]])
def list_responder_assignments(
    incident_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Lists current responder dispatches and assignments."""
    q = db.query(ResponderAssignment)
    if incident_id:
        q = q.filter(ResponderAssignment.incident_id == incident_id)

    records = q.order_by(ResponderAssignment.assigned_at.desc()).all()
    results = []
    for a in records:
        results.append({
            "id": a.id,
            "responder_id": a.responder_id,
            "responder_name": a.responder_name,
            "role": a.role,
            "incident_id": a.incident_id,
            "assistance_request_id": a.assistance_request_id,
            "status": a.status,
            "notes": a.notes,
            "assigned_at": a.assigned_at.isoformat() if a.assigned_at else None,
        })
    return results


@router.get("/resources", response_model=List[Dict[str, Any]])
def list_resources(
    resource_type: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Lists nearby hospitals, fire stations, shelters, and police stations with capacity and load."""
    _ensure_seed_resources()
    q = db.query(EmergencyResource)
    if resource_type:
        q = q.filter(EmergencyResource.resource_type == resource_type)

    records = q.all()
    results = []
    for r in records:
        results.append({
            "id": r.id,
            "name": r.name,
            "resource_type": r.resource_type,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "capacity": r.capacity,
            "current_load": r.current_load,
            "available_capacity": max(0, r.capacity - r.current_load),
            "operational_status": r.operational_status,
            "contact": r.contact,
            "address": r.address,
        })
    return results


# =========================================================================
# Incident Lifecycle: Acknowledge, Progress Update & Escalation Automation
# =========================================================================

VALID_RESPONSE_STATUSES = {"acknowledged", "assigned", "en_route", "on_scene", "resolved"}


def _record_timeline_event(
    db: Session,
    incident_id: str,
    stage: str,
    actor: str,
    title: str,
    desc: str,
):
    from backend.models.db_models import IncidentTimeline
    db.add(
        IncidentTimeline(
            incident_id=incident_id,
            stage=stage,
            agent_name=actor,
            event_title=title,
            description=desc[:500],
        )
    )


def _sync_snapshot_and_broadcast(incident_id: str, db: Session, event_name: str = "incident_progress"):
    """Updates in-memory snapshot and pushes real-time WebSocket progress to Citizen & Command Desk."""
    em = db.query(Emergency).filter(Emergency.id == incident_id).first()
    if not em:
        return None
    progress_payload = {
        "incident_id": em.id,
        "emergency_type": em.emergency_type,
        "status": em.status,
        "response_status": getattr(em, "response_status", "notified") or "notified",
        "assigned_department": getattr(em, "assigned_department", None) or identify_emergency_department(em.emergency_type),
        "assigned_team": getattr(em, "assigned_team", None),
        "acknowledged_by": getattr(em, "acknowledged_by", None),
        "acknowledged_at": em.acknowledged_at.isoformat() if getattr(em, "acknowledged_at", None) else None,
        "escalation_level": getattr(em, "escalation_level", 0) or 0,
        "escalated_at": em.escalated_at.isoformat() if getattr(em, "escalated_at", None) else None,
        "resolved_at": em.resolved_at.isoformat() if em.resolved_at else None,
    }
    try:
        from backend.api import routes_emergency
        snap = routes_emergency._latest_active_snapshot
        if snap and (snap.get("emergency") or {}).get("incident_id") == incident_id:
            snap["emergency"].update(progress_payload)
    except Exception:
        pass
    try:
        from backend.api.routes_ws import ws_manager
        ws_manager.broadcast_sync(event_name, progress_payload)
    except Exception:
        pass
    return progress_payload


@router.post("/incidents/{incident_id}/acknowledge", response_model=Dict[str, Any])
def acknowledge_incident(
    incident_id: str,
    payload: IncidentAcknowledgeRequest,
    db: Session = Depends(get_db),
):
    """Emergency team acknowledges receipt of an incident alert, stopping escalation timer."""
    em = db.query(Emergency).filter(Emergency.id == incident_id).first()
    if not em:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")

    now = dt.datetime.utcnow()
    actor = payload.responder_name.strip() or "Emergency Command Desk"
    em.acknowledged_by = actor
    em.acknowledged_at = em.acknowledged_at or now
    em.assigned_department = payload.department or em.assigned_department or identify_emergency_department(em.emergency_type)
    if payload.team_name:
        em.assigned_team = payload.team_name.strip()
    if em.response_status in (None, "", "detected", "verified", "notified"):
        em.response_status = "acknowledged"

    linked_reqs = db.query(AssistanceRequest).filter(AssistanceRequest.incident_id == incident_id).all()
    for req in linked_reqs:
        req.acknowledged_by = req.acknowledged_by or actor
        req.acknowledged_at = req.acknowledged_at or now
        if req.status == "pending":
            req.status = "acknowledged"
        req.updated_at = now

    _record_timeline_event(
        db,
        incident_id=incident_id,
        stage="acknowledged",
        actor=actor,
        title=f"Incident Acknowledged by {actor}",
        desc=payload.notes or f"Alert acknowledged for {em.assigned_department}.",
    )
    db.commit()
    progress = _sync_snapshot_and_broadcast(incident_id, db)
    return {"status": "acknowledged", "incident": progress}


@router.patch("/incidents/{incident_id}/status", response_model=Dict[str, Any])
def update_incident_response_status(
    incident_id: str,
    payload: IncidentStatusUpdateRequest,
    db: Session = Depends(get_db),
):
    """Advances an active incident's response lifecycle (assigned -> en_route -> on_scene -> resolved)."""
    norm_status = str(payload.response_status or "").strip().lower()
    if norm_status not in VALID_RESPONSE_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid response_status '{norm_status}'. Allowed: {sorted(VALID_RESPONSE_STATUSES)}",
        )

    em = db.query(Emergency).filter(Emergency.id == incident_id).first()
    if not em:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")

    now = dt.datetime.utcnow()
    actor = (payload.updated_by or "Command Desk").strip()
    em.response_status = norm_status
    em.acknowledged_by = em.acknowledged_by or actor
    em.acknowledged_at = em.acknowledged_at or now
    if payload.assigned_department:
        em.assigned_department = payload.assigned_department.strip()
    if payload.assigned_team:
        em.assigned_team = payload.assigned_team.strip()
    if norm_status == "resolved":
        em.status = "resolved"
        em.resolved_at = now

    linked_reqs = db.query(AssistanceRequest).filter(AssistanceRequest.incident_id == incident_id).all()
    mapped_req_status = "dispatched" if norm_status == "assigned" else norm_status
    for req in linked_reqs:
        req.status = mapped_req_status
        req.acknowledged_by = req.acknowledged_by or actor
        req.acknowledged_at = req.acknowledged_at or now
        req.updated_at = now

    linked_asg = db.query(ResponderAssignment).filter(ResponderAssignment.incident_id == incident_id).all()
    mapped_asg_status = "completed" if norm_status == "resolved" else ("dispatched" if norm_status == "assigned" else norm_status)
    for asg in linked_asg:
        asg.status = mapped_asg_status
        asg.updated_at = now

    _record_timeline_event(
        db,
        incident_id=incident_id,
        stage=norm_status,
        actor=actor,
        title=f"Response Status: {norm_status.replace('_', ' ').upper()}",
        desc=payload.notes or f"Updated by {actor}. Team: {em.assigned_team or em.assigned_department or 'Command Desk'}.",
    )
    db.commit()
    progress = _sync_snapshot_and_broadcast(incident_id, db)
    return {"status": "updated", "incident": progress}


def escalate_incident_record(
    em: Emergency,
    db: Session,
    target_phone: Optional[str] = None,
    reason: Optional[str] = None,
    actor: str = "Auto-Escalation Monitor",
) -> Dict[str, Any]:
    """Triggers command-desk / alternate contact fallback alerts when an incident goes unacknowledged."""
    fresh = get_settings()
    now = dt.datetime.utcnow()
    fallback = (
        target_phone
        or getattr(fresh, "ESCALATION_FALLBACK_PHONE", "")
        or getattr(fresh, "COMMAND_DESK_ALERT_PHONE", "")
        or get_emergency_dial_number()
    )
    next_level = int(getattr(em, "escalation_level", 0) or 0) + 1
    esc_reason = reason or f"Incident {em.id} unacknowledged past alert timeout — escalation level {next_level}."
    summary = f"ESCALATION L{next_level}: Unacknowledged {em.emergency_type.upper()} ({str(em.severity).upper()}) requires immediate Command Desk action."
    voice_msg = (
        f"Urgent escalation level {next_level}. Incident {em.id}, {em.emergency_type}, "
        f"has not been acknowledged. Please respond immediately."
    )
    delivery = dispatch_twilio_alert(
        target_phone=fallback,
        summary=summary,
        latitude=float(em.latitude or fresh.DEFAULT_LAT),
        longitude=float(em.longitude or fresh.DEFAULT_LON),
        voice_announcement=voice_msg,
        recipient_type="escalation_fallback",
        incident_id=em.id,
        hazard_type=em.emergency_type,
        severity=em.severity,
        evidence_url=f"/api/emergency/evidence/{em.evidence_path.split('/')[-1]}" if getattr(em, "evidence_path", None) else None,
    )
    persist_alert_records(delivery["records"], emergency_id=em.id, db=db)

    em.escalation_level = next_level
    em.escalated_at = now
    for req in db.query(AssistanceRequest).filter(AssistanceRequest.incident_id == em.id).all():
        req.escalation_count = int(getattr(req, "escalation_count", 0) or 0) + 1
        req.escalated_at = now
    _record_timeline_event(
        db,
        incident_id=em.id,
        stage="escalated",
        actor=actor,
        title=f"Escalation Level {next_level} Triggered",
        desc=esc_reason,
    )
    db.commit()
    progress = _sync_snapshot_and_broadcast(em.id, db, event_name="escalation_triggered")
    return {
        "incident_id": em.id,
        "escalation_level": next_level,
        "target_phone": delivery.get("target_phone"),
        "notification_delivery": delivery,
        "incident": progress,
    }


@router.post("/incidents/{incident_id}/escalate", response_model=Dict[str, Any])
def trigger_manual_or_test_escalation(
    incident_id: str,
    payload: Optional[IncidentEscalateRequest] = None,
    db: Session = Depends(get_db),
):
    """Escalates an active incident immediately to command desk / alternative fallback contact."""
    em = db.query(Emergency).filter(Emergency.id == incident_id).first()
    if not em:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    req_data = payload or IncidentEscalateRequest()
    return escalate_incident_record(
        em,
        db,
        target_phone=req_data.target_phone,
        reason=req_data.reason,
        actor=req_data.escalated_by or "Command Desk Escalation",
    )


def check_and_run_escalations(
    db: Session,
    timeout_seconds: Optional[float] = None,
    created_after: Optional[dt.datetime] = None,
) -> List[Dict[str, Any]]:
    """Checks verified unacknowledged emergencies exceeding timeout and escalates once per window."""
    fresh = get_settings()
    ack_timeout = float(timeout_seconds if timeout_seconds is not None else getattr(fresh, "ESCALATION_ACK_TIMEOUT_SECONDS", 45.0))
    now = dt.datetime.utcnow()
    cutoff = now - dt.timedelta(seconds=max(5.0, ack_timeout))

    q = db.query(Emergency).filter(
        Emergency.status == "verified",
        Emergency.emergency_type != "none",
        Emergency.acknowledged_at.is_(None),
        Emergency.created_at <= cutoff,
    )
    if created_after is not None:
        q = q.filter(Emergency.created_at >= created_after)

    candidates = q.all()
    triggered: List[Dict[str, Any]] = []
    for em in candidates:
        if em.response_status in ("acknowledged", "en_route", "on_scene", "resolved"):
            continue
        if em.escalated_at and (now - em.escalated_at).total_seconds() < ack_timeout:
            continue
        if int(getattr(em, "escalation_level", 0) or 0) >= 2:
            continue
        triggered.append(escalate_incident_record(em, db))
    return triggered


@router.post("/escalations/check", response_model=Dict[str, Any])
def run_escalation_check_endpoint(timeout_seconds: Optional[float] = None, db: Session = Depends(get_db)):
    """Evaluates unacknowledged active emergencies and dispatches escalation notifications if overdue."""
    triggered = check_and_run_escalations(db, timeout_seconds=timeout_seconds)
    return {
        "checked_at": dt.datetime.utcnow().isoformat(),
        "escalated_count": len(triggered),
        "escalations": triggered,
    }

