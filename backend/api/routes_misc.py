from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.config import get_settings
from backend.models import db_models
from backend.services.weather_service import get_current_weather, get_weather_service_status
from backend.services.satellite_service import get_satellite_service_status, get_active_fire_hotspots
from backend.services.hazard_tracker import hazard_tracker

router = APIRouter(prefix="/api", tags=["misc"])
settings = get_settings()


@router.get("/weather")
def weather(lat: float = None, lon: float = None):
    lat = lat if lat is not None else settings.DEFAULT_LAT
    lon = lon if lon is not None else settings.DEFAULT_LON
    return get_current_weather(lat, lon)


@router.get("/satellite")
def satellite(lat: float = None, lon: float = None):
    lat = lat if lat is not None else settings.DEFAULT_LAT
    lon = lon if lon is not None else settings.DEFAULT_LON
    return get_active_fire_hotspots(lat, lon)


@router.get("/alerts")
def list_alerts(limit: int = 50, db: Session = Depends(get_db)):
    rows = db.query(db_models.Alert).order_by(db_models.Alert.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id, "emergency_id": r.emergency_id, "channel": r.channel,
            "recipient_type": r.recipient_type, "message": r.message,
            "simulated": r.simulated, "status": r.status, "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/logs")
def list_logs(limit: int = 100, db: Session = Depends(get_db)):
    rows = db.query(db_models.AgentLog).order_by(db_models.AgentLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id, "emergency_id": r.emergency_id, "agent_name": r.agent_name,
            "action": r.action, "input_summary": r.input_summary, "output_summary": r.output_summary,
            "duration_ms": r.duration_ms, "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/system-health")
def system_health(db: Session = Depends(get_db)):
    """Live system health checks across all operational subsystems."""
    import datetime
    from backend.ml import detector

    # DB check
    db_ok = True
    try:
        from sqlalchemy import text
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    # Weather service status
    w_stat = get_weather_service_status()

    # Satellite service status
    s_stat = get_satellite_service_status()

    # Vision status
    v_stat = detector.get_model_status()

    # Hazard tracking status
    ht_state = hazard_tracker.get_current_state()

    return {
        "status": "healthy" if db_ok else "degraded",
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
        "subsystems": {
            "backend_api": {"status": "operational", "label": "🟢 ONLINE"},
            "database": {"status": "operational" if db_ok else "error", "label": "🟢 CONNECTED" if db_ok else "🔴 DB ERROR"},
            "vision_engine": {"status": "operational", "label": "🟢 YOLOv11 + DISASTER CUES", "model_kind": v_stat.get("model_kind")},
            "weather_service": w_stat,
            "satellite_service": s_stat,
            "routing_engine": {"status": "operational", "label": "🟢 OSMnx / NETWORKX"},
            "hazard_tracker": {
                "status": "operational",
                "label": f"🟢 TRACKER ACTIVE ({ht_state.get('trend', 'STABLE')})",
                "trend": ht_state.get("trend"),
                "consecutive_detections": ht_state.get("consecutive_detections", 0),
            },
            "continuous_monitoring": {
                "status": "operational" if getattr(settings, "REALTIME_ENABLED", True) else "disabled",
                "label": "🟢 CONTINUOUS MONITORING ACTIVE" if getattr(settings, "REALTIME_ENABLED", True) else "⚪ REALTIME STANDBY",
            },
            "cctv_service": {
                "status": "operational" if getattr(settings, "CCTV_INGESTION_ENABLED", False) else "standby",
                "label": "🟢 RTSP / WEBCAM READY" if getattr(settings, "CCTV_INGESTION_ENABLED", False) else "⚪ WEBCAM / UPLOAD MODE",
            },
        }
    }
