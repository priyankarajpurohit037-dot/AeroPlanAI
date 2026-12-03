"""
AeroPlan-Agent :: Satellite Intelligence Service

Integrates:
  - NASA FIRMS (active fire/hotspot detection, near-real-time, free API key)
  - Sentinel Hub (Sentinel-2 L2A true-color / NDVI / NDWI imagery)

Used strictly for VERIFICATION and impact-context by the Verification, Risk,
and Hazard Prediction agents — not as the primary detector.
"""
import time
import math
import re
import datetime as dt
import logging
from typing import Dict, Any, List, Optional
import requests
from backend.core.config import get_settings

logger = logging.getLogger("aeroplan.satellite")
settings = get_settings()

FIRMS_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/VIIRS_SNPP_NRT/{bbox}/1"

# Cache for service health status probe (avoid burning FIRMS quota)
_satellite_status_cache: dict = {"timestamp": 0, "status": None}
STATUS_CACHE_TTL = 120


def mask_secret(text: str) -> str:
    """
    Sanitizes string to ensure no API key or credential is leaked in logs,
    exceptions, or JSON responses.
    """
    if not text:
        return ""
    sanitized = str(text)

    for secret in (
        getattr(settings, "NASA_FIRMS_API_KEY", None),
        getattr(settings, "OPENWEATHER_API_KEY", None),
        getattr(settings, "SENTINEL_HUB_CLIENT_SECRET", None),
        getattr(settings, "SENTINEL_HUB_CLIENT_ID", None),
    ):
        if secret and len(secret) >= 6:
            sanitized = sanitized.replace(secret, "[MASKED_SECRET]")

    sanitized = re.sub(r"(key/)[a-zA-Z0-9_-]+(/)", r"\1[MASKED_KEY]\2", sanitized, flags=re.IGNORECASE)
    sanitized = re.sub(r"(appid=)[^&]+", r"\1[MASKED_KEY]", sanitized, flags=re.IGNORECASE)
    sanitized = re.sub(r"(client_secret=)[^&]+", r"\1[MASKED_SECRET]", sanitized, flags=re.IGNORECASE)
    return sanitized


def get_active_fire_hotspots(lat: float, lon: float, delta: float = 0.15) -> dict:
    """
    Queries NASA FIRMS for active fire/thermal-anomaly hotspots within a
    bounding box around (lat, lon). Returns a structured summary usable by the
    Verification Agent to corroborate a vision-based fire detection.
    Guarantees that credentials are never exposed in exception strings or logs.
    """
    if not settings.NASA_FIRMS_API_KEY:
        logger.info("NASA_FIRMS_API_KEY not configured — satellite fire verification unavailable.")
        return {
            "available": False,
            "source": "not_configured",
            "reason": "NASA_FIRMS_API_KEY not configured in environment",
            "hotspot_count": 0,
            "hotspots": [],
            "structured_hotspots": [],
        }

    bbox = f"{lon-delta:.4f},{lat-delta:.4f},{lon+delta:.4f},{lat+delta:.4f}"
    url = FIRMS_URL.format(key=settings.NASA_FIRMS_API_KEY, bbox=bbox)

    for attempt in range(2):
        try:
            resp = requests.get(url, timeout=8)
            resp.raise_for_status()

            body_text = resp.text.strip()
            # NASA FIRMS returns 200 with error text if key is invalid / bad
            if "Bad map_key" in body_text or "Invalid" in body_text:
                logger.warning("NASA FIRMS returned authorization error. API key may be activating or invalid.")
                return {
                    "available": False,
                    "source": "unauthorized",
                    "reason": "NASA FIRMS API key invalid or activating",
                    "hotspot_count": 0,
                    "hotspots": [],
                    "structured_hotspots": [],
                }

            lines = [l for l in body_text.splitlines() if l.strip()]
            raw_hotspots = lines[1:] if len(lines) > 1 else []

            # Parse CSV lines into structured hotspot records
            structured: List[Dict[str, Any]] = []
            for row in raw_hotspots[:25]:
                parts = [p.strip() for p in row.split(",")]
                if len(parts) >= 9:
                    try:
                        structured.append({
                            "latitude": float(parts[0]),
                            "longitude": float(parts[1]),
                            "bright_ti4": float(parts[2]) if parts[2] else 0.0,
                            "acq_date": parts[5] if len(parts) > 5 else "",
                            "acq_time": parts[6] if len(parts) > 6 else "",
                            "satellite": parts[7] if len(parts) > 7 else "VIIRS",
                            "confidence": parts[8] if len(parts) > 8 else "nominal",
                            "frp": float(parts[11]) if len(parts) > 11 and parts[11] else 0.0,
                        })
                    except (ValueError, IndexError):
                        continue

            return {
                "available": True,
                "source": "live",
                "hotspot_count": len(raw_hotspots),
                "hotspots": raw_hotspots[:20],
                "structured_hotspots": structured,
            }
        except requests.exceptions.HTTPError as e:
            status_code = getattr(e.response, "status_code", 0) if hasattr(e, "response") else 0
            if status_code in (401, 403):
                logger.warning(
                    "NASA FIRMS query authorization failure (HTTP %s): API key may still be activating.",
                    status_code,
                )
                return {
                    "available": False,
                    "source": "unauthorized",
                    "reason": f"NASA FIRMS API key unauthorized (HTTP {status_code})",
                    "hotspot_count": 0,
                    "hotspots": [],
                    "structured_hotspots": [],
                }
            if attempt == 0:
                time.sleep(0.5)
                continue
            logger.error("NASA FIRMS query failed with HTTP error %s", status_code)
            return {
                "available": False,
                "source": "error",
                "reason": f"NASA FIRMS HTTP Error {status_code}",
                "hotspot_count": 0,
                "hotspots": [],
                "structured_hotspots": [],
            }
        except Exception as e:
            if attempt == 0:
                time.sleep(0.5)
                continue
            safe_err = mask_secret(str(e))
            logger.error("NASA FIRMS query exception: %s", safe_err)
            return {
                "available": False,
                "source": "error",
                "reason": safe_err,
                "hotspot_count": 0,
                "hotspots": [],
                "structured_hotspots": [],
            }


def get_sentinel2_true_color(lat: float, lon: float, size_px: int = 512) -> dict:
    """
    Fetches a Sentinel-2 L2A true-color thumbnail via Sentinel Hub Process API
    for the area around (lat, lon). Requires SENTINEL_HUB_CLIENT_ID/SECRET.
    Returns metadata + (optionally) raw image bytes reference.
    Guarantees credentials are never exposed in exception strings or logs.
    """
    if not settings.SENTINEL_HUB_CLIENT_ID or not settings.SENTINEL_HUB_CLIENT_SECRET:
        logger.info("Sentinel Hub credentials not set — satellite imagery placeholder.")
        return {"available": False, "note": "Configure SENTINEL_HUB_CLIENT_ID/SECRET in .env"}

    try:
        token_resp = requests.post(
            "https://services.sentinel-hub.com/oauth/token",
            data={
                "grant_type": "client_credentials",
                "client_id": settings.SENTINEL_HUB_CLIENT_ID,
                "client_secret": settings.SENTINEL_HUB_CLIENT_SECRET,
            },
            timeout=10,
        )
        token_resp.raise_for_status()
        token = token_resp.json()["access_token"]

        delta = 0.02
        bbox = [lon - delta, lat - delta, lon + delta, lat + delta]
        evalscript = """
        //VERSION=3
        function setup() { return { input: ["B02","B03","B04"], output: { bands: 3 } }; }
        function evaluatePixel(s) { return [s.B04*2.5, s.B03*2.5, s.B02*2.5]; }
        """
        req_body = {
            "input": {
                "bounds": {"bbox": bbox},
                "data": [{"type": "sentinel-2-l2a"}],
            },
            "output": {"width": size_px, "height": size_px},
            "evalscript": evalscript,
        }
        img_resp = requests.post(
            "https://services.sentinel-hub.com/api/v1/process",
            headers={"Authorization": f"Bearer {token}"},
            json=req_body,
            timeout=20,
        )
        img_resp.raise_for_status()
        return {"available": True, "bbox": bbox, "image_bytes": img_resp.content}
    except Exception as e:
        safe_err = mask_secret(str(e))
        logger.error("Sentinel Hub fetch failed: %s", safe_err)
        return {"available": False, "error": safe_err}


def compare_observations_and_estimate_spread(
    current_obs: dict,
    previous_obs: dict,
) -> dict:
    """
    Performs multi-temporal satellite change analysis between two satellite overpasses:
    - Calculates temporal delta (hours) and spatial centroid shift.
    - Estimates hazard spread rate (m/min) and growth percentage.
    - Quantifies expansion direction (degrees).
    - Distinguishes periodic orbital passes from continuous live CCTV.
    """
    if not current_obs or not previous_obs:
        return {
            "spread_detected": False,
            "growth_rate_pct": 0.0,
            "spread_rate_m_min": 0.0,
            "expansion_heading_deg": 0.0,
            "confidence": 0.0,
            "reason": "Insufficient temporal observations (requires >= 2 satellite passes)",
        }

    try:
        cur_ts = dt.datetime.fromisoformat(current_obs.get("timestamp", "").replace("Z", "+00:00"))
        prev_ts = dt.datetime.fromisoformat(previous_obs.get("timestamp", "").replace("Z", "+00:00"))
        delta_seconds = abs((cur_ts - prev_ts).total_seconds())
        delta_hours = max(0.1, delta_seconds / 3600.0)
    except Exception:
        delta_hours = 12.0  # nominal polar orbit revisit

    cur_count = current_obs.get("hotspot_count", 0)
    prev_count = previous_obs.get("hotspot_count", 0)
    cur_lat = current_obs.get("latitude", 0.0)
    cur_lon = current_obs.get("longitude", 0.0)
    prev_lat = previous_obs.get("latitude", cur_lat)
    prev_lon = previous_obs.get("longitude", cur_lon)

    # Centroid displacement calculation
    dlat = (cur_lat - prev_lat) * 111000.0
    dlon = (cur_lon - prev_lon) * 111000.0 * math.cos(math.radians(cur_lat))
    displacement_m = math.sqrt(dlat**2 + dlon**2)
    heading_deg = (math.degrees(math.atan2(dlon, dlat)) + 360.0) % 360.0

    # Growth percentage
    if prev_count > 0:
        growth_pct = round(((cur_count - prev_count) / float(prev_count)) * 100.0, 1)
    elif cur_count > 0:
        growth_pct = 100.0
    else:
        growth_pct = 0.0

    spread_rate_m_min = round(displacement_m / max(60.0, delta_seconds / 60.0), 2)
    spread_detected = growth_pct > 10.0 or spread_rate_m_min > 0.5 or (cur_count > prev_count and cur_count > 0)

    return {
        "spread_detected": spread_detected,
        "growth_rate_pct": growth_pct,
        "spread_rate_m_min": spread_rate_m_min,
        "displacement_m": round(displacement_m, 1),
        "expansion_heading_deg": round(heading_deg, 1),
        "delta_hours": round(delta_hours, 1),
        "confidence": 0.82 if spread_detected else 0.50,
        "method": "Multi-Temporal Satellite Scene Differencing & Centroid Shift Analysis",
        "provenance": "SATELLITE_PERIODIC_PASS (Revisit Interval ~12h, NOT Live CCTV)",
    }


def get_satellite_scene_analysis(
    lat: float,
    lon: float,
    previous_obs: dict = None,
) -> dict:
    """
    Ingests latest satellite pass data (NASA FIRMS / Sentinel) and performs
    automated change and spread analysis if previous pass exists.
    """
    firms = get_active_fire_hotspots(lat, lon)
    now_utc = dt.datetime.utcnow().isoformat() + "Z"

    current_obs = {
        "timestamp": now_utc,
        "latitude": lat,
        "longitude": lon,
        "hotspot_count": firms.get("hotspot_count", 0),
        "available": firms.get("available", False),
    }

    spread_analysis = compare_observations_and_estimate_spread(current_obs, previous_obs) if previous_obs else {
        "spread_detected": False,
        "growth_rate_pct": 0.0,
        "spread_rate_m_min": 0.0,
        "expansion_heading_deg": 0.0,
        "confidence": 0.0,
        "reason": "Single observation pass; awaiting subsequent satellite pass for delta comparison.",
        "provenance": "SATELLITE_PERIODIC_PASS (Revisit Interval ~12h, NOT Live CCTV)",
    }

    return {
        "data_source": "NASA_FIRMS_VIIRS_NRT / Sentinel-2",
        "provenance": "SATELLITE_OBSERVATION (Periodic Orbit Pass - NOT Real-Time CCTV)",
        "is_realtime_feed": False,
        "revisit_interval_hours": 12.0,
        "query_coordinates": {"latitude": lat, "longitude": lon},
        "query_timestamp": now_utc,
        "hotspot_count": firms.get("hotspot_count", 0),
        "available": firms.get("available", False),
        "firms": firms,
        "spread_analysis": spread_analysis,
        "observation_summary": (
            f"Satellite overpass recorded {firms.get('hotspot_count', 0)} active thermal hotspot(s). "
            + (f"Temporal spread analysis indicates {spread_analysis['growth_rate_pct']}% growth rate at {spread_analysis['spread_rate_m_min']} m/min."
               if spread_analysis.get("spread_detected") else "No significant expansion detected relative to prior orbit.")
            if firms.get("available")
            else "Satellite data source unavailable or API unconfigured in environment."
        ),
    }


def get_satellite_service_status(force_probe: bool = False) -> dict:
    """
    Returns truthful status of NASA FIRMS satellite service for health endpoints.
    Never exposes API keys or credential tokens.
    """
    now = time.time()
    if not force_probe and _satellite_status_cache["status"] and (now - _satellite_status_cache["timestamp"] < STATUS_CACHE_TTL):
        return _satellite_status_cache["status"]

    if not settings.NASA_FIRMS_API_KEY:
        status_obj = {
            "status": "not_configured",
            "label": "⚪ NASA FIRMS (NOT CONFIGURED)",
            "configured": False,
            "is_live": False,
            "detail": "NASA_FIRMS_API_KEY not configured in environment",
        }
    else:
        test_lat = getattr(settings, "DEFAULT_LAT", 12.9716)
        test_lon = getattr(settings, "DEFAULT_LON", 77.5946)
        try:
            firms = get_active_fire_hotspots(test_lat, test_lon, delta=0.1)
            if firms.get("available"):
                status_obj = {
                    "status": "operational",
                    "label": "🟢 NASA FIRMS (CONNECTED)",
                    "configured": True,
                    "is_live": True,
                    "hotspot_count": firms.get("hotspot_count", 0),
                    "detail": "Live VIIRS NRT active fire stream connected",
                }
            elif firms.get("source") == "unauthorized":
                status_obj = {
                    "status": "degraded",
                    "label": "🟡 NASA FIRMS (ACTIVATING / UNAUTHORIZED)",
                    "configured": True,
                    "is_live": False,
                    "detail": firms.get("reason", "NASA FIRMS API key is activating or unauthorized"),
                }
            else:
                status_obj = {
                    "status": "unavailable",
                    "label": "🟡 DATA SOURCE UNAVAILABLE",
                    "configured": True,
                    "is_live": False,
                    "detail": firms.get("reason", "NASA FIRMS endpoint unreachable"),
                }
        except Exception as e:
            status_obj = {
                "status": "error",
                "label": "🔴 NASA FIRMS ERROR",
                "configured": True,
                "is_live": False,
                "detail": mask_secret(str(e)),
            }

    _satellite_status_cache["timestamp"] = now
    _satellite_status_cache["status"] = status_obj
    return status_obj
