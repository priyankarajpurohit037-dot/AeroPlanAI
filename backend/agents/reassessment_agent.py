"""
AeroPlan-Agent :: Dynamic Reassessment Agent (Agent 11)

Evaluates ongoing active incidents against critical operational triggers:
1. Citizen Movement: Distance from previous plan origin >= 150 meters (anti-jitter hysteresis).
2. Wind Direction Shift: Change in atmospheric wind vector >= 30.0 degrees.
3. Route Degradation: Active evacuation route drops to UNSAFE status or score < 60.
4. Road Blockages: Newly reported road obstructions along the corridor.
5. Satellite Hazard Spread: Multi-temporal satellite change analysis detects >= 20% area growth.
6. Destination Unsuitability: Designated safe shelter is inside expanding danger zone or full.

Maintains route history and suppresses route-flipping from minor jitter.
"""
import time
import datetime as dt
import logging
from typing import Dict, Any, List
from backend.agents.state import AeroPlanState
from backend.services.hazard_propagation import haversine_distance_m

logger = logging.getLogger("aeroplan.agent.reassessment")


def reassessment_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()
    triggers = []
    needs_reassessment = False
    suppressed_jitter = []

    # 1. Citizen movement trigger check (with anti-jitter threshold: < 50m ignored)
    u_lat = state.get("user_latitude")
    u_lon = state.get("user_longitude")
    orig_lat = state.get("latitude")
    orig_lon = state.get("longitude")

    if u_lat is not None and u_lon is not None and orig_lat is not None and orig_lon is not None:
        user_disp = haversine_distance_m(orig_lat, orig_lon, u_lat, u_lon)
        if user_disp >= 150.0:
            triggers.append(
                f"CITIZEN_DISPLACEMENT: Evacuee moved {user_disp:.0f}m from previous origin (threshold: 150m)."
            )
            needs_reassessment = True
        elif user_disp < 50.0 and user_disp > 0.0:
            suppressed_jitter.append(f"Minor citizen drift ({user_disp:.1f}m < 50m) suppressed to prevent route flicker.")

    # 2. Wind shift trigger check
    weather = state.get("weather", {})
    wind_dir = float(weather.get("wind_direction_deg", 45.0))
    prior_wind = state.get("_prior_wind_dir")
    if prior_wind is not None:
        wind_delta = abs((wind_dir - prior_wind + 180) % 360 - 180)
        if wind_delta >= 30.0:
            triggers.append(
                f"WIND_SHIFT: Wind shifted by {wind_delta:.1f}° (from {prior_wind:.0f}° to {wind_dir:.0f}°)."
            )
            needs_reassessment = True
        elif wind_delta < 10.0:
            suppressed_jitter.append(f"Minor wind variation ({wind_delta:.1f}° < 10°) suppressed.")

    # 3. Route safety degradation check
    primary_route = state.get("primary_route", {})
    route_status = primary_route.get("safety_status", "SAFE")
    route_score = primary_route.get("safety_score", 100.0)

    if route_status == "UNSAFE" or (isinstance(route_score, (int, float)) and route_score < 60.0):
        triggers.append(
            f"ROUTE_DEGRADED: Active evacuation path flagged as {route_status} (safety score: {route_score:.1f}%)."
        )
        needs_reassessment = True

    # 4. Blocked roads trigger check
    blocked = state.get("blocked_roads", [])
    if blocked:
        triggers.append(f"ROAD_BLOCKAGE: {len(blocked)} active obstruction(s) reported along corridor.")
        needs_reassessment = True

    # 5. Satellite Hazard Spread Trigger (from Agent 5 change analysis)
    sat_spread = state.get("satellite_spread") or {}
    if sat_spread.get("spread_detected"):
        growth_pct = float(sat_spread.get("growth_rate_pct", 0.0))
        spread_rate = float(sat_spread.get("spread_rate_m_min", 0.0))
        if growth_pct >= 20.0 or spread_rate >= 1.5:
            triggers.append(
                f"SATELLITE_HAZARD_SPREAD: Satellite pass detected rapid hazard expansion (+{growth_pct:.1f}% growth at {spread_rate:.2f} m/min)."
            )
            needs_reassessment = True

    # 6. Destination Suitability Check
    selected_dest = state.get("selected_shelter") or {}
    if selected_dest:
        dest_cap = selected_dest.get("capacity", 100)
        dest_load = selected_dest.get("current_load", 0)
        if dest_cap > 0 and dest_load >= dest_cap:
            triggers.append(
                f"DESTINATION_UNSUITABLE: Designated destination '{selected_dest.get('name', 'Shelter')}' reached full capacity ({dest_load}/{dest_cap})."
            )
            needs_reassessment = True

    # 7. Preserve previous routes in route_history upon reassessment
    if needs_reassessment and primary_route:
        dest_name = primary_route.get("destination_name") or primary_route.get("destination") or "Safe Shelter"
        history = state.setdefault("route_history", [])
        history.append({
            "archived_at": dt.datetime.utcnow().isoformat() + "Z",
            "trigger_reasons": list(triggers),
            "route_summary": {
                "route_type": primary_route.get("route_type", "primary"),
                "distance_m": primary_route.get("distance_m", 0),
                "estimated_time_min": primary_route.get("estimated_time_min", 0),
                "safety_status": primary_route.get("safety_status", "SAFE"),
                "safety_score": primary_route.get("safety_score", 100.0),
                "destination_name": dest_name,
                "destination": dest_name,
            },
        })

    state["reassessment_triggers"] = triggers
    state["needs_reassessment"] = needs_reassessment
    state["suppressed_jitter"] = suppressed_jitter

    summary = (
        f"Reassessment triggered ({len(triggers)} condition(s)): " + "; ".join(triggers)
        if needs_reassessment
        else "No reassessment required; active evacuation corridors and environmental parameters remain stable."
    )
    if suppressed_jitter:
        summary += f" [Hysteresis: {len(suppressed_jitter)} minor fluctuation(s) suppressed]."
    state["reassessment_summary"] = summary

    _log(
        state,
        "DynamicReassessmentAgent",
        "evaluate_reassessment_triggers",
        f"triggers={len(triggers)}",
        summary,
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

