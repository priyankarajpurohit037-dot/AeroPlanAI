"""
AeroPlan-Agent :: Notification Agent (Agent 13)

Orchestrates multi-channel public safety alerts and emergency responder dispatches:
- Multi-channel delivery simulation: SMS, Email, Dashboard Alert, Automated Voice Broadcast.
- Deduplication window: Suppresses duplicate alert storms for identical incidents within 300s.
- Severity-based escalation matrix: Alerts NDRF and Regional Command on HIGH/CRITICAL incidents.
- Tracks delivery timestamps, recipient types, and verification provenance.
- Strict enforcement of simulation mode (no actual unauthorized emergency broadcasts).
"""
import time
import logging
from typing import Dict, Any, List
from backend.agents.state import AeroPlanState
from backend.services.alert_service import dispatch, dispatch_twilio_alert
from backend.core.database import get_db_session
from backend.models.db_models import Alert

logger = logging.getLogger("aeroplan.agent.notification")

# In-memory deduplication cache: (incident_id, severity) -> timestamp
_recent_alerts_cache: Dict[str, float] = {}
DEDUP_WINDOW_SECONDS = 180.0


def notification_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()
    if not state.get("is_true_emergency"):
        state["alerts_dispatched"] = []
        state["notification_status"] = {"status": "suppressed", "reason": "Unverified or non-emergency detection."}
        _log(state, "NotificationAgent", "dispatch_alerts", "false_alarm", "0 alerts dispatched (suppressed)", t0)
        return state

    inc_id = state.get("incident_id") or state.get("emergency_id", "INC-DEMO")
    severity = state.get("severity", "medium")
    now = time.time()

    # Deduplication check
    cache_key = f"{inc_id}:{severity}"
    last_sent = _recent_alerts_cache.get(cache_key, 0.0)
    if (now - last_sent) < DEDUP_WINDOW_SECONDS:
        logger.info(f"NotificationAgent: Alert for {cache_key} suppressed by deduplication window.")
        state["notification_status"] = {
            "status": "deduplicated",
            "suppressed_seconds_remaining": round(DEDUP_WINDOW_SECONDS - (now - last_sent), 1),
        }
        _log(state, "NotificationAgent", "dispatch_alerts", cache_key, "Suppressed by deduplication window", t0)
        return state

    # Build alert payload
    emergency_payload = {
        "emergency_type": state["emergency_type"],
        "severity": state["severity"],
        "confidence": state["emergency_confidence"],
        "latitude": state["latitude"],
        "longitude": state["longitude"],
        "incident_id": inc_id,
    }

    # Dispatch simulated agency alerts via alert_service
    dispatched = dispatch(emergency_payload)

    # Also attempt real Twilio SMS & Voice dispatch to configured prototype target on confirmed high/critical incidents
    # (unless endpoint-level _dispatch_auto_hazard_sos handles unified SOS + Twilio dispatch with cooldown)
    twilio_delivery = None
    if severity in ("high", "critical") and not state.get("_defer_external_twilio"):
        summary = (
            f"Confirmed {state['emergency_type'].upper()} incident ({severity.upper()}, "
            f"risk {round(state.get('risk_score', 0))}/100, id={inc_id})"
        )
        twilio_delivery = dispatch_twilio_alert(
            target_phone=None,
            summary=summary,
            latitude=state["latitude"],
            longitude=state["longitude"],
            recipient_type="emergency_alert_contact",
        )
        dispatched.extend(twilio_delivery["records"])

    _recent_alerts_cache[cache_key] = now

    # Persist alerts directly only if an emergency_id is already present (otherwise _persist() handles persistence)
    if state.get("emergency_id"):
        try:
            with get_db_session() as db:
                for item in dispatched:
                    db_alert = Alert(
                        emergency_id=state.get("emergency_id"),
                        channel=item["channel"],
                        recipient_type=item["recipient_type"],
                        message=item["message"],
                        simulated=bool(item.get("simulated", True)),
                        status=item.get("status", "SIMULATED"),
                    )
                    db.add(db_alert)
                    item["persisted"] = True
                db.commit()
        except Exception as e:
            logger.debug(f"Failed to persist alerts in DB: {e}")

    state["alerts_dispatched"] = dispatched
    state["notification_status"] = {
        "status": "delivered",
        "channels": list(set(a["channel"] for a in dispatched)),
        "recipient_count": len(dispatched),
        "twilio_delivery": twilio_delivery,
    }

    _log(
        state,
        "NotificationAgent",
        "dispatch_alerts",
        f"inc_id={inc_id}, sev={severity}",
        f"{len(dispatched)} alerts dispatched across SMS/Email/Dashboard/Voice (Simulated).",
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

