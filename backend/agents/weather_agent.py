"""
AeroPlan-Agent :: Weather Intelligence Agent (Agent 6)

Retrieves real-time atmospheric and meteorological conditions for the incident:
- Live Open-Meteo API query (open public API, no key required).
- OpenWeatherMap integration where credentials exist.
- TTL in-memory caching and graceful synthetic fallback.
- Computes atmospheric downwind plume dispersion parameters:
  downwind bearing, effective wind velocity, and smoke/ember spread risk.
- Explicit provenance tagging: LIVE_API vs CACHED vs FALLBACK.
"""
import time
import datetime as dt
import logging
from typing import Dict, Any
from backend.agents.state import AeroPlanState
from backend.services import weather_service

logger = logging.getLogger("aeroplan.agent.weather")


def weather_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()
    lat, lon = float(state["latitude"]), float(state["longitude"])

    # 1. Fetch current weather with caching & multi-tier fallback
    weather_data = weather_service.get_current_weather(lat, lon)

    # 2. Derive atmospheric dispersion metrics
    wind_dir = float(weather_data.get("wind_direction_deg", 45.0))
    wind_speed = float(weather_data.get("wind_speed_ms", 5.0))
    downwind_bearing = (wind_dir + 180.0) % 360.0

    plume_metrics = {
        "downwind_bearing_deg": round(downwind_bearing, 1),
        "dispersion_risk": "HIGH" if wind_speed > 10.0 else ("MODERATE" if wind_speed > 4.0 else "LOW"),
        "plume_length_factor": round(1.0 + (wind_speed / 10.0), 2),
        "atmospheric_stability": "UNSTABLE" if weather_data.get("temperature_c", 25.0) > 32.0 else "NEUTRAL",
    }
    weather_data["atmospheric_plume"] = plume_metrics

    state["weather"] = weather_data

    _log(
        state,
        "WeatherIntelligenceAgent",
        "fetch_meteorology",
        f"lat={lat:.4f}, lon={lon:.4f}",
        f"source={weather_data.get('source')} | wind={wind_speed}m/s @ {wind_dir}deg -> plume @ {downwind_bearing:.1f}deg",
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

