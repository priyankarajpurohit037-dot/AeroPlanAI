"""
AeroPlan-Agent :: Emergency Scene Understanding

Performs semantic and spatial scene reasoning over raw computer vision
detections (YOLO objects + emergency cues) to distinguish everyday benign
scenes from emergency candidates.

Reasons over:
- Vehicle-to-vehicle overlap (collisions vs normal traffic)
- Vehicle clustering and density (road accidents, blocked roads)
- Person density (normal pedestrians vs crowd hazards)
- Multi-hazard co-occurrence (vehicles + smoke/fire, pedestrians + collision)
"""
from typing import List, Dict, Any, Tuple
import numpy as np
from backend.ml.labels import VEHICLE_CLASSES, PERSON_CLASSES, is_benign_class, is_indoor_class


def compute_bbox_area(bbox: List[float]) -> float:
    x1, y1, x2, y2 = bbox
    return max(0.0, x2 - x1) * max(0.0, y2 - y1)


def compute_intersection(box_a: List[float], box_b: List[float]) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    return iw * ih


def compute_iou(box_a: List[float], box_b: List[float]) -> float:
    inter = compute_intersection(box_a, box_b)
    area_a = compute_bbox_area(box_a)
    area_b = compute_bbox_area(box_b)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def compute_intersection_over_min(box_a: List[float], box_b: List[float]) -> float:
    inter = compute_intersection(box_a, box_b)
    min_area = min(compute_bbox_area(box_a), compute_bbox_area(box_b))
    return inter / min_area if min_area > 0 else 0.0


def get_enclosing_bbox(boxes: List[List[float]]) -> List[float]:
    if not boxes:
        return [0.0, 0.0, 0.0, 0.0]
    x1 = min(b[0] for b in boxes)
    y1 = min(b[1] for b in boxes)
    x2 = max(b[2] for b in boxes)
    y2 = max(b[3] for b in boxes)
    return [float(x1), float(y1), float(x2), float(y2)]


def is_near_box(box_a: List[float], box_b: List[float], margin_factor: float = 0.5) -> bool:
    """Checks if box_b is within a distance margin of box_a."""
    ax1, ay1, ax2, ay2 = box_a
    aw = ax2 - ax1
    ah = ay2 - ay1
    expanded_a = [
        ax1 - aw * margin_factor,
        ay1 - ah * margin_factor,
        ax2 + aw * margin_factor,
        ay2 + ah * margin_factor,
    ]
    return compute_intersection(expanded_a, box_b) > 0


def analyze_scene(
    raw_detections: List[Dict[str, Any]],
    image_shape: Tuple[int, int, int] = None,
) -> Dict[str, Any]:
    """
    Evaluates spatial relationships and hazard indicators across all detections.
    Returns structured scene analysis with identified emergency candidates.
    """
    img_h, img_w = (image_shape[0], image_shape[1]) if image_shape is not None else (720, 1280)
    total_area = float(img_h * img_w)

    vehicles = [d for d in raw_detections if d["label"] in VEHICLE_CLASSES]
    persons = [d for d in raw_detections if d["label"] in PERSON_CLASSES]
    indoor_objects = [d for d in raw_detections if is_indoor_class(d["label"])]
    fires = [d for d in raw_detections if d["label"] == "fire"]
    smokes = [d for d in raw_detections if d["label"] == "smoke"]
    floods = [d for d in raw_detections if d["label"] == "flood"]

    candidates = []
    evidence_notes = []

    collision_detected = False
    crowd_risk_detected = False
    road_obstruction_detected = False

    # 1. Direct emergency cues from computer vision (fire, smoke, flood)
    flood_status = "NO FLOOD EVIDENCE"
    flood_reasoning = "No water accumulation or inundation signatures detected."

    # Filter fire candidates: reject if candidate overlaps a person or indoor objects (skin tone / lighting artifact)
    filtered_fires = []
    for f in fires:
        f_box = f.get("bbox", [0, 0, 0, 0])
        f_area = compute_bbox_area(f_box)
        if f_area <= 0:
            continue
        overlaps_person = any(
            (compute_intersection(f_box, p["bbox"]) / f_area > 0.25)
            for p in persons
        )
        if overlaps_person:
            continue
        overlaps_indoor = any(
            (compute_intersection(f_box, ind["bbox"]) / f_area > 0.25)
            for ind in indoor_objects
        )
        if overlaps_indoor:
            continue
        filtered_fires.append(f)
    fires = filtered_fires

    for f in fires:
        candidates.append({
            "label": "fire",
            "emergency_type": "fire",
            "confidence": f["confidence"],
            "bbox": f["bbox"],
            "rationale": f"Thermal/flame signature identified with {int(f['confidence']*100)}% visual confidence.",
        })
        evidence_notes.append(f"Visual fire signature detected at {f['bbox']}.")

    # Filter smoke candidates: reject if overlapping detected person or indoor objects when no active flame
    filtered_smokes = []
    for s in smokes:
        s_box = s.get("bbox", [0, 0, 0, 0])
        s_area = compute_bbox_area(s_box)
        if s_area <= 0:
            continue
        if not fires:
            overlaps_person = any(
                (compute_intersection(s_box, p["bbox"]) / s_area > 0.15)
                or (compute_intersection(s_box, p["bbox"]) / max(compute_bbox_area(p["bbox"]), 1.0) > 0.15)
                for p in persons
            )
            if overlaps_person:
                continue
            overlaps_indoor = any(
                compute_intersection(s_box, ind["bbox"]) / s_area > 0.15
                for ind in indoor_objects
            )
            if overlaps_indoor:
                continue
        filtered_smokes.append(s)
    smokes = filtered_smokes

    for s in smokes:
        if not fires and float(s.get("confidence", 0.0)) < 0.54:
            s_conf = min(s["confidence"], 0.45)
            s_rat = f"Possible smoke/haze cue ({int(s['confidence']*100)}% visual); uncorroborated by active flame."
        elif not fires:
            s_conf = s["confidence"]
            s_rat = f"Dense billowing smoke plume identified with {int(s['confidence']*100)}% visual confidence."
        else:
            s_conf = s["confidence"]
            s_rat = f"Smoke plume pattern identified with {int(s['confidence']*100)}% visual confidence accompanying active fire."

        candidates.append({
            "label": "smoke",
            "emergency_type": "fire",
            "confidence": s_conf,
            "bbox": s["bbox"],
            "rationale": s_rat,
        })
        evidence_notes.append("Smoke plume detected covering upper/mid region.")

    # Strict spatial filtering: flood candidates cannot overlap detected people (clothing/lap) or indoor objects
    filtered_floods = []
    for fl in floods:
        fl_box = fl.get("bbox", [0, 0, 0, 0])
        fl_area = compute_bbox_area(fl_box)
        if fl_area <= 0:
            continue
        overlaps_person = any(
            (compute_intersection(fl_box, p["bbox"]) / fl_area > 0.18)
            or (compute_intersection(fl_box, p["bbox"]) / max(compute_bbox_area(p["bbox"]), 1.0) > 0.18)
            for p in persons
        )
        if overlaps_person:
            continue
        overlaps_indoor = any(
            compute_intersection(fl_box, ind["bbox"]) / fl_area > 0.18
            for ind in indoor_objects
        )
        if overlaps_indoor:
            continue
        filtered_floods.append(fl)
    floods = filtered_floods

    submerged_vehicles = []
    if floods:
        max_flood_conf = max(fl["confidence"] for fl in floods)
        submerged_vehicles = [
            v for v in vehicles
            if any(
                (compute_intersection(v["bbox"], fl["bbox"]) / max(compute_bbox_area(v["bbox"]), 1.0) >= 0.08)
                or (
                    abs(v["bbox"][3] - fl["bbox"][1]) <= 35.0
                    and not (v["bbox"][2] < fl["bbox"][0] or v["bbox"][0] > fl["bbox"][2])
                )
                for fl in floods
            )
        ]
        if submerged_vehicles:
            flood_status = "VERIFIED FLOOD HAZARD"
            flood_reasoning = f"Submerged vehicle(s) detected in standing floodwater inundation ({len(submerged_vehicles)} vehicle(s) impacted)."
            effective_conf = max(max_flood_conf, 0.82)
            for fl in floods:
                candidates.append({
                    "label": "flood",
                    "emergency_type": "flood",
                    "confidence": effective_conf,
                    "bbox": fl["bbox"],
                    "rationale": flood_reasoning,
                })
            evidence_notes.append(flood_reasoning)
        elif max_flood_conf >= 0.72 and any(compute_bbox_area(fl["bbox"]) / total_area >= 0.16 for fl in floods):
            flood_status = "VERIFIED FLOOD HAZARD"
            flood_reasoning = f"Extensive floodwater inundation confirmed visually across terrain ({int(max_flood_conf*100)}% visual confidence)."
            for fl in floods:
                candidates.append({
                    "label": "flood",
                    "emergency_type": "flood",
                    "confidence": max(float(fl["confidence"]), 0.76),
                    "bbox": fl["bbox"],
                    "rationale": flood_reasoning,
                })
            evidence_notes.append(flood_reasoning)
        else:
            flood_status = "POSSIBLE FLOOD"
            flood_reasoning = f"Water presence observed ({int(max_flood_conf*100)}% visual confidence); requires environmental/rainfall corroboration before declaring emergency."
            for fl in floods:
                candidates.append({
                    "label": "flood",
                    "emergency_type": "flood",
                    "confidence": fl["confidence"],
                    "bbox": fl["bbox"],
                    "rationale": flood_reasoning,
                })
            evidence_notes.append(flood_reasoning)

    # 2. Road accident reasoning: 3-tier collision confidence system
    # 0–30: NORMAL TRAFFIC
    # 31–60: SUSPICIOUS VEHICLE INTERACTION (alert withheld, monitored)
    # 61–100: PROBABLE COLLISION (verified as road_accident candidate)
    collision_confidence = 0
    collision_tier = "NORMAL TRAFFIC"
    collision_reasoning = "Normal traffic environment."

    num_vehicles = len(vehicles)
    if num_vehicles < 2:
        collision_confidence = 10 if num_vehicles == 1 else 0
        collision_tier = "NORMAL TRAFFIC"
        collision_reasoning = f"{num_vehicles} vehicle detected. Insufficient traffic interaction for collision analysis."
    else:
        max_iom = 0.0
        max_iou = 0.0
        colliding_pairs = []

        for i in range(num_vehicles):
            for j in range(i + 1, num_vehicles):
                box1 = vehicles[i]["bbox"]
                box2 = vehicles[j]["bbox"]
                iou = compute_iou(box1, box2)
                iom = compute_intersection_over_min(box1, box2)
                max_iom = max(max_iom, iom)
                max_iou = max(max_iou, iou)

                if iom >= 0.22 or iou >= 0.15:
                    colliding_pairs.append((vehicles[i], vehicles[j], iom, iou))

        if max_iom < 0.10 and max_iou < 0.05:
            collision_confidence = min(30, max(5, int(max_iom * 200)))
            collision_tier = "NORMAL TRAFFIC"
            collision_reasoning = f"Normal vehicular spacing observed (Max IoM: {max_iom:.2f}, IoU: {max_iou:.2f}). No collision signatures."
        elif max_iom < 0.22 and max_iou < 0.15:
            # 31–60: Suspicious vehicle interaction, but below collision threshold
            collision_confidence = int(31 + min(29, (max_iom / 0.22) * 29))
            collision_tier = "SUSPICIOUS VEHICLE INTERACTION"
            collision_reasoning = (
                f"Close proximity / touching vehicle geometry observed (IoM: {max_iom:.2f}). "
                "Classified as suspicious vehicle interaction — below collision confirmation threshold (61-100)."
            )
            evidence_notes.append(collision_reasoning)
        else:
            # 61–100: Probable collision
            collision_detected = True
            collision_tier = "PROBABLE COLLISION"
            involved_vehicles = set()
            for v1, v2, iom, iou in colliding_pairs:
                involved_vehicles.add(tuple(v1["bbox"]))
                involved_vehicles.add(tuple(v2["bbox"]))

            if not involved_vehicles:
                for v in vehicles:
                    involved_vehicles.add(tuple(v["bbox"]))

            collision_box = get_enclosing_bbox([list(b) for b in involved_vehicles])

            base_score = 65 + int(min(max_iom * 25, 25))
            rationale_parts = [
                f"Abnormal vehicle overlap (IoM: {max_iom:.2f}, IoU: {max_iou:.2f}) between {len(involved_vehicles)} vehicles"
            ]

            # Hazardous co-occurrence: smoke/fire near colliding vehicles
            for h in fires + smokes:
                if is_near_box(collision_box, h["bbox"], margin_factor=0.4):
                    base_score = min(base_score + 8, 98)
                    rationale_parts.append(f"accompanied by nearby {h['label']}")
                    break

            # Pedestrian proximity to collision zone
            for p in persons:
                if is_near_box(collision_box, p["bbox"], margin_factor=0.3):
                    base_score = min(base_score + 4, 98)
                    rationale_parts.append("with pedestrians in immediate proximity")
                    break

            collision_confidence = base_score
            collision_reasoning = f"Probable collision detected (Score: {collision_confidence}/100): " + " - ".join(rationale_parts)
            candidates.append({
                "label": "road_accident",
                "emergency_type": "road_accident",
                "confidence": round(collision_confidence / 100.0, 2),
                "bbox": collision_box,
                "rationale": collision_reasoning,
            })
            evidence_notes.append(collision_reasoning)

    # 3. Road blockage / obstruction reasoning
    if num_vehicles >= 3:
        all_v_boxes = [v["bbox"] for v in vehicles]
        cluster_box = get_enclosing_bbox(all_v_boxes)
        span_w = cluster_box[2] - cluster_box[0]
        cluster_area = compute_bbox_area(cluster_box)

        # High transverse occupancy with clustered vehicles
        if span_w / img_w > 0.65 and (cluster_area / total_area) > 0.35:
            road_obstruction_detected = True
            candidates.append({
                "label": "blocked_road",
                "emergency_type": "obstruction",
                "confidence": round(min(0.55 + (span_w / img_w) * 0.25, 0.85), 2),
                "bbox": cluster_box,
                "rationale": "High-density vehicle clustering spanning road width indicates probable roadway obstruction.",
            })
            evidence_notes.append("Probable roadway blockage due to dense vehicle clustering.")

    # 4. Crowd hazard reasoning
    num_persons = len(persons)
    if num_persons >= 7:
        person_boxes = [p["bbox"] for p in persons]
        envelope = get_enclosing_bbox(person_boxes)
        env_area = compute_bbox_area(envelope)
        density = num_persons / (env_area / total_area + 1e-4)

        if env_area / total_area < 0.35 and density > 25.0:
            crowd_risk_detected = True
            crowd_conf = round(min(0.55 + min(num_persons * 0.03, 0.35), 0.90), 2)
            candidates.append({
                "label": "crowd_hazard",
                "emergency_type": "crowd_hazard",
                "confidence": crowd_conf,
                "bbox": envelope,
                "rationale": f"Dense crowd gathering detected ({num_persons} individuals clustered in compact zone).",
            })
            evidence_notes.append(f"High-density crowd gathering ({num_persons} persons) identified.")

    # 5. Scene summary synthesis
    is_hazard = len(candidates) > 0
    if not is_hazard:
        if num_vehicles > 0 and num_persons == 0:
            scene_summary = (
                f"{num_vehicles} vehicle{'s' if num_vehicles > 1 else ''} detected with normal spacing. "
                "No evidence of collision, fire, obstruction, or hazardous scene conditions."
            )
        elif num_persons > 0 and num_vehicles == 0:
            scene_summary = (
                f"{num_persons} pedestrian{'s' if num_persons > 1 else ''} detected with normal spacing. "
                "No emergency condition or crowd hazard identified."
            )
        elif num_vehicles > 0 and num_persons > 0:
            scene_summary = (
                f"{num_vehicles} vehicle{'s' if num_vehicles > 1 else ''} and {num_persons} pedestrian{'s' if num_persons > 1 else ''} "
                "detected in standard transit conditions. No emergency cues observed."
            )
        else:
            scene_summary = "Scene analyzed. Normal indoor/outdoor environment with no emergency cues detected."
    else:
        types = list({c["emergency_type"] for c in candidates})
        scene_summary = f"Emergency cues detected: {', '.join(types).replace('_', ' ').title()}."

    return {
        "candidates": candidates,
        "is_hazard_detected": is_hazard,
        "vehicle_count": num_vehicles,
        "person_count": num_persons,
        "collision_detected": collision_detected,
        "collision_confidence": collision_confidence,
        "collision_tier": collision_tier,
        "collision_reasoning": collision_reasoning,
        "flood_status": flood_status,
        "flood_reasoning": flood_reasoning,
        "submerged_vehicles": [v.get("label", "vehicle") for v in submerged_vehicles],
        "submerged_vehicle_count": len(submerged_vehicles),
        "indoor_detected": bool(indoor_objects),
        "crowd_risk_detected": crowd_risk_detected,
        "road_obstruction_detected": road_obstruction_detected,
        "scene_summary": scene_summary,
        "evidence_notes": evidence_notes,
    }
