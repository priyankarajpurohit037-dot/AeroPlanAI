"""
AeroPlan-Agent :: Centralized configuration
All secrets/keys are read from environment variables (.env).
Never hardcode credentials here.
"""
import os
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

# Configure cache directories and offline mode
CACHE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "cache"))
os.makedirs(os.path.join(CACHE_DIR, "matplotlib"), exist_ok=True)
if not os.environ.get("MPLCONFIGDIR"):
    os.environ["MPLCONFIGDIR"] = os.path.join(CACHE_DIR, "matplotlib")
if not os.environ.get("YOLO_CONFIG_DIR"):
    os.environ["YOLO_CONFIG_DIR"] = CACHE_DIR
if not os.environ.get("YOLO_OFFLINE"):
    os.environ["YOLO_OFFLINE"] = "1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )

    # --- App ---
    APP_NAME: str = "AeroPlan-Agent"
    ENV: str = os.getenv("ENV", "development")
    DEBUG: bool = os.getenv("DEBUG", "true").lower() == "true"

    VISION_CONF_THRESHOLD: float = 0.50
    AEROPLAN_API_BASE: str = "http://localhost:8000"


    # --- Database ---
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/aeroplan"
    )

    # --- External APIs ---
    OPENWEATHER_API_KEY: str = os.getenv("OPENWEATHER_API_KEY", "")
    NASA_FIRMS_API_KEY: str = os.getenv("NASA_FIRMS_API_KEY", "")
    SENTINEL_HUB_CLIENT_ID: str = os.getenv("SENTINEL_HUB_CLIENT_ID", "")
    SENTINEL_HUB_CLIENT_SECRET: str = os.getenv("SENTINEL_HUB_CLIENT_SECRET", "")
    GOOGLE_EARTH_ENGINE_SERVICE_ACCOUNT: str = os.getenv("GEE_SERVICE_ACCOUNT", "")

    # --- LLM / Agent reasoning (for ExplainableAI + LangGraph reasoning nodes) ---
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "claude-sonnet-4-6")

    # --- Vision model ---
    VISION_MODEL_PATH: str = os.getenv("VISION_MODEL_PATH", "backend/ml/weights/yolo11_disaster.pt")
    VISION_MODEL_FALLBACK: str = os.getenv("VISION_MODEL_FALLBACK", "yolo11m.pt")
    VISION_CONFIDENCE_THRESHOLD: float = float(os.getenv("VISION_CONF_THRESHOLD", "0.50"))

    # --- Geospatial defaults (demo city center; override per deployment) ---
    DEFAULT_LAT: float = float(os.getenv("DEFAULT_LAT", "12.9716"))
    DEFAULT_LON: float = float(os.getenv("DEFAULT_LON", "77.5946"))
    OSM_NETWORK_RADIUS_M: int = int(os.getenv("OSM_NETWORK_RADIUS_M", "3000"))

    # --- Alerts (multi-channel SMS, WhatsApp, Voice & auto-escalation) ---
    SIMULATE_ALERTS_ONLY: bool = True
    ENABLE_LIVE_EXTERNAL_ALERTS: bool = os.getenv("ENABLE_LIVE_EXTERNAL_ALERTS", "false").lower() == "true"
    TWILIO_ACCOUNT_SID: str = os.getenv("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN: str = os.getenv("TWILIO_AUTH_TOKEN", "")
    TWILIO_FROM_NUMBER: str = os.getenv("TWILIO_FROM_NUMBER", "")
    TWILIO_WHATSAPP_FROM: str = os.getenv("TWILIO_WHATSAPP_FROM", "")
    WHATSAPP_ACCESS_TOKEN: str = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
    WHATSAPP_PHONE_NUMBER_ID: str = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
    DEFAULT_SOS_ALERT_PHONE: str = "+919110816100"
    DEFAULT_ESCALATION_FALLBACK_PHONE: str = "+916361098852"
    SOS_ALERT_PHONE_NUMBER: str = os.getenv("SOS_ALERT_PHONE_NUMBER", "") or DEFAULT_SOS_ALERT_PHONE
    COMMAND_DESK_ALERT_PHONE: str = os.getenv("COMMAND_DESK_ALERT_PHONE", "") or DEFAULT_SOS_ALERT_PHONE
    ESCALATION_FALLBACK_PHONE: str = os.getenv("ESCALATION_FALLBACK_PHONE", "") or DEFAULT_ESCALATION_FALLBACK_PHONE
    ESCALATION_ACK_TIMEOUT_SECONDS: float = float(os.getenv("ESCALATION_ACK_TIMEOUT_SECONDS", "45.0"))
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000")
    SMTP_HOST: str = os.getenv("SMTP_HOST", "")
    SMTP_USER: str = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")

    # --- Security ---
    SECRET_KEY: str = os.getenv("SECRET_KEY", "change-me-in-production")
    CORS_ORIGINS: list = ["*"]

    # --- Real-Time Continuous Monitoring & Throttling ---
    REALTIME_ENABLED: bool = os.getenv("REALTIME_ENABLED", "true").lower() == "true"
    VISION_FRAME_INTERVAL_SECONDS: float = float(os.getenv("VISION_FRAME_INTERVAL_SECONDS", "2.0"))
    HAZARD_UPDATE_INTERVAL_SECONDS: float = float(os.getenv("HAZARD_UPDATE_INTERVAL_SECONDS", "5.0"))
    ROUTE_RECHECK_INTERVAL_SECONDS: float = float(os.getenv("ROUTE_RECHECK_INTERVAL_SECONDS", "10.0"))
    WEBCAM_ANALYSIS_FPS: float = float(os.getenv("WEBCAM_ANALYSIS_FPS", "2.0"))
    ROUTE_RECALC_DISTANCE_METERS: float = float(os.getenv("ROUTE_RECALC_DISTANCE_METERS", "150.0"))
    WIND_DIRECTION_RECALC_THRESHOLD: float = float(os.getenv("WIND_DIRECTION_RECALC_THRESHOLD", "30.0"))

    # --- Future RTSP / CCTV Architecture ---
    RTSP_STREAM_URL: str = os.getenv("RTSP_STREAM_URL", "")
    CCTV_INGESTION_ENABLED: bool = os.getenv("CCTV_INGESTION_ENABLED", "false").lower() == "true"


@lru_cache
def get_settings() -> Settings:
    return Settings()
