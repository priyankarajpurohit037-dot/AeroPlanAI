"""
AeroPlan-Agent :: Explainable AI Agent

Synthesizes the full reasoning chain (Monitoring -> Vision -> Verification
-> Risk -> Geospatial -> Planning) into a human-readable explanation, so
every decision the system makes is auditable by first responders.

If ANTHROPIC_API_KEY is configured, uses Claude to produce a fluent natural
-language narrative from the structured reasoning chain. Otherwise falls
back to a deterministic template — the system is fully explainable either
way, the LLM only improves readability.
"""
import time
import logging
from backend.agents.state import AeroPlanState
from backend.core.config import get_settings

logger = logging.getLogger("aeroplan.agent.xai")
settings = get_settings()


def _build_reasoning_chain(state: AeroPlanState) -> list:
    chain = []
    # Agent 1: Monitoring
    chain.append({
        "step": "Monitoring Agent (Agent 1)",
        "detail": f"Signal acquired from {state.get('source', 'webcam')} (Camera status: {state.get('camera_status', 'active')}).",
    })

    # Agent 2: Vision Detection
    raw_dets = state.get("raw_detections", state.get("detections", []))
    raw_summary = [f"{d['label']} ({int(d.get('confidence', 0)*100)}%)" for d in raw_dets]
    chain.append({
        "step": "Vision Detection Agent (Agent 2)",
        "detail": f"Detected {len(raw_dets)} object(s)/cue(s): {', '.join(raw_summary) if raw_summary else 'No hazard signatures'}",
    })

    # Agent 3: Verification
    notes = state.get("verification_notes", [])
    chain.append({
        "step": "Verification Agent (Agent 3)",
        "detail": "; ".join(notes) if notes else f"Emergency verified: {state.get('is_true_emergency', False)} ({int(state.get('emergency_confidence', 0)*100)}% confidence).",
    })

    # Agent 4: Scene Understanding
    scene_summary = state.get("scene_summary") or state.get("scene_analysis", {}).get("scene_summary", "Scene geometry and spatial proximity analyzed.")
    chain.append({
        "step": "Scene Understanding Agent (Agent 4)",
        "detail": scene_summary,
    })

    # Agent 5: Satellite Intelligence
    sat = state.get("satellite", state.get("satellite_context", {}))
    chain.append({
        "step": "Satellite Intelligence Agent (Agent 5)",
        "detail": sat.get("observation_summary", "Satellite thermal anomaly observation ingested."),
    })

    # Agent 6: Weather Intelligence
    weather = state.get("weather", {})
    w_summary = f"Temp: {weather.get('temperature_c', '-')}°C, Wind: {weather.get('wind_speed_ms', '-')} m/s @ {weather.get('wind_direction_deg', 0):.0f}°, Humidity: {weather.get('humidity_pct', '-')}%, Rainfall: {weather.get('rainfall_mm', 0)} mm ({weather.get('source', 'local')})"
    chain.append({
        "step": "Weather Intelligence Agent (Agent 6)",
        "detail": f"Meteorological context: {w_summary}",
    })

    if state.get("is_true_emergency"):
        # Agent 7: Risk Assessment
        chain.append({
            "step": "Risk Assessment Agent (Agent 7)",
            "detail": f"Severity={state.get('severity', 'medium').upper()}, Risk Score={state.get('risk_score', 0):.1f}/100, "
                      f"Impact Area={state.get('affected_area_m2', 0):.0f} m², Est. Population={state.get('affected_population_estimate', 0)}",
        })

        # Agent 8: Hazard Prediction
        scenarios = state.get("scenarios", {})
        scen_summary = (
            f"Evaluated 3 scenarios (Stable: {scenarios.get('stable', {}).get('projected_radius_m', '-')}m, "
            f"Moderate: {scenarios.get('moderate', {}).get('projected_radius_m', '-')}m, "
            f"Severe: {scenarios.get('severe', {}).get('projected_radius_m', '-')}m)."
            if scenarios
            else "Predictive hazard scenarios modeled."
        )
        chain.append({
            "step": "Hazard Prediction Agent (Agent 8)",
            "detail": scen_summary,
        })

        # Agent 9: Geospatial Intelligence
        chain.append({
            "step": "Geospatial Intelligence Agent (Agent 9)",
            "detail": f"Infrastructure mapped: {len(state.get('nearby_hospitals', []))} hospital(s), "
                      f"{len(state.get('nearby_fire_stations', []))} fire station(s), "
                      f"{len(state.get('safe_zones', []))} designated civil safe zone(s).",
        })

        # Agent 10: Evacuation Planning
        modes = state.get("routing_modes", {})
        mode_txt = "3-mode comparative routing generated (Mode A: Shortest, Mode B: Current-Risk, Mode C: Future-Scenario)." if modes else "; ".join(state.get("recommendations", []))
        chain.append({
            "step": "Evacuation Planning Agent (Agent 10)",
            "detail": mode_txt,
        })

        # Agent 11: Dynamic Reassessment
        triggers = state.get("reassessment_triggers", [])
        chain.append({
            "step": "Dynamic Reassessment Agent (Agent 11)",
            "detail": f"Monitoring active: {len(triggers)} triggers active." if triggers else "Active monitoring: route parameters stable, no recalculation triggered.",
        })

        # Agent 12: Rescue Coordination
        dispatches = state.get("responder_dispatches", [])
        chain.append({
            "step": "Rescue Coordination Agent (Agent 12)",
            "detail": f"{len(dispatches)} responder unit recommendation(s) formulated for dispatch.",
        })

        # Agent 13: Notification Agent
        alerts = state.get("alerts_dispatched", [])
        chain.append({
            "step": "Notification Agent (Agent 13)",
            "detail": f"{len(alerts)} simulated emergency alert(s) dispatched across SMS/Email/Dashboard/Voice.",
        })

    return chain


def _template_explanation(state: AeroPlanState) -> str:
    is_emergency = state.get("is_true_emergency", False)
    em_type = state.get("emergency_type", "none").replace("_", " ").title()
    conf = int(state.get("emergency_confidence", 0.0) * 100)
    severity = state.get("severity", "none").upper()
    risk_score = state.get("risk_score", 0.0)

    # 1. Situation Summary
    if is_emergency:
        situation = f"A verified {em_type} emergency was confirmed with {conf}% confidence and {severity} severity tier (Risk Score: {risk_score}/100)."
    else:
        notes = state.get("verification_notes", [])
        primary = notes[0] if notes else "Routine environmental baseline observed."
        situation = f"NORMAL STATUS VERIFIED — NO ACTIVE EMERGENCY. {primary}"

    # 2. Detected Evidence
    raw_dets = state.get("raw_detections", state.get("detections", []))
    if raw_dets:
        evidence = ", ".join(f"{d['label'].upper()} ({int(d.get('confidence', 0)*100)}%)" for d in raw_dets)
        evidence += " [Sources: VISION (YOLOv11 + Emergency Cues)]"
    else:
        evidence = "No localized hazard signatures detected in frame. [Source: VISION (Zero Hazard Detections)]"

    # 3. Scene Context
    scene_an = state.get("scene_analysis", {})
    scene_ctx = scene_an.get("scene_summary", "Scene geometry and spatial proximity analyzed.")
    coll_tier = scene_an.get("collision_tier")
    if coll_tier:
        scene_ctx += f" Vehicle interaction tier: {coll_tier} ({scene_an.get('collision_confidence', 0)}/100)."
    flood_st = scene_an.get("flood_status")
    if flood_st and flood_st != "NO FLOOD EVIDENCE":
        scene_ctx += f" Flood evaluation: {flood_st}."
    scene_ctx += " [Source: SCENE REASONING (Pairwise Spatial IoU)]"

    # 4. Environmental Context
    weather = state.get("weather", {})
    w_source = weather.get("source", "synthetic_fallback")
    w_live = "LIVE TELEMETRY" if weather.get("is_live") else "FALLBACK PROFILE"
    w_age = f"{weather.get('data_age_seconds', 0)}s age"
    env_ctx = (
        f"Temperature: {weather.get('temperature_c', '-')}°C, "
        f"Humidity: {weather.get('humidity_pct', '-')}%, "
        f"Wind: {weather.get('wind_speed_ms', '-')} m/s ({weather.get('wind_cardinal', 'N')} / {weather.get('wind_direction_deg', 0):.0f}°), "
        f"Rainfall: {weather.get('rainfall_mm', 0.0)} mm. "
        f"Condition: {weather.get('condition', 'clear').title()} "
        f"[Source: WEATHER ({w_source} - {w_live}, {w_age})]."
    )

    # 5. Risk Factors
    danger_zones = state.get("danger_zones") or {}
    imm_r = danger_zones.get("immediate_danger", {}).get("radius_m", 150)
    if is_emergency:
        area_m2 = state.get("affected_area_m2", 0.0)
        pop_est = state.get("affected_population_estimate", 0)
        risk_factors = (
            f"Assigned Risk Score: {risk_score}/100 ({severity}). "
            f"Immediate Danger Radius: {imm_r:.0f}m. Estimated Impact Area: {area_m2:.0f} m², Population Exposure: {pop_est}. "
            f"[Source: MULTI-FACTOR RISK ENGINE]"
        )
    else:
        risk_factors = "Risk Score: 0/100 (NONE). Zero population or spatial perimeter at risk. [Source: RISK ENGINE (Benign)]"

    # 6. Uncertainties
    firms = state.get("satellite_context", {}).get("firms", {})
    sat_status = "CONFIRMED HOTSPOT" if firms.get("available") and firms.get("hotspot_count", 0) > 0 else (
        "STANDBY / 0 HOTSPOTS IN BUFFER" if firms.get("available") else "UNAVAILABLE (NASA_FIRMS_API_KEY unconfigured)"
    )
    img_q = state.get("image_quality", {})
    q_str = f"Image Quality: {img_q.get('resolution', 'N/A')} ({img_q.get('overall_reliability', 100)}/100 reliability)."
    uncertainties = f"Satellite Context: {sat_status} [Source: SATELLITE (NASA FIRMS)]. {q_str} [Source: SENSOR INTEGRITY]."
    if img_q.get("quality_warning"):
        uncertainties += f" {img_q['quality_warning']}"

    # 7. Recommended Response
    if is_emergency:
        units = state.get("dispatch_units", [])
        units_str = ", ".join(u.replace("_", " ").title() for u in units) if units else "Local First Responders"
        shelter = state.get("selected_shelter", {}).get("name", "Nearest Designated Safe Assembly Point")
        t_mode = state.get("travel_mode", "driving").title()
        rec = f"Simulate dispatch for {units_str}. Direct civilian evacuation towards {shelter} via {t_mode} mode. Follow primary/alternative routes avoiding the {int(imm_r)}m hot zone. Open Google Maps for external navigation."
    else:
        rec = "Continue automated surveillance. No first responder dispatch or civilian evacuation required."
    rec += " [Source: EMERGENCY PLANNING (OSMnx / NetworkX)]"

    # 8. System Limitations
    limitations = (
        "Generic YOLOv11 detector performs COCO object classification (vehicles/pedestrians). "
        "Hazard cues (fire/smoke/flood) and collision candidates are identified via supplemental computer vision "
        "and spatial IoU reasoning. All dispatch notifications are strictly simulated. In a life-threatening emergency, dial 112/911 immediately."
    )

    sections = [
        f"SITUATION SUMMARY:\n{situation}",
        f"DETECTED EVIDENCE:\n{evidence}",
        f"SCENE CONTEXT:\n{scene_ctx}",
        f"ENVIRONMENTAL CONTEXT:\n{env_ctx}",
        f"RISK FACTORS:\n{risk_factors}",
        f"UNCERTAINTIES:\n{uncertainties}",
        f"RECOMMENDED RESPONSE:\n{rec}",
        f"SYSTEM LIMITATIONS:\n{limitations}",
    ]
    return "\n\n".join(sections)



def _llm_explanation(state: AeroPlanState, chain: list) -> str:
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
        prompt = (
            "You are the Explainable-AI module of an emergency-response system. "
            "Given this structured multi-agent reasoning chain, output a structured explanation "
            "strictly organized under these 8 exact headings without hallucinating:\n"
            "SITUATION SUMMARY:\n"
            "DETECTED EVIDENCE:\n"
            "SCENE CONTEXT:\n"
            "ENVIRONMENTAL CONTEXT:\n"
            "RISK FACTORS:\n"
            "UNCERTAINTIES:\n"
            "RECOMMENDED RESPONSE:\n"
            "SYSTEM LIMITATIONS:\n\n"
            f"Reasoning chain: {chain}"
        )
        resp = client.messages.create(
            model=settings.LLM_MODEL,
            max_tokens=600,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(b.text for b in resp.content if hasattr(b, "text"))
    except Exception as e:
        logger.warning(f"LLM explanation unavailable ({e}); using template explanation.")
        return _template_explanation(state)


def explainable_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()
    chain = _build_reasoning_chain(state)
    state["reasoning_chain"] = chain

    if settings.ANTHROPIC_API_KEY:
        state["explanation"] = _llm_explanation(state, chain)
    else:
        state["explanation"] = _template_explanation(state)

    _log(state, "ExplainableAIAgent", "explain",
         f"{len(chain)} reasoning steps", "explanation generated", t0)
    return state


def _log(state, agent, action, inp, out, t0):
    logs = state.setdefault("agent_logs", [])
    logs.append({
        "agent_name": agent, "action": action,
        "input_summary": inp, "output_summary": out,
        "duration_ms": round((time.time() - t0) * 1000, 1),
    })
