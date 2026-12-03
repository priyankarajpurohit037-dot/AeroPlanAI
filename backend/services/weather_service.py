"""
AeroPlan-Agent :: Weather Service (OpenWeatherMap & Open-Meteo)
"""
import time
import re
import datetime
import logging
import requests
from backend.core.config import get_settings

logger = logging.getLogger("aeroplan.weather")
settings = get_settings()

OWM_URL = "https://api.openweathermap.org/data/2.5/weather"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

_weather_cache: dict = {}
CACHE_TTL_SECONDS = 60

# Cache for service health status probe (avoid rate limiting)
_weather_status_cache: dict = {"timestamp": 0, "status": None}
STATUS_CACHE_TTL = 120

WMO_CODE_MAP = {
    0: "clear",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "rime fog",
    51: "light drizzle",
    53: "moderate drizzle",
    55: "dense drizzle",
    61: "slight rain",
    63: "moderate rain",
    65: "heavy rain",
    71: "slight snow",
    73: "moderate snow",
    75: "heavy snow",
    80: "rain showers",
    81: "moderate showers",
    82: "violent showers",
    95: "thunderstorm",
    96: "thunderstorm with hail",
}


def mask_secret(text: str) -> str:
    """
    Sanitizes string to ensure no API key or credential is leaked in logs,
    exceptions, or JSON responses.
    """
    if not text:
        return ""
    sanitized = str(text)

    # Mask known configured secret keys
    for secret in (
        getattr(settings, "OPENWEATHER_API_KEY", None),
        getattr(settings, "NASA_FIRMS_API_KEY", None),
        getattr(settings, "SENTINEL_HUB_CLIENT_SECRET", None),
        getattr(settings, "SENTINEL_HUB_CLIENT_ID", None),
        getattr(settings, "SECRET_KEY", None),
    ):
        if secret and len(secret) >= 6:
            sanitized = sanitized.replace(secret, "[MASKED_SECRET]")

    # Mask common URL credential patterns (e.g., appid=..., api_key=..., key=...)
    sanitized = re.sub(r"(appid=)[^&]+", r"\1[MASKED_KEY]", sanitized, flags=re.IGNORECASE)
    sanitized = re.sub(r"(api_key=)[^&]+", r"\1[MASKED_KEY]", sanitized, flags=re.IGNORECASE)
    sanitized = re.sub(r"(key/)[a-zA-Z0-9_-]+(/)", r"\1[MASKED_KEY]\2", sanitized, flags=re.IGNORECASE)

    return sanitized


def _deg_to_cardinal(deg: float) -> str:
    dirs = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    ix = round(deg / (360.0 / len(dirs))) % len(dirs)
    return dirs[ix]


def get_current_weather(lat: float, lon: float, force_refresh: bool = False) -> dict:
    """
    Fetches real-time climate and weather data for the given coordinates with TTL caching.
    1. Checks in-memory cache (60s TTL).
    2. Checks OpenWeatherMap if OPENWEATHER_API_KEY is configured (with retries and timeouts).
    3. Automatically queries Open-Meteo (open public API, no key required) for real-time live data.
    4. Falls back to a neutral synthetic reading only if completely offline or unreachable.
    Guarantees secrets are never logged or returned in error payloads.
    """
    cache_key = (round(lat, 2), round(lon, 2))
    now = time.time()
    if not force_refresh and cache_key in _weather_cache:
        entry = _weather_cache[cache_key]
        if now - entry["cached_at"] < CACHE_TTL_SECONDS:
            data = dict(entry["data"])
            data["status"] = "CACHED"
            data["data_age_seconds"] = int(now - entry["cached_at"])
            return data

    now_ts = datetime.datetime.utcnow().isoformat() + "Z"

    # 1. OpenWeatherMap (if user provided an API key)
    if settings.OPENWEATHER_API_KEY:
        for attempt in range(2):
            try:
                resp = requests.get(
                    OWM_URL,
                    params={
                        "lat": lat,
                        "lon": lon,
                        "appid": settings.OPENWEATHER_API_KEY,
                        "units": "metric",
                    },
                    timeout=5,
                )
                resp.raise_for_status()
                data = resp.json()
                wind_deg = float(data.get("wind", {}).get("deg", 0.0))
                res = {
                    "available": True,
                    "source": "OpenWeatherMap",
                    "is_live": True,
                    "status": "LIVE",
                    "data_age_seconds": 0,
                    "timestamp": now_ts,
                    "reason": "",
                    "temperature_c": float(data["main"]["temp"]),
                    "humidity_pct": float(data["main"]["humidity"]),
                    "wind_speed_ms": float(data["wind"]["speed"]),
                    "wind_direction_deg": wind_deg,
                    "wind_cardinal": _deg_to_cardinal(wind_deg),
                    "rainfall_mm": float(data.get("rain", {}).get("1h", 0.0)),
                    "visibility_m": float(data.get("visibility", 10000)),
                    "condition": str(data["weather"][0]["main"].lower()),
                    "raw_payload": {
                        "source": "OpenWeatherMap",
                        "city": data.get("name"),
                        "temp": data.get("main", {}).get("temp"),
                        "humidity": data.get("main", {}).get("humidity"),
                        "wind": data.get("wind"),
                    },
                }
                _weather_cache[cache_key] = {"cached_at": now, "data": res}
                return res
            except requests.exceptions.HTTPError as e:
                status_code = getattr(e.response, "status_code", 0) if hasattr(e, "response") else 0
                if status_code in (401, 403):
                    logger.warning(
                        "OpenWeatherMap authorization error (HTTP %s): API key may still be activating or invalid. Falling back to Open-Meteo.",
                        status_code,
                    )
                    break
                if attempt == 0:
                    time.sleep(0.5)
                    continue
                logger.warning(
                    "OpenWeatherMap HTTP request failed (HTTP %s). Falling back to Open-Meteo.",
                    status_code,
                )
            except Exception as e:
                if attempt == 0:
                    time.sleep(0.5)
                    continue
                safe_err = mask_secret(str(e))
                logger.warning("OpenWeatherMap fetch failed (%s); falling back to Open-Meteo live API.", safe_err)

    # 2. Open-Meteo (Real-Time Live Weather, Free Global Open API, No API Key Required)
    for attempt in range(2):
        try:
            resp = requests.get(
                OPEN_METEO_URL,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,precipitation,weather_code",
                    "wind_speed_unit": "ms",
                },
                timeout=5,
            )
            resp.raise_for_status()
            data = resp.json()
            current = data.get("current", {})
            wcode = current.get("weather_code", 0)
            cond = WMO_CODE_MAP.get(wcode, "clear")
            wind_deg = float(current.get("wind_direction_10m", 0.0))
            res = {
                "available": True,
                "source": "Open-Meteo",
                "is_live": True,
                "status": "LIVE",
                "data_age_seconds": 0,
                "timestamp": now_ts,
                "reason": "",
                "temperature_c": float(current.get("temperature_2m", 25.0)),
                "humidity_pct": float(current.get("relative_humidity_2m", 50.0)),
                "wind_speed_ms": float(current.get("wind_speed_10m", 3.0)),
                "wind_direction_deg": wind_deg,
                "wind_cardinal": _deg_to_cardinal(wind_deg),
                "rainfall_mm": float(current.get("precipitation", 0.0)),
                "visibility_m": 10000.0,
                "condition": cond,
                "raw_payload": {
                    "source": "Open-Meteo",
                    "current": current,
                },
            }
            _weather_cache[cache_key] = {"cached_at": now, "data": res}
            return res
        except Exception as e:
            if attempt == 0:
                time.sleep(0.5)
                continue
            safe_err = mask_secret(str(e))
            logger.warning("Open-Meteo live fetch failed (%s); using synthetic offline fallback.", safe_err)

    # 3. Offline Synthetic Fallback (Only if completely offline)
    synth = _synthetic_weather(reason="Weather APIs unreachable or offline")
    _weather_cache[cache_key] = {"cached_at": now, "data": synth}
    return synth


def _synthetic_weather(reason: str = "Fallback synthetic weather") -> dict:
    return {
        "available": False,
        "source": "synthetic_fallback",
        "is_live": False,
        "status": "FALLBACK",
        "data_age_seconds": 0,
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
        "reason": reason,
        "temperature_c": 31.0,
        "humidity_pct": 40.0,
        "wind_speed_ms": 6.5,
        "wind_direction_deg": 45.0,
        "wind_cardinal": "NE",
        "rainfall_mm": 0.0,
        "visibility_m": 9000.0,
        "condition": "clear",
        "raw_payload": {"synthetic": True, "reason": reason},
    }


def get_weather_service_status(force_probe: bool = False) -> dict:
    """
    Returns truthful status of weather service for system health checks.
    Reports whether OpenWeatherMap or Open-Meteo is active without leaking keys.
    """
    now = time.time()
    if not force_probe and _weather_status_cache["status"] and (now - _weather_status_cache["timestamp"] < STATUS_CACHE_TTL):
        return _weather_status_cache["status"]

    has_owm_key = bool(settings.OPENWEATHER_API_KEY)
    test_lat, test_lon = getattr(settings, "DEFAULT_LAT", 12.9716), getattr(settings, "DEFAULT_LON", 77.5946)

    try:
        w = get_current_weather(test_lat, test_lon, force_refresh=force_probe)
        if w.get("is_live"):
            src = w.get("source", "Open-Meteo")
            status_obj = {
                "status": "operational",
                "label": f"🟢 LIVE ({src.upper()})",
                "source": src,
                "configured": has_owm_key,
                "is_live": True,
                "detail": f"Atmospheric readings live via {src}",
            }
        else:
            status_obj = {
                "status": "fallback",
                "label": "🟡 SYNTHETIC FALLBACK",
                "source": "synthetic_fallback",
                "configured": has_owm_key,
                "is_live": False,
                "detail": w.get("reason", "Live meteorological endpoints unreachable"),
            }
    except Exception as e:
        status_obj = {
            "status": "error",
            "label": "🔴 WEATHER SERVICE ERROR",
            "source": "unavailable",
            "configured": has_owm_key,
            "is_live": False,
            "detail": mask_secret(str(e)),
        }

    _weather_status_cache["timestamp"] = now
    _weather_status_cache["status"] = status_obj
    return status_obj


def wind_fire_risk_multiplier(wind_speed_ms: float) -> float:
    """High wind accelerates fire spread — used by Risk Assessment Agent."""
    if wind_speed_ms >= 12:
        return 1.6
    if wind_speed_ms >= 8:
        return 1.35
    if wind_speed_ms >= 5:
        return 1.15
    return 1.0


# Sync alias for consistency across tests and pipelines
get_weather_sync = get_current_weather
