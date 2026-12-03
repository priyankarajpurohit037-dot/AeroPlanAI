"""
AeroPlan-Agent :: Satellite Intelligence Agent (Agent 5)

Ingests and contextualizes satellite-derived earth observation data:
- NASA FIRMS near-real-time active fire & thermal anomaly hotspots.
- Sentinel-2 multi-spectral scene metadata.
- Explicit provenance tagging: clarifies that satellite feeds are observational
  periodic passes with distinct revisit latencies, NOT live CCTV feeds.
- Provides temporal comparison across available satellite observations.
"""
import time
import datetime as dt
import logging
from typing import Dict, Any, List
from backend.agents.state import AeroPlanState
from backend.services import satellite_service

logger = logging.getLogger("aeroplan.agent.satellite")


def satellite_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()
    lat, lon = float(state["latitude"]), float(state["longitude"])
    prev_obs = state.get("previous_satellite_obs")

    # Ingest satellite observation and compute multi-temporal change / spread
    satellite_context = satellite_service.get_satellite_scene_analysis(lat, lon, previous_obs=prev_obs)

    state["satellite"] = satellite_context
    state["satellite_context"] = satellite_context
    state["satellite_spread"] = satellite_context.get("spread_analysis", {})

    _log(
        state,
        "SatelliteIntelligenceAgent",
        "satellite_ingest_and_corroborate",
        f"lat={lat:.4f}, lon={lon:.4f}",
        f"hotspots={satellite_context['hotspot_count']} | spread_detected={satellite_context.get('spread_analysis', {}).get('spread_detected', False)} | provenance={satellite_context['provenance']}",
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

