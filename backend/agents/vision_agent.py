"""
AeroPlan-Agent :: Vision Analysis Agent

Runs the fine-tuned RT-DETR / YOLOv11 disaster-detection model (with
heuristic fallback) on the frame acquired by the Monitoring Agent.
"""
import time
import logging
from backend.agents.state import AeroPlanState
from backend.ml import detector
from backend.ml.labels import LABEL_TO_EMERGENCY_TYPE, normalize_label
from backend.ml.scene_understanding import analyze_scene
from backend.utils.image_utils import draw_detections, encode_image_to_base64, load_image, analyze_image_quality

logger = logging.getLogger("aeroplan.agent.vision")


def vision_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()
    frame = state.get("_frame")

    if frame is None and state.get("image_path"):
        try:
            frame = load_image(state["image_path"])
            state["_frame"] = frame
        except Exception as e:
            logger.warning(f"Vision Agent: failed to load image from {state.get('image_path')}: {e}")

    if frame is None:
        state["image_quality"] = analyze_image_quality(None)
        state["detections"] = []
        state["raw_detections"] = []
        state["scene_analysis"] = {
            "candidates": [],
            "is_hazard_detected": False,
            "scene_summary": "No input frame available for vision analysis.",
            "evidence_notes": [],
        }
        state["emergency_candidates"] = []
        state["annotated_image_base64"] = ""
        state["model_status"] = detector.get_model_status()
        _log(state, "VisionAnalysisAgent", "detect_objects", "no_frame", "0 detections", t0)
        return state

    # Quality inspection
    state["image_quality"] = analyze_image_quality(frame)

    # 1. Raw object detection (reuse precomputed live-frame detections if provided)
    precomputed = state.get("_precomputed_detections")
    raw_dets = [dict(d) for d in precomputed] if precomputed is not None else detector.detect(frame)
    for d in raw_dets:
        d["label"] = normalize_label(d["label"])
        d["affected_area_m2"] = detector.estimate_affected_area(d["bbox"], frame.shape)
        d["emergency_type"] = LABEL_TO_EMERGENCY_TYPE.get(d["label"], d["label"])

    state["raw_detections"] = list(raw_dets)

    # 2. Emergency Scene Understanding (Spatial IoU, vehicle overlap, crowd density)
    scene_res = analyze_scene(raw_dets, image_shape=frame.shape)
    state["scene_analysis"] = scene_res
    state["emergency_candidates"] = scene_res["candidates"]

    # 3. Combine detections for visualization & downstream agents
    # Add scene-level emergency candidates (such as road accidents) into detections
    combined_dets = list(raw_dets)
    for c in scene_res["candidates"]:
        if not any(d["label"] == c["label"] and d.get("bbox") == c.get("bbox") for d in combined_dets):
            c_det = {
                "label": c["label"],
                "confidence": c["confidence"],
                "bbox": c["bbox"],
                "emergency_type": c["emergency_type"],
                "affected_area_m2": detector.estimate_affected_area(c["bbox"], frame.shape),
                "is_candidate": True,
            }
            combined_dets.append(c_det)

    consolidated = detector.consolidate_detections(combined_dets, image_shape=frame.shape)
    state["detections"] = consolidated

    # 4. Generate annotated visualization frame
    annotated_frame = draw_detections(frame, consolidated)
    state["annotated_image_base64"] = encode_image_to_base64(annotated_frame)
    state["model_status"] = detector.get_model_status()

    labels_summary = [d["label"] for d in combined_dets]
    _log(
        state,
        "VisionAnalysisAgent",
        "detect_and_analyze_scene",
        f"frame_shape={frame.shape}",
        f"{len(combined_dets)} total cues/objects: {labels_summary} | {scene_res['scene_summary']}",
        t0,
    )
    return state



def _log(state, agent, action, inp, out, t0):
    logs = state.setdefault("agent_logs", [])
    logs.append({
        "agent_name": agent, "action": action,
        "input_summary": inp, "output_summary": out,
        "duration_ms": round((time.time() - t0) * 1000, 1),
    })
