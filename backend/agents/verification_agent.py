"""
AeroPlan-Agent :: Verification Agent

Cross-verifies raw vision detections against weather, satellite context,
and simple historical/contextual plausibility rules BEFORE anything is
declared a true emergency. This is what separates AeroPlan-Agent from a
naive "detect and alert" system — it actively tries to rule out false
alarms (e.g., a sunset misread as fire, a shadow misread as flood).
"""
import time
import logging
from collections import Counter
from backend.agents.state import AeroPlanState
from backend.ml.labels import is_benign_class, is_emergency_class, is_indoor_class

logger = logging.getLogger("aeroplan.agent.verification")

MIN_VISION_CONFIDENCE = 0.45
MIN_FIRE_SMOKE_VISUAL_CONFIDENCE = 0.35


def verification_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()
    detections = state.get("detections", [])
    raw_detections = state.get("raw_detections", detections)
    scene_analysis = state.get("scene_analysis", {})
    candidates = state.get("emergency_candidates", scene_analysis.get("candidates", []))
    notes = []

    # 1. Identify all emergency-relevant cues vs benign objects
    emergency_cues = [d for d in detections if is_emergency_class(d.get("label", ""))]
    if not emergency_cues and candidates:
        emergency_cues = candidates

    # 2. Case A: No emergency cues detected anywhere in the scene
    if not emergency_cues:
        state["is_true_emergency"] = False
        state["emergency_confidence"] = 0.0
        state["emergency_type"] = "none"
        state["confidence_breakdown"] = {
            "vision_base": 0.0,
            "weather_adjustment": 0.0,
            "satellite_adjustment": 0.0,
            "multi_cue_adjustment": 0.0,
            "final_confidence": 0.0,
        }

        # Context-aware benign explanation
        has_vehicles = any(is_benign_class(d["label"]) and d["label"] in ("car", "truck", "bus", "motorcycle", "bicycle", "vehicle") for d in raw_detections)
        has_persons = any(d["label"] == "person" for d in raw_detections)
        has_indoor = any(is_indoor_class(d["label"]) for d in raw_detections)

        if has_persons and has_indoor:
            notes.append("Person in indoor workspace/room detected. Normal everyday conditions verified.")
        elif has_indoor and not has_vehicles:
            notes.append("Indoor scene with everyday objects detected. Normal indoor environment verified.")
        elif has_vehicles and not has_persons:
            notes.append("Vehicle detected, but no evidence of collision, fire, obstruction, or hazardous scene conditions.")
        elif has_persons and not has_vehicles:
            notes.append("Person detected, but no emergency condition or crowd hazard was identified.")
        elif has_vehicles and has_persons:
            notes.append("Standard vehicular and pedestrian transit observed. No hazardous conditions or anomalies identified.")
        elif raw_detections:
            labels_str = ", ".join({d["label"] for d in raw_detections})
            notes.append(f"Non-hazardous objects detected ({labels_str}). Normal everyday scene conditions verified.")
        else:
            notes.append("Scene analyzed. Normal indoor/outdoor environment with no emergency cues detected.")

        state["verification_status"] = "REJECTED"
        state["verification_notes"] = notes
        _log(state, "VerificationAgent", "verify", f"{len(raw_detections)} objects", "no_emergency (REJECTED benign scene)", t0)
        return state

    # 3. Case B: Emergency cues / candidates are present
    # Prioritize verified/higher-trust cues so an uncertain flood cue never shadows confirmed smoke/fire
    def _cue_priority(d):
        lbl = str(d.get("label", "")).lower()
        c = float(d.get("confidence", 0.0))
        if lbl == "fire" and c >= MIN_FIRE_SMOKE_VISUAL_CONFIDENCE:
            return (2, c)
        if lbl == "smoke" and c >= MIN_FIRE_SMOKE_VISUAL_CONFIDENCE:
            return (1, c)
        if lbl == "flood" and scene_analysis.get("flood_status") != "VERIFIED FLOOD HAZARD":
            return (0, c)
        return (1, c)

    top = max(emergency_cues, key=_cue_priority)
    base_conf = float(top.get("confidence", 0.5))
    top_label = top.get("label", "unknown")
    emergency_type = top.get("emergency_type", top_label)

    notes.append(f"Dominant emergency cue: {top_label.replace('_', ' ').title()} @ {int(base_conf * 100)}% vision confidence.")

    weather_boost = 0.0
    satellite_boost = 0.0
    multi_cue_boost = 0.0

    # Cross-check 1: Weather plausibility
    weather = state.get("weather", {})
    if emergency_type == "fire":
        hum = weather.get("humidity_pct", 50)
        wind = weather.get("wind_speed_ms", 0)
        rain = weather.get("rainfall_mm", 0)
        if hum < 35 and wind > 4.0:
            weather_boost += 0.08
            notes.append(f"Low humidity ({hum}%) and moderate wind ({wind} m/s) support fire propagation (+0.08).")
        if rain > 5.0:
            weather_boost -= 0.15
            notes.append(f"Active rainfall ({rain} mm) reduces fire plausibility (-0.15).")
    elif emergency_type == "flood":
        rain = weather.get("rainfall_mm", 0)
        f_status = scene_analysis.get("flood_status", "POSSIBLE FLOOD")
        has_submerged = bool(scene_analysis.get("submerged_vehicles"))
        if f_status == "VERIFIED FLOOD HAZARD":
            if has_submerged:
                weather_boost += 0.05
                notes.append("Submerged infrastructure confirmed in floodwater (+0.05).")
            if rain > 10.0:
                weather_boost += 0.10
                notes.append(f"Recent heavy precipitation ({rain} mm) strongly corroborates flood condition (+0.10).")
            elif rain < 1.0 and not has_submerged:
                weather_boost -= 0.15
                notes.append(f"Zero precipitation ({rain} mm) observed; optical water cue uncorroborated by rainfall (-0.15).")
        else:
            if rain >= 5.0:
                weather_boost += 0.08
                notes.append(f"Rainfall ({rain} mm) corroborates optical water cue (+0.08).")
            else:
                weather_boost -= 0.15
                notes.append(f"Flood status is POSSIBLE FLOOD: optical cue uncorroborated by precipitation (rainfall={rain} mm). Withholding emergency classification.")

    # Cross-check 2: Satellite thermal corroboration (fire / smoke)
    firms = state.get("satellite_context", {}).get("firms", {})
    has_flame = any(d.get("label") == "fire" for d in detections)
    has_hotspot = firms.get("available") and firms.get("hotspot_count", 0) > 0
    telemetry_parts = []
    if weather:
        telemetry_parts.append(
            f"weather humidity={weather.get('humidity_pct', 'N/A')}%, wind={weather.get('wind_speed_ms', 'N/A')} m/s, rain={weather.get('rainfall_mm', 0)} mm"
        )
    else:
        telemetry_parts.append("weather telemetry pending/unavailable")

    if emergency_type == "fire":
        if has_hotspot:
            satellite_boost += 0.15
            notes.append(f"NASA FIRMS confirms {firms['hotspot_count']} active thermal anomaly/hotspot(s) nearby (+0.15).")
            telemetry_parts.append(f"NASA FIRMS={firms['hotspot_count']} hotspot(s)")
        elif firms.get("available"):
            notes.append("NASA FIRMS reported 0 orbital thermal anomalies in local grid; relying on direct visual combustion cues.")
            telemetry_parts.append("NASA FIRMS=0 hotspots (localized visual scene)")
        else:
            notes.append("NASA FIRMS satellite telemetry unavailable during pre-satellite verification check.")
            telemetry_parts.append("NASA FIRMS=unavailable")

        # Smoke-specific note: explain whether active flame or thermal anomaly co-occurs without wiping out clear visual smoke cues
        if top_label == "smoke" and not has_flame and not has_hotspot:
            notes.append("Clear visual smoke plume detected without coarse orbital thermal hotspot; awaiting downstream weather dispersion telemetry.")

    # Cross-check 3: Multi-cue agreement & co-occurrence
    all_labels = [d.get("label") for d in detections]
    label_counts = Counter(all_labels)

    if top_label in ("fire", "smoke") and "fire" in all_labels and "smoke" in all_labels:
        multi_cue_boost += 0.06
        notes.append("Co-occurrence of active flame and smoke plumes strongly reinforces combustion hazard (+0.06).")
    elif top_label == "road_accident":
        coll_tier = scene_analysis.get("collision_tier", "NORMAL TRAFFIC")
        coll_conf = scene_analysis.get("collision_confidence", 0)
        if coll_tier == "PROBABLE COLLISION":
            multi_cue_boost += 0.05
            notes.append(f"Vehicle interaction confirmed in PROBABLE COLLISION tier ({coll_conf}/100) (+0.05).")
        else:
            notes.append(f"Vehicle interaction in {coll_tier} ({coll_conf}/100) — below accident confirmation threshold (>=61).")
    elif label_counts[top_label] > 1:
        multi_cue_boost += 0.05
        notes.append(f"Multiple ({label_counts[top_label]}) corroborating detections identified across the frame (+0.05).")

    # Final confidence synthesis
    final_conf = max(0.0, min(base_conf + weather_boost + satellite_boost + multi_cue_boost, 0.99))
    is_true = final_conf >= MIN_VISION_CONFIDENCE

    # Clear camera/image visual fire or smoke evidence confirms single-frame detections honestly
    # while rejecting weak low-confidence noise (< 0.35) or heavy-rain contradictions.
    if emergency_type == "fire" and top_label in ("fire", "smoke"):
        rain = weather.get("rainfall_mm", 0)
        if base_conf >= MIN_FIRE_SMOKE_VISUAL_CONFIDENCE and rain <= 5.0 and not is_true:
            is_true = True
            final_conf = max(final_conf, round(base_conf, 2))
        if is_true:
            telemetry_summary = "; ".join(telemetry_parts)
            notes.append(
                f"CONFIRMED via visual {top_label} evidence ({int(base_conf * 100)}% vision confidence; {telemetry_summary})."
            )

    # Gate: uncorroborated POSSIBLE FLOOD without rainfall/submerged assets is withheld,
    # while visually confirmed VERIFIED FLOOD HAZARD (>= 0.72) or submerged-vehicle scenes confirm honestly.
    if emergency_type == "flood":
        rain = weather.get("rainfall_mm", 0)
        f_status = scene_analysis.get("flood_status", "POSSIBLE FLOOD")
        has_submerged = bool(scene_analysis.get("submerged_vehicles"))
        if f_status == "POSSIBLE FLOOD" and rain < 5.0:
            is_true = False
            final_conf = min(final_conf, 0.35)
        elif f_status == "VERIFIED FLOOD HAZARD" and (has_submerged or base_conf >= 0.72):
            is_true = True
            final_conf = max(final_conf, round(base_conf, 2))
        elif rain < 1.0 and not has_submerged and base_conf < 0.72:
            is_true = False
            final_conf = min(final_conf, 0.35)
    elif emergency_type == "road_accident" and scene_analysis.get("collision_tier") != "PROBABLE COLLISION":
        is_true = False
        final_conf = min(final_conf, 0.35)

    if is_true:
        verification_status = "CONFIRMED"
    elif base_conf >= 0.30 and (emergency_type in ("fire", "flood", "road_accident") or top_label in ("fire", "smoke", "flood", "road_accident")):
        verification_status = "UNCONFIRMED"
    else:
        verification_status = "REJECTED"

    if not is_true:
        notes.append(f"Final confidence ({int(final_conf * 100)}%) is below verification threshold ({int(MIN_VISION_CONFIDENCE * 100)}%) -> {verification_status} (classified as false alarm / awaiting corroboration).")
        emergency_type = "none"

    state["is_true_emergency"] = is_true
    state["verification_status"] = verification_status
    state["emergency_confidence"] = round(final_conf, 2)
    state["emergency_type"] = emergency_type
    state["verification_notes"] = notes
    state["confidence_breakdown"] = {
        "vision_base": round(base_conf, 2),
        "weather_adjustment": round(weather_boost, 2),
        "satellite_adjustment": round(satellite_boost, 2),
        "multi_cue_adjustment": round(multi_cue_boost, 2),
        "final_confidence": round(final_conf, 2),
    }

    _log(
        state,
        "VerificationAgent",
        "verify",
        f"{top_label}@{base_conf:.2f}",
        f"true_emergency={is_true}, conf={final_conf:.2f}, type={emergency_type}",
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

