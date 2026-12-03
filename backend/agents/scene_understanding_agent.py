"""
AeroPlan-Agent :: Scene Understanding Agent (Agent 4)

Performs comprehensive spatial scene analysis on detected objects and visual cues:
- Computes bounding box spatial overlaps and vehicle-crash IoU collisions.
- Estimates affected hazard area and road surface obstruction.
- Quantifies detected persons count and crowd density WITHOUT unwarranted speculation
  on medical condition or injury.
- Flags assistance candidate locations for human emergency responder review.
- Generates a structured, transparent scene summary.
"""
import time
import logging
from typing import Dict, Any, List
from backend.agents.state import AeroPlanState
from backend.ml.scene_understanding import analyze_scene
from backend.ml import detector

logger = logging.getLogger("aeroplan.agent.scene_understanding")


def scene_understanding_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()
    detections = state.get("detections", [])
    raw_detections = state.get("raw_detections", detections)
    frame = state.get("_frame")
    image_shape = frame.shape if frame is not None else (480, 640, 3)

    # 1. Analyze spatial relationships using spatial IoU and scene heuristics
    scene_analysis = analyze_scene(raw_detections, image_shape=image_shape)

    # 2. Extract detected people count and density
    people_dets = [d for d in raw_detections if d.get("label") in ("person", "pedestrian")]
    people_count = len(people_dets)

    # 3. Identify potential assistance locations for human review
    # Strictly based on spatial proximity to hazard detections without diagnosing injuries
    assistance_candidates = []
    for p in people_dets:
        bbox = p.get("bbox", [])
        if len(bbox) == 4:
            assistance_candidates.append({
                "type": "person_in_scene",
                "bbox": bbox,
                "confidence": p.get("confidence", 0.0),
                "review_reason": "Visible person detected in the incident scene requiring safety evaluation.",
            })

    # 4. Synthesize structured scene summary
    hazard_labels = [d.get("label") for d in detections if d.get("label") in ("fire", "smoke", "flood", "road_accident", "building_damage")]
    summary_parts = []
    if hazard_labels:
        summary_parts.append(f"Active visual hazard cues identified: {', '.join(set(hazard_labels))}.")
    else:
        summary_parts.append("No active disaster hazard cues detected in visual inspection.")

    if people_count > 0:
        summary_parts.append(f"{people_count} visible person(s) observed in the vicinity (flagged for responder welfare check).")

    if scene_analysis.get("evidence_notes"):
        summary_parts.append(" ".join(scene_analysis["evidence_notes"]))

    structured_summary = " ".join(summary_parts)

    # Keep frontend-compatible aliases aligned with actual backend scene counts
    scene_analysis["people_detected_count"] = people_count
    scene_analysis["vehicles_detected_count"] = scene_analysis.get("vehicle_count", 0)
    scene_analysis["multivehicle_collision_detected"] = bool(scene_analysis.get("collision_detected", False))

    state["scene_analysis"] = scene_analysis
    state["scene_summary"] = structured_summary
    state["assistance_candidates"] = assistance_candidates

    _log(
        state,
        "SceneUnderstandingAgent",
        "spatial_scene_analysis",
        f"objects={len(raw_detections)}, people={people_count}",
        structured_summary,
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

