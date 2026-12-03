"""
AeroPlan-Agent :: Rescue Coordination Agent (Agent 12)

Coordinates triage, emergency resource allocation, and responder assignments:
- Prioritizes citizen assistance requests based on verified incident evidence and urgency.
- Cross-references nearby emergency facilities (hospitals, fire stations, police, shelters).
- Assesses real-time facility load versus remaining operational capacity.
- Generates recommended responder unit assignments (e.g., HazMat fire crew, trauma paramedic).
"""
import time
import logging
from typing import Dict, Any, List
from backend.agents.state import AeroPlanState
from backend.core.database import get_db_session
from backend.models.db_models import AssistanceRequest, EmergencyResource
from backend.services.hazard_propagation import haversine_distance_m

logger = logging.getLogger("aeroplan.agent.rescue_coordination")

URGENCY_PRIORITY = {
    "critical": 1,
    "high": 2,
    "medium": 3,
    "low": 4,
}


def rescue_coordination_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()
    lat, lon = float(state["latitude"]), float(state["longitude"])
    inc_id = state.get("incident_id")
    severity = state.get("severity", "medium")
    emergency_type = state.get("emergency_type", "fire")

    # 1. Fetch assistance requests associated with incident or nearby
    prioritized_requests = []
    try:
        with get_db_session() as db:
            q = db.query(AssistanceRequest)
            if inc_id:
                q = q.filter(
                    (AssistanceRequest.incident_id == inc_id) | (AssistanceRequest.incident_id.is_(None))
                )
            reqs = q.all()

            for r in reqs:
                dist = haversine_distance_m(lat, lon, r.latitude, r.longitude)
                if dist <= 3000.0:  # within 3km of incident
                    prioritized_requests.append({
                        "id": r.id,
                        "requester_name": r.requester_name,
                        "contact": r.contact,
                        "urgency": r.urgency,
                        "priority_rank": URGENCY_PRIORITY.get(r.urgency.lower(), 3),
                        "category": r.category,
                        "people_count": r.people_count,
                        "distance_m": round(dist, 1),
                        "status": r.status,
                    })
    except Exception as e:
        logger.debug(f"Rescue coordination DB query exception: {e}")

    # Sort by urgency priority rank (1 = critical, 4 = low) then by proximity
    prioritized_requests.sort(key=lambda x: (x["priority_rank"], x["distance_m"]))

    # 2. Correlate nearby emergency infrastructure
    nearby_resources = []
    try:
        with get_db_session() as db:
            resources = db.query(EmergencyResource).all()
            for res in resources:
                d = haversine_distance_m(lat, lon, res.latitude, res.longitude)
                nearby_resources.append({
                    "id": res.id,
                    "name": res.name,
                    "type": res.resource_type,
                    "distance_m": round(d, 1),
                    "capacity": res.capacity,
                    "current_load": res.current_load,
                    "available_capacity": max(0, res.capacity - res.current_load),
                    "status": res.operational_status,
                    "contact": res.contact,
                })
        nearby_resources.sort(key=lambda x: x["distance_m"])
    except Exception as e:
        logger.debug(f"Emergency resources query exception: {e}")

    # 3. Formulate responder dispatch recommendations
    dispatches = []
    if emergency_type in ("fire", "smoke"):
        dispatches.append({
            "unit_type": "Fire and Rescue Engine",
            "recommended_count": 2 if severity in ("high", "critical") else 1,
            "station": next((r["name"] for r in nearby_resources if r["type"] == "fire_station"), "Nearest Station"),
            "task": "Active hazard suppression and perimeter water curtain.",
        })
    if emergency_type in ("flood", "structural_collapse"):
        dispatches.append({
            "unit_type": "Disaster Response Force (NDRF / SDRF)",
            "recommended_count": 2,
            "station": "Regional Response Depot",
            "task": "Search and rescue, civilian extraction, structural shoring.",
        })
    if prioritized_requests or severity in ("high", "critical"):
        dispatches.append({
            "unit_type": "Advanced Life Support (ALS) Ambulance",
            "recommended_count": max(1, len(prioritized_requests) // 2 + 1),
            "station": next((r["name"] for r in nearby_resources if r["type"] == "hospital"), "Regional General Hospital"),
            "task": "Triage and casualty transport.",
        })

    state["rescue_priorities"] = prioritized_requests
    state["responder_dispatches"] = dispatches
    state["nearby_resources"] = nearby_resources

    _log(
        state,
        "RescueCoordinationAgent",
        "triage_and_resource_matching",
        f"requests={len(prioritized_requests)}, resources={len(nearby_resources)}",
        f"{len(dispatches)} responder dispatch recommendations generated.",
        t0,
    )
    return state


def _log(state, agent, action, inp, out, t0):
    logs = state.setdefault("agent_logs", [])
    logs.append({
        "agent_name": agent,
        "action": action,
        "input_summary": inp,
        "output_summary": out,
        "duration_ms": round((time.time() - t0) * 1000, 1),
    })

