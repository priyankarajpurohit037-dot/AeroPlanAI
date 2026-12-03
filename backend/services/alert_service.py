"""
AeroPlan-Agent / AeroGuardian-AI :: Multi-Channel Alert Dispatch Service

Supports:
- Multi-agency command notifications (simulated broadcast matrix + WebSockets).
- Live external SMS & Automated Voice Calls via Twilio REST API.
- Live external WhatsApp alerts via Twilio WhatsApp (`TWILIO_WHATSAPP_FROM`)
  or Meta WhatsApp Business Cloud API (`WHATSAPP_ACCESS_TOKEN` + `WHATSAPP_PHONE_NUMBER_ID`).
- Retry with exponential backoff on transient failures (429 / 5xx / timeout).
- Authorized-contact enforcement (blocks automated dialing of public shortcodes 112/911/100/101/108).
- Safe Communication Mode switch (`auto` live-when-configured vs `simulation` testing mode).
"""
import datetime as dt
import html
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional
import requests

from backend.core.config import get_settings

logger = logging.getLogger("aeroplan.alerts")
settings = get_settings()

DISPATCH_MATRIX = {
    "fire": ["fire_department", "police"],
    "smoke": ["fire_department", "police"],
    "flood": ["ndrf", "police"],
    "road_accident": ["ambulance", "police"],
    "structural_collapse": ["ndrf", "fire_department", "ambulance"],
    "building_damage": ["ndrf", "fire_department", "ambulance"],
    "trapped_no_exit": ["fire_department", "ndrf", "ambulance"],
    "obstruction": ["police"],
    "crowd_hazard": ["police"],
}

DEPARTMENT_LABELS = {
    "fire": "Fire & Rescue Services",
    "smoke": "Fire & Rescue Services",
    "flood": "Disaster Management & NDRF",
    "road_accident": "Emergency Medical & Traffic Police",
    "structural_collapse": "Urban Search & Rescue (NDRF)",
    "building_damage": "Structural Rescue & Fire Services",
    "trapped_no_exit": "Urban Search & Rescue / Fire Engine",
    "obstruction": "Municipal & Traffic Response",
    "crowd_hazard": "Public Safety & Crowd Control",
}

CHANNELS = ["sms", "whatsapp", "email", "dashboard_popup", "voice_alert"]
TWILIO_API_BASE = "https://api.twilio.com/2010-04-01"
META_GRAPH_BASE = "https://graph.facebook.com/v19.0"
PUBLIC_EMERGENCY_SHORTCODES = {"112", "911", "100", "101", "102", "108", "999", "110"}

# Runtime communication mode:
# - "auto": sends real SMS/WhatsApp/Voice whenever provider credentials are configured;
#           records honest NOT_CONFIGURED if missing.
# - "simulation": tests full payloads & UI/DB/WS pipeline without contacting external carriers.
_runtime_comm_mode: str = os.getenv("ALERT_COMM_MODE", "auto").strip().lower()
if _runtime_comm_mode not in ("auto", "simulation"):
    _runtime_comm_mode = "auto"


def get_communication_mode() -> str:
    return _runtime_comm_mode


def set_communication_mode(mode: str) -> str:
    global _runtime_comm_mode
    norm = str(mode or "").strip().lower()
    if norm not in ("auto", "simulation", "live"):
        raise ValueError("Communication mode must be 'simulation' or 'live'/'auto'.")
    _runtime_comm_mode = "simulation" if norm == "simulation" else "auto"
    return _runtime_comm_mode


def identify_emergency_department(hazard_type: Optional[str]) -> str:
    norm = str(hazard_type or "").lower().strip().replace(" ", "_")
    return DEPARTMENT_LABELS.get(norm, "Central Emergency Command & Rescue")


def mask_twilio_secrets(text: str, sid: str = "", token: str = "") -> str:
    """Scrubs Twilio/WhatsApp credentials and auth tokens from error strings and logs."""
    if not text:
        return ""
    cleaned = str(text)
    for secret in (sid, token):
        if secret and len(secret) >= 4:
            cleaned = cleaned.replace(secret, "[MASKED_SECRET]")
    cleaned = re.sub(r"AC[0-9a-fA-F]{32}", "[MASKED_SID]", cleaned)
    cleaned = re.sub(r"Bearer\s+[A-Za-z0-9\-_\.]+", "Bearer [MASKED_TOKEN]", cleaned)
    cleaned = re.sub(r"https?://[^:@\s]+:[^@\s]+@", "https://[MASKED_AUTH]@", cleaned)
    return cleaned


def normalize_phone_number(phone: Optional[str]) -> str:
    """Normalizes a phone number string while keeping leading '+' and digits."""
    if not phone:
        return ""
    raw = str(phone).strip()
    if raw.lower().startswith("whatsapp:"):
        raw = raw[9:].strip()
    cleaned = re.sub(r"[^\d+]", "", raw)
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    digits = re.sub(r"\D", "", cleaned)
    if digits in PUBLIC_EMERGENCY_SHORTCODES:
        return digits
    return cleaned if len(digits) >= 7 else ""


def is_authorized_external_target(phone: Optional[str]) -> bool:
    """Prevents automated carrier calls/messages to public shortcodes like 112/911/100."""
    norm = normalize_phone_number(phone)
    digits = re.sub(r"\D", "", norm)
    return bool(digits) and len(digits) >= 7 and digits not in PUBLIC_EMERGENCY_SHORTCODES


def _resolve_twilio_config(target_phone: Optional[str] = None) -> Dict[str, str]:
    fresh = get_settings()
    sid = (os.getenv("TWILIO_ACCOUNT_SID") or getattr(fresh, "TWILIO_ACCOUNT_SID", "") or "").strip()
    token = (os.getenv("TWILIO_AUTH_TOKEN") or getattr(fresh, "TWILIO_AUTH_TOKEN", "") or "").strip()
    from_num = normalize_phone_number(
        os.getenv("TWILIO_FROM_NUMBER") or getattr(fresh, "TWILIO_FROM_NUMBER", "") or ""
    )
    wa_from_raw = (os.getenv("TWILIO_WHATSAPP_FROM") or getattr(fresh, "TWILIO_WHATSAPP_FROM", "") or "").strip()
    wa_from = normalize_phone_number(wa_from_raw)
    meta_wa_token = (os.getenv("WHATSAPP_ACCESS_TOKEN") or getattr(fresh, "WHATSAPP_ACCESS_TOKEN", "") or "").strip()
    meta_wa_phone_id = (
        os.getenv("WHATSAPP_PHONE_NUMBER_ID") or getattr(fresh, "WHATSAPP_PHONE_NUMBER_ID", "") or ""
    ).strip()

    default_to = (
        os.getenv("SOS_ALERT_PHONE_NUMBER")
        or getattr(fresh, "SOS_ALERT_PHONE_NUMBER", "")
        or getattr(fresh, "DEFAULT_SOS_ALERT_PHONE", "")
        or "+919110816100"
    )
    to_num = normalize_phone_number(target_phone) or normalize_phone_number(default_to)
    return {
        "account_sid": sid,
        "auth_token": token,
        "from_number": from_num,
        "twilio_whatsapp_from": f"whatsapp:{wa_from}" if wa_from else "",
        "meta_wa_token": meta_wa_token,
        "meta_wa_phone_id": meta_wa_phone_id,
        "to_number": to_num,
    }


def is_twilio_configured(target_phone: Optional[str] = None) -> bool:
    cfg = _resolve_twilio_config(target_phone)
    return bool(cfg["account_sid"] and cfg["auth_token"] and cfg["from_number"] and cfg["to_number"])


def is_whatsapp_configured(target_phone: Optional[str] = None) -> bool:
    cfg = _resolve_twilio_config(target_phone)
    has_to = is_authorized_external_target(cfg["to_number"])
    meta_ok = bool(cfg["meta_wa_token"] and cfg["meta_wa_phone_id"] and has_to)
    twilio_wa_ok = bool(cfg["account_sid"] and cfg["auth_token"] and cfg["twilio_whatsapp_from"] and has_to)
    return meta_ok or twilio_wa_ok


def get_emergency_dial_number(override_phone: Optional[str] = None) -> str:
    cfg = _resolve_twilio_config(override_phone)
    return cfg["to_number"] or "+919110816100"


def get_alert_channel_status() -> Dict[str, Any]:
    """Returns safe non-secret delivery capability matrix across SMS, WhatsApp, and Voice."""
    cfg = _resolve_twilio_config()
    fresh = get_settings()
    sms_voice_ok = is_twilio_configured()
    wa_ok = is_whatsapp_configured()
    return {
        "communication_mode": get_communication_mode(),
        "sms_configured": sms_voice_ok,
        "voice_configured": sms_voice_ok,
        "whatsapp_configured": wa_ok,
        "whatsapp_provider": (
            "meta_cloud"
            if (cfg["meta_wa_token"] and cfg["meta_wa_phone_id"])
            else ("twilio_whatsapp" if cfg["twilio_whatsapp_from"] else "none")
        ),
        "default_target_phone": cfg["to_number"] or "+919110816100",
        "command_desk_phone": (
            os.getenv("COMMAND_DESK_ALERT_PHONE")
            or getattr(fresh, "COMMAND_DESK_ALERT_PHONE", "")
            or cfg["to_number"]
            or "+919110816100"
        ),
        "escalation_fallback_phone": (
            os.getenv("ESCALATION_FALLBACK_PHONE")
            or getattr(fresh, "ESCALATION_FALLBACK_PHONE", "")
            or ""
        ),
        "escalation_timeout_seconds": float(getattr(fresh, "ESCALATION_ACK_TIMEOUT_SECONDS", 45.0)),
    }


def _extract_twilio_error(resp: requests.Response, sid: str, token: str) -> str:
    detail = f"HTTP {resp.status_code}"
    try:
        payload = resp.json()
        if isinstance(payload, dict) and payload.get("message"):
            detail = f"{detail}: {payload['message']}"
        elif isinstance(payload, dict) and isinstance(payload.get("error"), dict):
            err_msg = payload["error"].get("message") or str(payload["error"])
            detail = f"{detail}: {err_msg}"
    except Exception:
        if resp.text:
            detail = f"{detail}: {resp.text[:200]}"
    return mask_twilio_secrets(detail, sid, token)


def _post_with_retry(
    url: str,
    *,
    auth=None,
    data=None,
    json_payload=None,
    headers=None,
    timeout: int = 8,
    max_retries: int = 2,
    secret_a: str = "",
    secret_b: str = "",
) -> Dict[str, Any]:
    """
    Executes HTTP POST with bounded exponential-backoff retry ONLY on transient
    429/5xx responses or network errors (client 400/401/403/404 fail fast).
    """
    attempts = 0
    last_error: Optional[str] = None
    last_resp: Optional[requests.Response] = None

    for attempt in range(max_retries + 1):
        attempts = attempt + 1
        try:
            if json_payload is not None or headers is not None:
                resp = requests.post(url, json=json_payload, headers=headers, timeout=timeout)
            else:
                resp = requests.post(url, auth=auth, data=data, timeout=timeout)
            last_resp = resp
            if resp.status_code in (200, 201):
                ref = None
                try:
                    body = resp.json()
                    ref = body.get("sid") or (
                        body.get("messages", [{}])[0].get("id")
                        if isinstance(body.get("messages"), list) and body.get("messages")
                        else None
                    )
                except Exception:
                    ref = None
                return {"status": "SENT", "ref": ref, "error": None, "attempts": attempts}

            last_error = _extract_twilio_error(resp, secret_a, secret_b)
            if resp.status_code not in (429, 500, 502, 503, 504):
                return {"status": "FAILED", "ref": None, "error": last_error, "attempts": attempts}
        except Exception as exc:
            last_error = mask_twilio_secrets(str(exc), secret_a, secret_b) or "External alert request failed"

        if attempt < max_retries:
            time.sleep(0.25 * (attempt + 1))

    return {
        "status": "FAILED",
        "ref": None,
        "error": last_error or (f"HTTP {last_resp.status_code}" if last_resp is not None else "Request failed"),
        "attempts": attempts,
    }


def _send_whatsapp_alert(
    cfg: Dict[str, str],
    to_num: str,
    wa_body: str,
    evidence_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Dispatches WhatsApp via Meta Cloud API or Twilio WhatsApp when configured."""
    meta_token = cfg["meta_wa_token"]
    meta_phone_id = cfg["meta_wa_phone_id"]
    if meta_token and meta_phone_id:
        wa_digits = re.sub(r"\D", "", to_num)
        url = f"{META_GRAPH_BASE}/{meta_phone_id}/messages"
        headers = {"Authorization": f"Bearer {meta_token}", "Content-Type": "application/json"}
        payload: Dict[str, Any] = {
            "messaging_product": "whatsapp",
            "to": wa_digits,
            "type": "text",
            "text": {"preview_url": True, "body": wa_body},
        }
        res = _post_with_retry(
            url,
            json_payload=payload,
            headers=headers,
            timeout=8,
            max_retries=2,
            secret_a=meta_token,
            secret_b=meta_phone_id,
        )
        return {
            "status": res["status"],
            "provider": "meta_cloud",
            "error_reason": res["error"],
            "sid": res["ref"],
            "attempts": res["attempts"],
        }

    sid = cfg["account_sid"]
    token = cfg["auth_token"]
    wa_from = cfg["twilio_whatsapp_from"]
    if sid and token and wa_from:
        data: Dict[str, Any] = {
            "To": f"whatsapp:{to_num}",
            "From": wa_from,
            "Body": wa_body,
        }
        if evidence_url and evidence_url.startswith("https://"):
            data["MediaUrl"] = evidence_url
        res = _post_with_retry(
            f"{TWILIO_API_BASE}/Accounts/{sid}/Messages.json",
            auth=(sid, token),
            data=data,
            timeout=8,
            max_retries=2,
            secret_a=sid,
            secret_b=token,
        )
        return {
            "status": res["status"],
            "provider": "twilio_whatsapp",
            "error_reason": res["error"],
            "sid": res["ref"],
            "attempts": res["attempts"],
        }

    reason = "Not configured: missing TWILIO_WHATSAPP_FROM or WHATSAPP_ACCESS_TOKEN/WHATSAPP_PHONE_NUMBER_ID."
    return {
        "status": "NOT_CONFIGURED",
        "provider": "none",
        "error_reason": reason,
        "sid": None,
        "attempts": 0,
    }


def dispatch_twilio_alert(
    target_phone: Optional[str],
    summary: str,
    latitude: float,
    longitude: float,
    voice_announcement: Optional[str] = None,
    recipient_type: str = "sos_contact",
    incident_id: Optional[str] = None,
    hazard_type: Optional[str] = None,
    severity: Optional[str] = None,
    evidence_url: Optional[str] = None,
    force_simulation: Optional[bool] = None,
) -> Dict[str, Any]:
    """
    Dispatches SMS, WhatsApp, and automated Voice call alerts with full GPS, timestamp,
    Google Maps link, assigned department, and evidence link.
    Respects runtime simulation mode (`set_communication_mode`) and authorized targets.
    """
    cfg = _resolve_twilio_config(target_phone)
    sid = cfg["account_sid"]
    token = cfg["auth_token"]
    from_num = cfg["from_number"]
    to_num = cfg["to_number"]

    now_utc = dt.datetime.utcnow()
    ts_str = now_utc.strftime("%Y-%m-%d %H:%M UTC")
    department = identify_emergency_department(hazard_type)
    maps_url = f"https://www.google.com/maps?q={float(latitude):.5f},{float(longitude):.5f}"
    meta_parts = []
    if incident_id:
        meta_parts.append(f"ID: {incident_id}")
    if severity:
        meta_parts.append(f"Severity: {str(severity).upper()}")
    meta_parts.append(f"Dept: {department}")
    meta_parts.append(f"Time: {ts_str}")
    meta_line = " | ".join(meta_parts)

    sms_body = (
        f"AeroGuardian-AI EMERGENCY ALERT: {summary} | {meta_line} | "
        f"GPS: {float(latitude):.5f}, {float(longitude):.5f} | Map: {maps_url}"
        + (f" | Evidence: {evidence_url}" if evidence_url else "")
    )
    wa_body = (
        f"*AeroGuardian-AI EMERGENCY DISPATCH*\n"
        f"*Incident:* {summary}\n"
        f"*Department:* {department}\n"
        + (f"*Severity:* {str(severity).upper()}\n" if severity else "")
        + (f"*Incident ID:* {incident_id}\n" if incident_id else "")
        + f"*Time:* {ts_str}\n"
        f"*GPS:* {float(latitude):.5f}, {float(longitude):.5f}\n"
        f"*Location Map:* {maps_url}"
        + (f"\n*Visual Evidence:* {evidence_url}" if evidence_url else "")
    )
    say_text = voice_announcement or (
        f"AeroGuardian A I Emergency Alert for {department}. {summary}. "
        f"Coordinates latitude {float(latitude):.4f}, longitude {float(longitude):.4f}."
    )
    twiml = f"<Response><Say voice=\"alice\">{html.escape(say_text)}</Say></Response>"

    # Safety check: never place automated carrier calls to public emergency shortcodes (112, 911, 100, ...)
    if to_num and not is_authorized_external_target(to_num):
        blocked_reason = f"Blocked: automated dialing of public emergency shortcode '{to_num}' is disabled."
        records = [
            {
                "channel": ch,
                "recipient_type": recipient_type,
                "target": to_num,
                "message": f"[BLOCKED_SHORTCODE] {summary} ({blocked_reason})",
                "simulated": True,
                "status": "BLOCKED_SHORTCODE",
                "error_reason": blocked_reason,
            }
            for ch in ("sms", "whatsapp", "voice_call")
        ]
        return {
            "target_phone": to_num,
            "target_phone_configured": True,
            "configured": False,
            "department": department,
            "timestamp": ts_str,
            "missing_credentials": [blocked_reason],
            "sms": {"status": "BLOCKED_SHORTCODE", "twilio_status": "BLOCKED_SHORTCODE", "error_reason": blocked_reason},
            "whatsapp": {"status": "BLOCKED_SHORTCODE", "error_reason": blocked_reason},
            "voice_call": {"status": "BLOCKED_SHORTCODE", "twilio_status": "BLOCKED_SHORTCODE", "error_reason": blocked_reason},
            "records": records,
        }

    sim_active = force_simulation if force_simulation is not None else (_runtime_comm_mode == "simulation")
    if sim_active:
        sim_note = "Simulation testing mode active (no external carrier charges)."
        records = [
            {
                "channel": "sms",
                "recipient_type": recipient_type,
                "target": to_num or "+919110816100",
                "message": f"[SIMULATED] To {to_num or '+919110816100'}: {sms_body}",
                "simulated": True,
                "status": "SIMULATED",
                "error_reason": None,
            },
            {
                "channel": "whatsapp",
                "recipient_type": recipient_type,
                "target": to_num or "+919110816100",
                "message": f"[SIMULATED] WhatsApp to {to_num or '+919110816100'}: {sms_body}",
                "simulated": True,
                "status": "SIMULATED",
                "error_reason": None,
            },
            {
                "channel": "voice_call",
                "recipient_type": recipient_type,
                "target": to_num or "+919110816100",
                "message": f"[SIMULATED] Voice Call to {to_num or '+919110816100'}: {say_text}",
                "simulated": True,
                "status": "SIMULATED",
                "error_reason": None,
            },
        ]
        return {
            "target_phone": to_num or "+919110816100",
            "target_phone_configured": True,
            "configured": True,
            "simulation_mode": True,
            "department": department,
            "timestamp": ts_str,
            "missing_credentials": [],
            "sms": {"status": "SIMULATED", "twilio_status": "SIMULATED", "error_reason": sim_note},
            "whatsapp": {"status": "SIMULATED", "provider": "simulation", "error_reason": sim_note},
            "voice_call": {"status": "SIMULATED", "twilio_status": "SIMULATED", "error_reason": sim_note},
            "records": records,
        }

    missing = []
    if not sid:
        missing.append("TWILIO_ACCOUNT_SID")
    if not token:
        missing.append("TWILIO_AUTH_TOKEN")
    if not from_num:
        missing.append("TWILIO_FROM_NUMBER")
    if not to_num:
        missing.append("target phone number (SOS_ALERT_PHONE_NUMBER or SOS form override)")

    wa_configured = is_whatsapp_configured(target_phone)

    if missing and not wa_configured:
        reason = f"Not configured: missing {', '.join(missing)}."
        records = [
            {
                "channel": "sms",
                "recipient_type": recipient_type,
                "target": to_num or "unconfigured",
                "message": f"[NOT_CONFIGURED] {sms_body} ({reason})",
                "simulated": False,
                "status": "NOT_CONFIGURED",
                "error_reason": reason,
            },
            {
                "channel": "whatsapp",
                "recipient_type": recipient_type,
                "target": to_num or "unconfigured",
                "message": f"[NOT_CONFIGURED] WhatsApp: {sms_body} ({reason})",
                "simulated": False,
                "status": "NOT_CONFIGURED",
                "error_reason": reason,
            },
            {
                "channel": "voice_call",
                "recipient_type": recipient_type,
                "target": to_num or "unconfigured",
                "message": f"[NOT_CONFIGURED] Automated Voice Call: {say_text} ({reason})",
                "simulated": False,
                "status": "NOT_CONFIGURED",
                "error_reason": reason,
            },
        ]
        return {
            "target_phone": to_num or None,
            "target_phone_configured": bool(to_num),
            "configured": False,
            "department": department,
            "timestamp": ts_str,
            "missing_credentials": missing,
            "sms": {"status": "NOT_CONFIGURED", "twilio_status": "TWILIO_NOT_CONFIGURED", "error_reason": reason},
            "whatsapp": {"status": "NOT_CONFIGURED", "provider": "none", "error_reason": reason},
            "voice_call": {"status": "NOT_CONFIGURED", "twilio_status": "TWILIO_NOT_CONFIGURED", "error_reason": reason},
            "records": records,
        }

    records: List[Dict[str, Any]] = []

    # 1. SMS & Voice via Twilio (when base Twilio creds present)
    if not missing:
        sms_res = _post_with_retry(
            f"{TWILIO_API_BASE}/Accounts/{sid}/Messages.json",
            auth=(sid, token),
            data={"To": to_num, "From": from_num, "Body": sms_body},
            timeout=8,
            max_retries=2,
            secret_a=sid,
            secret_b=token,
        )
        sms_status = sms_res["status"]
        sms_error = sms_res["error"]
        sms_sid = sms_res["ref"]

        voice_res = _post_with_retry(
            f"{TWILIO_API_BASE}/Accounts/{sid}/Calls.json",
            auth=(sid, token),
            data={"To": to_num, "From": from_num, "Twiml": twiml},
            timeout=8,
            max_retries=2,
            secret_a=sid,
            secret_b=token,
        )
        voice_status = voice_res["status"]
        voice_error = voice_res["error"]
        voice_sid = voice_res["ref"]
    else:
        reason = f"Not configured: missing {', '.join(missing)}."
        sms_status, sms_error, sms_sid = "NOT_CONFIGURED", reason, None
        voice_status, voice_error, voice_sid = "NOT_CONFIGURED", reason, None

    # 2. WhatsApp via Meta Cloud API or Twilio WhatsApp (only calls network when configured)
    wa_res = _send_whatsapp_alert(cfg, to_num, wa_body, evidence_url=evidence_url)

    sms_msg = f"[{sms_status}]" + (f" (SID: {sms_sid})" if sms_sid else "") + f" To {to_num}: {sms_body}"
    if sms_error:
        sms_msg += f" | Error: {sms_error}"

    wa_msg = f"[{wa_res['status']}]" + (f" (Ref: {wa_res['sid']})" if wa_res.get("sid") else "") + f" WhatsApp To {to_num}: {sms_body}"
    if wa_res.get("error_reason"):
        wa_msg += f" | Error: {wa_res['error_reason']}"

    voice_msg = f"[{voice_status}]" + (f" (SID: {voice_sid})" if voice_sid else "") + f" Voice Call to {to_num}: {say_text}"
    if voice_error:
        voice_msg += f" | Error: {voice_error}"

    records.extend([
        {
            "channel": "sms",
            "recipient_type": recipient_type,
            "target": to_num,
            "message": sms_msg,
            "simulated": False,
            "status": sms_status,
            "error_reason": sms_error,
            "provider_ref": sms_sid,
        },
        {
            "channel": "whatsapp",
            "recipient_type": recipient_type,
            "target": to_num,
            "message": wa_msg,
            "simulated": False,
            "status": wa_res["status"],
            "error_reason": wa_res.get("error_reason"),
            "provider_ref": wa_res.get("sid"),
        },
        {
            "channel": "voice_call",
            "recipient_type": recipient_type,
            "target": to_num,
            "message": voice_msg,
            "simulated": False,
            "status": voice_status,
            "error_reason": voice_error,
            "provider_ref": voice_sid,
        },
    ])

    return {
        "target_phone": to_num,
        "target_phone_configured": True,
        "configured": not missing or wa_configured,
        "department": department,
        "timestamp": ts_str,
        "missing_credentials": missing,
        "sms": {"status": sms_status, "twilio_status": sms_status, "error_reason": sms_error, "sid": sms_sid},
        "whatsapp": wa_res,
        "voice_call": {"status": voice_status, "twilio_status": voice_status, "error_reason": voice_error, "sid": voice_sid},
        "records": records,
    }


def persist_alert_records(
    records: List[Dict[str, Any]],
    emergency_id: Optional[str] = None,
    db=None,
) -> List[Dict[str, Any]]:
    """Persists alert delivery records to the `alerts` table and emits WebSocket notifications."""
    from backend.core.database import get_db_session
    from backend.models.db_models import Alert

    persisted: List[Dict[str, Any]] = []
    if not records:
        return persisted

    def _write(session):
        for item in records:
            row = Alert(
                emergency_id=emergency_id,
                channel=item["channel"],
                recipient_type=item.get("recipient_type", "sos_contact"),
                message=item["message"],
                simulated=bool(item.get("simulated", False)),
                status=item["status"] if "status" in item else "NOT_CONFIGURED",
            )
            session.add(row)
            session.flush()
            persisted.append({
                "id": row.id,
                "emergency_id": row.emergency_id,
                "channel": row.channel,
                "recipient_type": row.recipient_type,
                "message": row.message,
                "simulated": row.simulated,
                "status": row.status,
                "created_at": row.created_at.isoformat() if row.created_at else dt.datetime.utcnow().isoformat(),
            })

    try:
        if db is not None:
            _write(db)
            db.commit()
        else:
            with get_db_session() as session:
                _write(session)
                session.commit()
    except Exception as exc:
        logger.warning(f"Failed to persist alert records: {exc}")

    try:
        from backend.api.routes_ws import emit_alert_dispatched
        for entry in persisted:
            emit_alert_dispatched(entry)
    except Exception:
        pass

    return persisted


def build_alert_messages(emergency: dict) -> list:
    """
    emergency: dict with emergency_type, severity, latitude, longitude, confidence
    Returns list of {channel, recipient_type, message}
    """
    recipients = DISPATCH_MATRIX.get(emergency["emergency_type"], ["police"])
    messages = []
    for recipient in recipients:
        text = (
            f"[SIMULATED ALERT] {emergency['emergency_type'].upper()} detected "
            f"(severity: {emergency['severity'].upper()}, confidence: {emergency['confidence']*100:.0f}%) "
            f"at lat={emergency['latitude']:.5f}, lon={emergency['longitude']:.5f}. "
            f"Dispatch requested: {recipient.replace('_',' ').title()}. "
            f"Time: {dt.datetime.utcnow().isoformat()}Z"
        )
        for channel in CHANNELS:
            messages.append({
                "channel": channel,
                "recipient_type": recipient,
                "message": text,
                "simulated": True,
                "status": "SIMULATED",
            })
    return messages


def dispatch(emergency: dict) -> list:
    """
    Multi-agency broadcast simulation matrix — logs and records departmental alert fan-out.
    External carrier SMS/WhatsApp/Voice delivery runs strictly through `dispatch_twilio_alert`
    to authorized contacts with retry and communication-mode safeguards.
    """
    assert settings.SIMULATE_ALERTS_ONLY, "Real agency shortcode dispatch is disabled by design."
    alerts = build_alert_messages(emergency)
    for a in alerts:
        logger.info(f"[SIMULATED::{a['channel']}::{a['recipient_type']}] {a['message']}")
    return alerts
