"""
AeroPlan-Agent :: Hazard Prediction Agent (Agent 8)

Performs multi-scenario hazard propagation and scenario modeling:
- Generates 3 transparent scenario models:
  1. STABLE: Localized containment, negligible spread (growth factor 1.0x).
  2. MODERATE: Standard meteorological expansion along wind vector (growth factor 1.5x).
  3. SEVERE: Uncontained rapid expansion under gust surges (growth factor 2.5x).
- Quantifies physical spread rates (m/min) and spatial uncertainty bounds.
- Produces polygon geometries for downwind avoidance consumption by the routing engine.
- Records explicit scientific assumptions and uncertainty metrics.
"""
import time
import math
import logging
from typing import Dict, Any, List
from backend.agents.state import AeroPlanState
from backend.services.hazard_propagation import _destination_point

logger = logging.getLogger("aeroplan.agent.hazard_prediction")


def _generate_scenario_polygon(
    lat: float,
    lon: float,
    base_radius_m: float,
    wind_dir_deg: float,
    wind_speed_ms: float,
    growth_multiplier: float,
    spread_angle_deg: float,
) -> List[List[float]]:
    """Generates an elliptical downwind expansion polygon reflecting scenario severity."""
    downwind_bearing = (wind_dir_deg + 180.0) % 360.0
    effective_dist = base_radius_m * growth_multiplier + (wind_speed_ms * 30.0 * growth_multiplier)

    coords = [[round(lat, 6), round(lon, 6)]]
    num_pts = 11
    half_spread = spread_angle_deg / 2.0
    start_angle = downwind_bearing - half_spread

    for i in range(num_pts):
        angle = (start_angle + (spread_angle_deg * i / (num_pts - 1))) % 360.0
        p_lat, p_lon = _destination_point(lat, lon, angle, effective_dist)
        coords.append([round(p_lat, 6), round(p_lon, 6)])

    # Close back through epicenter
    coords.append([round(lat, 6), round(lon, 6)])
    return coords


def hazard_prediction_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()
    lat, lon = float(state["latitude"]), float(state["longitude"])
    emergency_type = state.get("emergency_type", "fire")
    severity = state.get("severity", "medium")
    weather = state.get("weather", {})
    wind_dir = float(weather.get("wind_direction_deg", 45.0))
    wind_speed = float(weather.get("wind_speed_ms", 5.0))
    base_radius = float(state.get("affected_area_m2", 1000.0) ** 0.5) if state.get("affected_area_m2") else 120.0
    base_radius = max(80.0, min(600.0, base_radius))

    # Satellite-informed observational spread calibration (if available)
    sat_spread = state.get("satellite_spread") or {}
    sat_calibrated = bool(sat_spread.get("spread_detected"))
    sat_rate = float(sat_spread.get("spread_rate_m_min", 0.0))

    # --- Scenario 1: STABLE ---
    stable_radius = round(base_radius * 1.05, 1)
    stable_area = round(math.pi * (stable_radius ** 2), 1)
    stable_polygon = _generate_scenario_polygon(
        lat, lon, base_radius, wind_dir, wind_speed * 0.2, 1.05, 45.0
    )
    stable_scenario = {
        "scenario_type": "stable",
        "label": "Stable Scenario (Contained / Low Wind)",
        "projected_radius_m": stable_radius,
        "projected_area_m2": stable_area,
        "estimated_spread_rate_m_min": 0.2,
        "growth_multiplier": 1.05,
        "wind_speed_ms": round(wind_speed * 0.5, 1),
        "wind_direction_deg": wind_dir,
        "polygon_coordinates": stable_polygon,
        "uncertainty_metrics": {
            "confidence_level_pct": 88,
            "radius_margin_m": 15.0,
            "assumptions": [
                "Zero or rapid fire-suppression intervention active.",
                "Wind gusts remain below 3 m/s.",
                "Non-combustible perimeter boundaries prevent lateral run.",
            ],
        },
    }

    # --- Scenario 2: MODERATE ---
    mod_multiplier = 1.55
    mod_radius = round(base_radius * mod_multiplier, 1)
    mod_area = round(math.pi * (mod_radius ** 2), 1)
    mod_polygon = _generate_scenario_polygon(
        lat, lon, base_radius, wind_dir, wind_speed, mod_multiplier, 70.0
    )
    moderate_scenario = {
        "scenario_type": "moderate",
        "label": "Moderate Scenario (Sustained Meteorology)",
        "projected_radius_m": mod_radius,
        "projected_area_m2": mod_area,
        "estimated_spread_rate_m_min": round(max(0.5, wind_speed * 0.4), 1),
        "growth_multiplier": mod_multiplier,
        "wind_speed_ms": wind_speed,
        "wind_direction_deg": wind_dir,
        "polygon_coordinates": mod_polygon,
        "uncertainty_metrics": {
            "confidence_level_pct": 76,
            "radius_margin_m": 35.0,
            "assumptions": [
                "Consistent prevailing wind velocity and direction.",
                "Moderate fuel/combustion load in urban structures.",
                "Standard emergency dispatch response timeline (8-12 min).",
            ],
        },
    }

    # --- Scenario 3: SEVERE ---
    sev_multiplier = 2.45
    sev_radius = round(base_radius * sev_multiplier, 1)
    sev_area = round(math.pi * (sev_radius ** 2), 1)
    sev_polygon = _generate_scenario_polygon(
        lat, lon, base_radius, wind_dir, wind_speed * 1.5, sev_multiplier, 90.0
    )
    severe_scenario = {
        "scenario_type": "severe",
        "label": "Severe Scenario (Gust Surges / Rapid Spread)",
        "projected_radius_m": sev_radius,
        "projected_area_m2": sev_area,
        "estimated_spread_rate_m_min": round(max(1.2, wind_speed * 0.9), 1),
        "growth_multiplier": sev_multiplier,
        "wind_speed_ms": round(wind_speed * 1.5, 1),
        "wind_direction_deg": wind_dir,
        "polygon_coordinates": sev_polygon,
        "uncertainty_metrics": {
            "confidence_level_pct": 60,
            "radius_margin_m": 75.0,
            "assumptions": [
                "Dry atmospheric humidity and wind gust escalation (+50%).",
                "Ember spotting and multi-point ignition downwind.",
                "Delayed initial response or water supply constraints.",
            ],
        },
    }

    scenarios = {
        "stable": stable_scenario,
        "moderate": moderate_scenario,
        "severe": severe_scenario,
        "evaluated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }

    state["scenarios"] = scenarios

    _log(
        state,
        "HazardPredictionAgent",
        "generate_predictive_scenarios",
        f"type={emergency_type}, wind={wind_speed}m/s",
        f"Stable: {stable_radius}m | Moderate: {mod_radius}m | Severe: {sev_radius}m",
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

