"""
AeroPlan-Agent :: Geospatial Intelligence Agent

Uses OpenStreetMap (via OSMnx) to enumerate nearby critical infrastructure
and candidate safe zones around the emergency location. Skipped entirely
for false alarms to save time/bandwidth.
"""
import time
import logging
import concurrent.futures
from backend.agents.state import AeroPlanState
from backend.services import osm_service
from backend.services.hazard_propagation import calculate_danger_zones

logger = logging.getLogger("aeroplan.agent.geospatial")


def geospatial_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()

    if not state.get("is_true_emergency"):
        state["danger_zones"] = None
        _log(state, "GeospatialIntelligenceAgent", "skip", "false_alarm", "skipped", t0)
        return state

    lat, lon = state["latitude"], state["longitude"]
    em_type = state.get("emergency_type", "fire")
    sev = state.get("severity", "medium")
    weather = state.get("weather", {})
    area_m2 = state.get("affected_area_m2", 0.0)

    # 1. Calculate multi-tier danger zones and directional risk cone
    danger_zones = calculate_danger_zones(
        incident_lat=lat,
        incident_lon=lon,
        emergency_type=em_type,
        severity=sev,
        weather=weather,
        affected_area_m2=area_m2,
    )
    state["danger_zones"] = danger_zones

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            f_hosp = executor.submit(osm_service.find_nearby_amenities, lat, lon, "hospital")
            f_fire = executor.submit(osm_service.find_nearby_amenities, lat, lon, "fire_station")
            f_pol = executor.submit(osm_service.find_nearby_amenities, lat, lon, "police")
            f_safe = executor.submit(osm_service.identify_safe_zones, lat, lon)

            try:
                state["nearby_hospitals"] = f_hosp.result(timeout=10)
            except Exception as e:
                logger.warning(f"Geospatial Agent: hospitals query issue ({e})")
                state["nearby_hospitals"] = []

            try:
                state["nearby_fire_stations"] = f_fire.result(timeout=10)
            except Exception as e:
                logger.warning(f"Geospatial Agent: fire stations query issue ({e})")
                state["nearby_fire_stations"] = []

            try:
                state["nearby_police_stations"] = f_pol.result(timeout=10)
            except Exception as e:
                logger.warning(f"Geospatial Agent: police stations query issue ({e})")
                state["nearby_police_stations"] = []

            try:
                state["safe_zones"] = f_safe.result(timeout=10)
            except Exception as e:
                logger.warning(f"Geospatial Agent: safe zones query issue ({e})")
                state["safe_zones"] = []
    except Exception as e:
        logger.error(f"Geospatial Agent: OSM lookup failed ({e}); continuing with empty results.")
        state.setdefault("nearby_hospitals", [])
        state.setdefault("nearby_fire_stations", [])
        state.setdefault("nearby_police_stations", [])
        state.setdefault("safe_zones", [])

    # Blocked roads inferred from vision detections of type obstruction
    blocked = []
    for d in state.get("detections", []):
        if d["label"] in ("blocked_road", "fallen_tree", "collapsed_building", "road_accident"):
            blocked.append((lat, lon))  # coarse: treat incident point as blocked node
    state["blocked_roads"] = blocked

    _log(state, "GeospatialIntelligenceAgent", "map_context",
         f"({lat:.4f},{lon:.4f})",
         f"hospitals={len(state['nearby_hospitals'])}, safe_zones={len(state['safe_zones'])}, danger_radius={danger_zones['immediate_danger']['radius_m']}m", t0)
    return state


def _log(state, agent, action, inp, out, t0):
    logs = state.setdefault("agent_logs", [])
    logs.append({
        "agent_name": agent, "action": action,
        "input_summary": inp, "output_summary": out,
        "duration_ms": round((time.time() - t0) * 1000, 1),
    })
