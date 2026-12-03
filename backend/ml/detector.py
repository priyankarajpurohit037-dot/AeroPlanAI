"""
AeroPlan-Agent :: Vision Detector

Wraps Ultralytics YOLOv11 / RT-DETR for disaster-object detection.

Fine-tuning instructions (see docs/DATASETS.md):
    yolo detect train data=disaster.yaml model=yolo11n.pt epochs=100 imgsz=640
    # or for RT-DETR:
    yolo detect train data=disaster.yaml model=rtdetr-l.pt epochs=100 imgsz=640

If no fine-tuned checkpoint is present at settings.VISION_MODEL_PATH, the
detector degrades gracefully to a lightweight OpenCV heuristic analyzer
(color/motion/texture based) so the whole pipeline remains runnable for
demos and grading without requiring GPU training beforehand.
"""
import os
import logging
from typing import List, Dict, Any, Optional
import numpy as np

import cv2

from backend.core.config import get_settings
from backend.ml.labels import DISASTER_CLASSES, is_indoor_class, PERSON_CLASSES, VEHICLE_CLASSES

logger = logging.getLogger("aeroplan.vision")
settings = get_settings()

_model = None
_model_kind = None  # "yolo" | "yolo_generic" | "heuristic"
_loaded_weights: Optional[str] = None
_face_cascade = None

# Standard COCO IDs relevant to AeroPlanAI:
# 0=person, 1=bicycle, 2=car, 3=motorcycle, 5=bus, 7=truck,
# 62=tv, 63=laptop, 67=cell phone (screens are used strictly as internal heuristic context)
COCO_RELEVANT_CLASS_IDS = [0, 1, 2, 3, 5, 7, 62, 63, 67]
SCREEN_CONTEXT_LABELS = {"tv", "laptop", "cell phone", "cell_phone"}
ALLOWED_EMITTED_LABELS = (
    PERSON_CLASSES
    | VEHICLE_CLASSES
    | set(DISASTER_CLASSES)
    | {"structural_collapse", "obstruction", "building_damage", "pedestrian"}
)


def _get_face_cascade():
    """Lazy-loads OpenCV Haar frontal-face cascade for secondary phantom-person checks."""
    global _face_cascade
    if _face_cascade is False:
        return None
    if _face_cascade is None:
        try:
            cascade_path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
            if os.path.exists(cascade_path):
                clf = cv2.CascadeClassifier(cascade_path)
                _face_cascade = clf if not clf.empty() else False
            else:
                _face_cascade = False
        except Exception:
            _face_cascade = False
    return None if _face_cascade is False else _face_cascade


def _try_load_ultralytics_model():
    global _model, _model_kind, _loaded_weights
    if _model is not None:
        return
    try:
        from ultralytics import YOLO
        path = settings.VISION_MODEL_PATH
        if os.path.exists(path):
            _model = YOLO(path)
            _model_kind = "yolo"
            _loaded_weights = path
            logger.info(f"Loaded fine-tuned disaster model from {path}")
            return

        # Try configured fallback first, then stronger-to-lighter local YOLOv11 checkpoints
        candidates = []
        for cand in [settings.VISION_MODEL_FALLBACK, "yolo11m.pt", "yolo11s.pt", "yolo11n.pt"]:
            if cand and cand not in candidates:
                candidates.append(cand)

        offline = os.environ.get("YOLO_OFFLINE", "1") == "1"
        if offline:
            existing_first = [c for c in candidates if os.path.exists(c)]
            if existing_first:
                candidates = existing_first

        last_err = None
        for weights_name in candidates:
            try:
                _model = YOLO(weights_name)
                _model_kind = "yolo_generic"
                _loaded_weights = weights_name
                logger.info(
                    f"Using YOLOv11 generic model ({weights_name}) "
                    "with disaster-class filtering and scene intelligence."
                )
                return
            except Exception as err:
                last_err = err

        raise RuntimeError(last_err or "No YOLOv11 weights found")
    except Exception as e:
        logger.warning(f"Ultralytics unavailable ({e}); using heuristic fallback detector.")
        _model = None
        _model_kind = "heuristic"
        _loaded_weights = None


def get_model_status() -> Dict[str, Any]:
    """Returns runtime model metadata for status panels and reports."""
    global _model_kind, _loaded_weights
    if _model_kind is None:
        _try_load_ultralytics_model()
    weights_label = _loaded_weights or (
        settings.VISION_MODEL_PATH if _model_kind == "yolo" else settings.VISION_MODEL_FALLBACK
    )
    model_title = (
        "YOLOv11-Custom"
        if _model_kind == "yolo"
        else ("YOLOv11-M" if "11m" in str(weights_label).lower() else ("YOLOv11-S" if "11s" in str(weights_label).lower() else "YOLOv11"))
    )
    return {
        "model_name": model_title,
        "model_kind": _model_kind or "heuristic",
        "weights": weights_label,
        "is_finetuned": _model_kind == "yolo",
        "has_scene_intelligence": True,
        "has_heuristic_cues": True,
    }


def _heuristic_fire_smoke_flood(image: np.ndarray, existing_objects: List[Dict] = None) -> List[Dict]:
    """
    Enhanced computer vision disaster cue detector.
    Uses contour clustering, color-space intersection, and spatial filtering.
    """
    detections = []
    h, w = image.shape[:2]
    total_px = float(h * w)
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    b, g, r = cv2.split(image)

    # Pre-extract context classifications from object detections
    person_boxes = [d["bbox"] for d in (existing_objects or []) if d.get("label") in PERSON_CLASSES or d.get("label") == "person"]
    screen_classes = {"cell phone", "cell_phone", "tv", "laptop", "remote", "book"}
    display_screen_classes = {"cell phone", "cell_phone", "tv", "laptop"}
    screen_boxes = [
        d["bbox"]
        for d in (existing_objects or [])
        if str(d.get("label", "")).lower().replace(" ", "_") in display_screen_classes
    ]
    # Keep non-screen furniture separated from display screens so fire shown on a phone/laptop is never suppressed
    non_screen_indoor_boxes = [
        d["bbox"]
        for d in (existing_objects or [])
        if is_indoor_class(d.get("label", "")) and str(d.get("label", "")).lower().replace(" ", "_") not in screen_classes
    ]
    indoor_boxes = [d["bbox"] for d in (existing_objects or []) if is_indoor_class(d.get("label", ""))]
    vehicle_boxes = [d["bbox"] for d in (existing_objects or []) if d.get("label") in VEHICLE_CLASSES or d.get("label") in ("car", "truck", "bus", "vehicle", "motorcycle")]

    # =========================================================================
    # 1. Fire Detection: Multi-band HSV + RGB intensity + flame core physics
    # =========================================================================
    # Strict natural-flame HSV + RGB bands (prevents warm walls, lamps, wood, skin, and paint false positives)
    mask_red1 = cv2.inRange(hsv, (0, 130, 175), (12, 255, 255))
    mask_red2 = cv2.inRange(hsv, (165, 130, 175), (180, 255, 255))
    mask_orange_yellow = cv2.inRange(hsv, (13, 135, 190), (32, 255, 255))
    hsv_fire = cv2.bitwise_or(mask_red1, cv2.bitwise_or(mask_red2, mask_orange_yellow))

    r16 = r.astype(np.int16)
    g16 = g.astype(np.int16)
    b16 = b.astype(np.int16)
    rgb_rule = (
        (r > 195)
        & (g > 85)
        & (r16 > (g16 * 1.06))
        & (r16 >= (b16 + 65))
        & (g16 >= (b16 + 8))
    )
    rgb_mask = rgb_rule.astype(np.uint8) * 255

    combined_fire = cv2.bitwise_and(hsv_fire, rgb_mask)

    # Inside detected phone/laptop/TV screens, allow brighter/slightly desaturated LCD flame capture
    if screen_boxes:
        scr_roi = np.zeros((h, w), dtype=np.uint8)
        for sb in screen_boxes:
            sx1 = max(0, min(w, int(sb[0])))
            sy1 = max(0, min(h, int(sb[1])))
            sx2 = max(0, min(w, int(sb[2])))
            sy2 = max(0, min(h, int(sb[3])))
            if sx2 > sx1 and sy2 > sy1:
                scr_roi[sy1:sy2, sx1:sx2] = 255
        scr_hsv = cv2.bitwise_or(
            cv2.inRange(hsv, (0, 115, 165), (14, 255, 255)),
            cv2.bitwise_or(
                cv2.inRange(hsv, (164, 115, 165), (180, 255, 255)),
                cv2.inRange(hsv, (13, 110, 185), (36, 255, 255)),
            ),
        )
        scr_rgb = (
            (r >= 195) & (g >= 80) & (r16 >= g16 + 10) & (r16 >= b16 + 65) & (g16 >= b16 + 5)
        ).astype(np.uint8) * 255
        scr_fire = cv2.bitwise_and(scr_roi, cv2.bitwise_and(scr_hsv, scr_rgb))
        combined_fire = cv2.bitwise_or(combined_fire, scr_fire)

    # Gentle opening preserves compact phone-screen flames; closing bridges hot yellow/white flame cores
    open_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    close_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    cleaned_fire = cv2.morphologyEx(combined_fire, cv2.MORPH_OPEN, open_kernel)
    cleaned_fire = cv2.morphologyEx(cleaned_fire, cv2.MORPH_CLOSE, close_kernel)

    contours, _ = cv2.findContours(cleaned_fire, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    is_indoor_context = bool(person_boxes or indoor_boxes) and not vehicle_boxes
    raw_fire_boxes = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 120 or (area / total_px) < 0.00025:
            continue

        x, y, cw, ch = cv2.boundingRect(cnt)
        box_area = max(float(cw * ch), 1.0)

        inside_screen = False
        for sb in screen_boxes:
            ix1 = max(float(x), sb[0])
            iy1 = max(float(y), sb[1])
            ix2 = min(float(x + cw), sb[2])
            iy2 = min(float(y + ch), sb[3])
            inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
            if (inter / box_area) >= 0.35:
                inside_screen = True
                break

        if not inside_screen and (area < 240 or (area / total_px) < 0.0006):
            continue

        roi_r = r[y:y+ch, x:x+cw].astype(np.int16)
        roi_g = g[y:y+ch, x:x+cw].astype(np.int16)
        roi_b = b[y:y+ch, x:x+cw].astype(np.int16)
        roi_hsv = hsv[y:y+ch, x:x+cw]
        roi_s = roi_hsv[:, :, 1]
        roi_v = roi_hsv[:, :, 2]

        # Incandescent combustion core & vivid saturation check (strict outside screens; LCD-calibrated inside screens)
        if inside_screen:
            hot_core = np.count_nonzero((roi_r >= 205) & (roi_g >= 100) & ((roi_r - roi_b) >= 32))
            hot_ratio = hot_core / box_area
            vivid_flame = np.count_nonzero((roi_s >= 120) & (roi_v >= 190) & (roi_r >= 210) & ((roi_r - roi_b) >= 55))
            vivid_ratio = vivid_flame / box_area
            is_multi_zone_flame = True
            if hot_ratio < 0.10 or vivid_ratio < 0.18:
                continue
        else:
            hot_core = np.count_nonzero((roi_r >= 220) & (roi_g >= 125) & ((roi_r - roi_b) >= 60))
            hot_ratio = hot_core / box_area
            vivid_flame = np.count_nonzero((roi_s >= 145) & (roi_v >= 200) & (roi_r >= 215) & ((roi_r - roi_b) >= 70))
            vivid_ratio = vivid_flame / box_area
            sat_peak = np.count_nonzero((roi_s >= 160) & (roi_v >= 190) & (roi_r >= 210) & ((roi_r - roi_b) >= 75))
            sat_peak_ratio = sat_peak / box_area
            luminous_core = np.count_nonzero((roi_r >= 235) & (roi_g >= 155) & ((roi_r - roi_b) >= 55))
            luminous_ratio = luminous_core / box_area
            v_std = float(np.std(roi_v))
            s_std = float(np.std(roi_s))
            lap_v = float(cv2.Laplacian(roi_v, cv2.CV_64F).var()) if roi_v.size > 16 else 0.0

            # Multi-zone glowing flame signature (covers LCD phone screens held in front of webcam even when YOLO misses cell_phone)
            is_multi_zone_flame = (
                hot_ratio >= 0.30
                and vivid_ratio >= 0.32
                and luminous_ratio >= 0.20
                and s_std >= 20.0
            )
            if (area < 450 or (area / total_px) < 0.0012) and not is_multi_zone_flame:
                continue

            min_hot = 0.18 if is_indoor_context else 0.12
            min_vivid = 0.25 if is_indoor_context else 0.15
            min_peak = 0.14 if is_indoor_context else 0.08
            if (
                hot_ratio < min_hot
                or vivid_ratio < min_vivid
                or sat_peak_ratio < min_peak
                or luminous_ratio < 0.03
                or s_std < 15.0
                or ((v_std < 18.0 or lap_v < 25.0) and not is_multi_zone_flame)
            ):
                continue

        # Suppress warm skin / orange shirts inside person boxes unless strongly incandescent or multi-zone flame
        is_person_surface = False
        if not inside_screen and not is_multi_zone_flame:
            for pb in person_boxes:
                ix1 = max(float(x), pb[0])
                iy1 = max(float(y), pb[1])
                ix2 = min(float(x + cw), pb[2])
                iy2 = min(float(y + ch), pb[3])
                inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
                if (inter / box_area) > 0.20 and (hot_ratio < 0.30 or vivid_ratio < 0.35):
                    is_person_surface = True
                    break

        if is_person_surface:
            continue

        # Suppress non-screen indoor furniture / warm reflections unless strongly incandescent
        is_indoor_surface = False
        for ib in non_screen_indoor_boxes:
            ix1 = max(float(x), ib[0])
            iy1 = max(float(y), ib[1])
            ix2 = min(float(x + cw), ib[2])
            iy2 = min(float(y + ch), ib[3])
            inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
            if (inter / box_area) > 0.20 and (hot_ratio < 0.30 or vivid_ratio < 0.35):
                is_indoor_surface = True
                break

        if is_indoor_surface:
            continue

        # Suppress vehicle paint / taillights:
        # If candidate is largely (>50%) inside a detected vehicle and lacks an incandescent core
        is_vehicle_surface = False
        for vb in vehicle_boxes:
            ix1 = max(float(x), vb[0])
            iy1 = max(float(y), vb[1])
            ix2 = min(float(x + cw), vb[2])
            iy2 = min(float(y + ch), vb[3])
            inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
            if (inter / box_area) > 0.50:
                hot_incandescent = np.count_nonzero((roi_r > 230) & (roi_g > 180) & (roi_b > 120))
                if (hot_incandescent / box_area) < 0.08:
                    is_vehicle_surface = True
                    break

        if is_vehicle_surface:
            continue

        raw_fire_boxes.append([float(x), float(y), float(x + cw), float(y + ch), area])

    # Merge nearby/overlapping fire boxes into cohesive regions
    merged_fire = []
    for fb in raw_fire_boxes:
        merged = False
        for m in merged_fire:
            # Check if close or overlapping
            if not (fb[0] > m[2] + 40 or fb[2] < m[0] - 40 or fb[1] > m[3] + 40 or fb[3] < m[1] - 40):
                m[0] = min(m[0], fb[0])
                m[1] = min(m[1], fb[1])
                m[2] = max(m[2], fb[2])
                m[3] = max(m[3], fb[3])
                m[4] += fb[4]
                merged = True
                break
        if not merged:
            merged_fire.append(list(fb))

    for m in merged_fire:
        fire_area = m[4]
        conf = round(min(0.68 + (fire_area / total_px) * 8.0, 0.95), 2)
        detections.append({
            "label": "fire",
            "confidence": conf,
            "bbox": [m[0], m[1], m[2], m[3]],
        })
    indoor_boxes = [d["bbox"] for d in (existing_objects or []) if is_indoor_class(d.get("label", ""))]
    has_vehicle = any(d.get("label") in VEHICLE_CLASSES for d in (existing_objects or []))
    has_flame = bool(merged_fire) or any(d.get("label") == "fire" for d in (existing_objects or []))
    has_closeup_person = any(
        (((pb[2] - pb[0]) * (pb[3] - pb[1])) / total_px) >= 0.14 for pb in person_boxes
    )

    # =========================================================================
    # 2. Smoke Detection: Diffuse turbulent plumes (gray/white & dark charcoal)
    # =========================================================================
    # Suppress smoke heuristic only for indoor/webcam close-up portraits when no flame is present
    is_indoor_env = (bool(non_screen_indoor_boxes) or (has_closeup_person and not has_vehicle)) and not has_flame

    if not is_indoor_env:
        upper_h = int(h * 0.85)
        upper_hsv = hsv[:upper_h, :]
        upper_gray = cv2.cvtColor(image[:upper_h, :], cv2.COLOR_BGR2GRAY)
        # Cover both light gray/white smoke and dense dark charcoal/black fire smoke
        light_smoke_mask = cv2.inRange(upper_hsv, (0, 0, 115), (180, 58, 242))
        dark_smoke_mask = cv2.inRange(upper_hsv, (0, 0, 28), (180, 65, 114))
        smoke_mask = cv2.bitwise_or(light_smoke_mask, dark_smoke_mask)
        smoke_cleaned = cv2.morphologyEx(smoke_mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
        smoke_cleaned = cv2.morphologyEx(smoke_cleaned, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
        smoke_contours, _ = cv2.findContours(smoke_cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        for cnt in smoke_contours:
            area = cv2.contourArea(cnt)
            min_smoke_area = total_px * (0.03 if (has_flame or has_vehicle) else 0.055)
            if area > min_smoke_area:  # Significant smoke plume
                x, y, cw, ch = cv2.boundingRect(cnt)
                box_area = max(float(cw * ch), 1.0)
                roi_gray = upper_gray[y:y+ch, x:x+cw]
                roi_s = upper_hsv[y:y+ch, x:x+cw, 1]
                roi_mask = smoke_cleaned[y:y+ch, x:x+cw] > 0
                if roi_gray.size <= 100 or not np.any(roi_mask):
                    continue

                lap_var = float(cv2.Laplacian(roi_gray, cv2.CV_64F).var())
                gray_std = float(np.std(roi_gray))
                inside_gray = roi_gray[roi_mask]
                inside_std = float(np.std(inside_gray))
                mean_sat_inside = float(np.mean(roi_s[roi_mask]))
                blur_lap = float(
                    cv2.Laplacian(cv2.GaussianBlur(roi_gray, (5, 5), 0), cv2.CV_64F).var()
                )
                canny_ratio = float(np.mean(cv2.Canny(roi_gray, 80, 180) > 0))

                # Exclude crisp architectural roofs/trees/roads (high blurred Laplacian + dense sharp edges or colorful interiors)
                if mean_sat_inside > 48.0:
                    continue
                if not has_flame and blur_lap > 65.0 and canny_ratio > 0.11:
                    continue
                # Exclude smooth metallic car paint / dark vehicle bodywork when no flame is present
                if not has_flame and vehicle_boxes:
                    s_area = max(float(cw * ch), 1.0)
                    in_vehicle = max(
                        max(0.0, min(float(x + cw), vx2) - max(float(x), vx1))
                        * max(0.0, min(float(y + ch), vy2) - max(float(y), vy1))
                        for vx1, vy1, vx2, vy2 in vehicle_boxes
                    ) / s_area
                    if in_vehicle >= 0.65:
                        continue

                # Exclude uniform flat clear/overcast sky bands hugging the very top border
                is_flat_sky_band = y <= 3 and (cw / w) >= 0.88 and (ch / h) <= 0.48 and gray_std < 26.0
                if is_flat_sky_band:
                    continue

                # Billowing smoke has either chaotic texture (lap_var) or strong dark-to-light cloud gradients (inside_std + dark core)
                min_lap = 4.5 if (has_flame or has_vehicle) else 6.0
                min_std = 14.0 if (has_flame or has_vehicle) else 19.0
                has_billowing_plume = inside_std >= 20.0 and float(np.mean(inside_gray < 155)) >= 0.18
                if (lap_var < min_lap or gray_std < min_std) and not has_billowing_plume:
                    continue

                # Reject candidate smoke boxes heavily overlapping closeup people or indoor items
                if not has_flame:
                    overlaps_person = False
                    for pb in person_boxes:
                        ix1 = max(float(x), pb[0])
                        iy1 = max(float(y), pb[1])
                        ix2 = min(float(x + cw), pb[2])
                        iy2 = min(float(y + ch), pb[3])
                        inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
                        pb_area = max((pb[2] - pb[0]) * (pb[3] - pb[1]), 1.0)
                        if (inter / box_area > 0.25) or (inter / pb_area > 0.30):
                            overlaps_person = True
                            break
                    if overlaps_person:
                        continue

                conf = round(min(0.56 + (area / total_px) * 0.45, 0.80 if has_flame else 0.74), 2)
                detections.append({
                    "label": "smoke",
                    "confidence": conf,
                    "bbox": [float(x), float(y), float(x + cw), float(y + ch)],
                })

    # =========================================================================
    # 3. Flood Detection: Turbid brown/tan & dark/blue inundated terrain
    # =========================================================================
    has_combustion = any(d.get("label") in ("fire", "smoke") for d in detections)

    # Suppress flood heuristics on indoor furniture scenes or close-up webcam portraits
    is_indoor_scene = (bool(non_screen_indoor_boxes) or (has_closeup_person and not has_vehicle)) and not has_combustion

    if not is_indoor_scene:
        # Scan from 25% height downward so aerial street/river floods and ground floods are both captured
        flood_start = int(h * 0.25)
        flood_hsv = hsv[flood_start:, :]
        flood_gray = cv2.cvtColor(image[flood_start:, :], cv2.COLOR_BGR2GRAY)
        scan_area = float((h - flood_start) * w)

        # Turbid/muddy brown/tan floodwater (captures darker storm mud V=40..180 AND bright muddy silt V=180..242)
        murky_mask = cv2.inRange(flood_hsv, (7, 24, 40), (34, 175, 242))
        # Dark/blueish standing water restricted strictly to lower half (>= 50% image height) so sky never matches
        deep_mask = cv2.inRange(flood_hsv, (85, 35, 35), (135, 195, 200))
        upper_cutoff_in_roi = max(0, int(h * 0.50) - flood_start)
        if upper_cutoff_in_roi > 0:
            deep_mask[:upper_cutoff_in_roi, :] = 0
        water_combined = cv2.bitwise_or(murky_mask, deep_mask)
        water_cleaned = cv2.morphologyEx(water_combined, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
        water_cleaned = cv2.morphologyEx(water_cleaned, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15)))

        water_contours, _ = cv2.findContours(water_cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in water_contours:
            area = cv2.contourArea(cnt)
            # Significant floodwater body (>= 8.5% of scan area; stricter when combustion is already active)
            min_flood_ratio = 0.18 if has_combustion else (0.06 if has_vehicle else 0.085)
            if (area / scan_area) < min_flood_ratio:
                continue

            x, y, cw, ch = cv2.boundingRect(cnt)
            # Accept either horizontal street flooding OR vertical/aerial flooded river channels
            if cw < (w * 0.18) and ch < (h * 0.28):
                continue
            box_area = max(float(cw * ch), 1.0)
            candidate_box = [float(x), float(flood_start + y), float(x + cw), float(flood_start + y + ch)]

            # Reject if candidate heavily overlaps a detected person (person's clothes/skin)
            is_person_body = False
            for pb in person_boxes:
                ix1 = max(candidate_box[0], pb[0])
                iy1 = max(candidate_box[1], pb[1])
                ix2 = min(candidate_box[2], pb[2])
                iy2 = min(candidate_box[3], pb[3])
                inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
                pb_area = max((pb[2] - pb[0]) * (pb[3] - pb[1]), 1.0)
                if (inter / box_area) > 0.25 or (inter / pb_area) > 0.35:
                    is_person_body = True
                    break
            if is_person_body:
                continue

            # Reject flat, uniform non-water surfaces (painted walls, desks, plain studio backdrops)
            roi_gray = flood_gray[y:y+ch, x:x+cw]
            roi_s = flood_hsv[y:y+ch, x:x+cw, 1]
            if roi_gray.size > 100:
                lap_var = float(cv2.Laplacian(roi_gray, cv2.CV_64F).var())
                gray_std = float(np.std(roi_gray))
                if lap_var < 15.0 or gray_std < 15.0:
                    continue
                # Reject uniform indoor orange/beige walls even with mild compression noise
                if float(np.std(roi_s)) < 8.0 and gray_std < 22.0:
                    continue

            # Confidence scales clearly with inundated fraction & vehicle co-occurrence
            full_frac = area / total_px
            y_center_norm = (flood_start + y + ch / 2.0) / h
            conf = round(min(0.56 + (full_frac * 0.85) + (0.08 if has_vehicle else 0.0) + (y_center_norm * 0.04), 0.90), 2)
            detections.append({
                "label": "flood",
                "confidence": conf,
                "bbox": candidate_box,
            })

    return consolidate_detections(detections)


def _bbox_iou(box_a: List[float], box_b: List[float]) -> float:
    ix1 = max(box_a[0], box_b[0])
    iy1 = max(box_a[1], box_b[1])
    ix2 = min(box_a[2], box_b[2])
    iy2 = min(box_a[3], box_b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area1 = max(0.0, box_a[2] - box_a[0]) * max(0.0, box_a[3] - box_a[1])
    area2 = max(0.0, box_b[2] - box_b[0]) * max(0.0, box_b[3] - box_b[1])
    union = area1 + area2 - inter
    return inter / union if union > 0 else 0.0


def _containment_ratio(inner: List[float], outer: List[float]) -> float:
    ix1 = max(inner[0], outer[0])
    iy1 = max(inner[1], outer[1])
    ix2 = min(inner[2], outer[2])
    iy2 = min(inner[3], outer[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    inner_area = max(0.0, inner[2] - inner[0]) * max(0.0, inner[3] - inner[1])
    return inter / inner_area if inner_area > 0 else 0.0


def _has_upper_body_skin_or_face(image: Optional[np.ndarray], bbox: List[float]) -> bool:
    """Checks whether the upper half of a person bbox contains realistic face/skin cues."""
    if image is None or len(image.shape) < 2:
        return True
    img_h, img_w = image.shape[:2]
    x1 = max(0, min(img_w - 1, int(bbox[0])))
    y1 = max(0, min(img_h - 1, int(bbox[1])))
    x2 = max(x1 + 1, min(img_w, int(bbox[2])))
    y2 = max(y1 + 1, min(img_h, int(bbox[3])))
    upper_y2 = max(y1 + 1, min(y2, y1 + int((y2 - y1) * 0.58)))
    crop = image[y1:upper_y2, x1:x2]
    if crop.size == 0 or crop.shape[0] < 8 or crop.shape[1] < 8:
        return False

    ycrcb = cv2.cvtColor(crop, cv2.COLOR_BGR2YCrCb)
    y_ch, cr_ch, cb_ch = cv2.split(ycrcb)
    skin_mask = (y_ch >= 42) & (cr_ch >= 133) & (cr_ch <= 175) & (cb_ch >= 77) & (cb_ch <= 129)
    if float(np.mean(skin_mask)) >= 0.018:
        return True

    cascade = _get_face_cascade()
    if cascade is not None:
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=3, minSize=(20, 20))
        if len(faces) > 0:
            return True
    return False


def _filter_giant_person_boxes(
    person_boxes: List[Dict],
    image_shape: Optional[tuple] = None,
    image: Optional[np.ndarray] = None,
) -> List[Dict]:
    """
    Removes phantom, sliver, duplicate-overlapping, hanging-garment, and giant
    spanning person boxes while strictly keeping genuine distinct people separate.
    """
    if not person_boxes:
        return person_boxes

    img_h = float(image_shape[0]) if (image_shape is not None and len(image_shape) >= 2) else 0.0
    img_w = float(image_shape[1]) if (image_shape is not None and len(image_shape) >= 2) else 0.0
    frame_area = max(img_h * img_w, 1.0) if (img_h > 0 and img_w > 0) else 0.0

    # 1. Remove tiny border slivers and extreme aspect artifacts (e.g. curtain/edge strips)
    stage1: List[Dict] = []
    for det in person_boxes:
        box = det["bbox"]
        conf = float(det.get("confidence", 0.0))
        bw = max(0.0, box[2] - box[0])
        bh = max(0.0, box[3] - box[1])
        aspect = bh / max(bw, 1.0)
        inv_aspect = bw / max(bh, 1.0)
        if frame_area > 0 and conf < 0.72:
            if bw < 0.045 * img_w or bh < 0.07 * img_h or aspect > 6.5 or inv_aspect > 4.5:
                continue
        stage1.append(det)

    # Preserve highest-confidence fallback if everything was edge-filtered unexpectedly
    working = stage1 if stage1 else person_boxes

    # 2. Remove giant spanning boxes when >= 2 smaller individual person boxes exist inside them
    stage2: List[Dict] = []
    if len(working) >= 3 and frame_area > 0:
        for idx, det in enumerate(working):
            box = det["bbox"]
            bw = max(0.0, box[2] - box[0])
            bh = max(0.0, box[3] - box[1])
            area = bw * bh
            is_giant = (area / frame_area) >= 0.55 or (bw >= 0.78 * img_w and bh >= 0.60 * img_h)
            if is_giant:
                enclosed_count = 0
                for jdx, other in enumerate(working):
                    if jdx == idx:
                        continue
                    obox = other["bbox"]
                    oarea = max(0.0, obox[2] - obox[0]) * max(0.0, obox[3] - obox[1])
                    if oarea < area * 0.85 and _containment_ratio(obox, box) >= 0.50:
                        enclosed_count += 1
                if enclosed_count >= 2:
                    continue
            stage2.append(det)
        working = stage2 if stage2 else working

    # 3. Suppress lower-confidence contained/overlapping duplicate sub-boxes
    ordered = sorted(working, key=lambda d: float(d.get("confidence", 0.0)), reverse=True)
    stage3: List[Dict] = []
    for det in ordered:
        box = det["bbox"]
        conf = float(det.get("confidence", 0.0))
        is_duplicate = False
        for kept in stage3:
            kbox = kept["bbox"]
            kconf = float(kept.get("confidence", 0.0))
            iou = _bbox_iou(box, kbox)
            contain_in_kept = _containment_ratio(box, kbox)
            contain_kept = _containment_ratio(kbox, box)
            # Only drop clear sub-box/overlapping duplicates when confidence gap >= 0.10 or IoU is high
            if iou >= 0.45:
                is_duplicate = True
                break
            if conf < 0.78 and (kconf - conf) >= 0.10 and (contain_in_kept >= 0.38 or contain_kept >= 0.45 or iou >= 0.25):
                is_duplicate = True
                break
        if not is_duplicate:
            stage3.append(det)

    # 4. Suppress low-confidence hanging-garment/wall-texture boxes beside a dominant foreground person
    if image is not None and frame_area > 0 and len(stage3) >= 2:
        dominant = stage3[0]
        dom_box = dominant["bbox"]
        dom_conf = float(dominant.get("confidence", 0.0))
        dom_area = max(0.0, dom_box[2] - dom_box[0]) * max(0.0, dom_box[3] - dom_box[1])
        if dom_conf >= 0.70 and (dom_area / frame_area) >= 0.12:
            verified: List[Dict] = [dominant]
            for det in stage3[1:]:
                box = det["bbox"]
                conf = float(det.get("confidence", 0.0))
                area = max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])
                touches_top_fringe = box[1] <= (0.04 * img_h) and box[3] <= (0.68 * img_h)
                near_dom_upper = (
                    box[0] <= dom_box[2] + (0.06 * img_w)
                    and box[2] >= dom_box[0] - (0.06 * img_w)
                    and box[1] <= (0.45 * img_h)
                    and area < dom_area * 0.60
                )
                if conf < 0.74 and (touches_top_fringe or near_dom_upper):
                    if not _has_upper_body_skin_or_face(image, box):
                        continue
                verified.append(det)
            stage3 = verified

    return stage3 or working


def consolidate_detections(
    detections: List[Dict],
    iou_threshold: float = 0.20,
    proximity_px: float = 50.0,
    image_shape: Optional[tuple] = None,
    image: Optional[np.ndarray] = None,
) -> List[Dict]:
    """
    Consolidates fragmented hazard detections (e.g. multiple 'fire' or 'smoke' boxes)
    using IoU and spatial proximity merging, while strictly preserving distinct individual
    detections for 'person' and filtering phantom/duplicate detections.
    """
    if not detections:
        return []

    by_label = {}
    for d in detections:
        lbl = d.get("label", "object")
        by_label.setdefault(lbl, []).append(d)

    consolidated = []

    for lbl, group in by_label.items():
        norm_lbl = str(lbl).lower().strip()
        is_hazard = norm_lbl in ("fire", "smoke", "flood", "road_accident", "crowd_hazard", "blocked_road")
        is_person = norm_lbl in PERSON_CLASSES or norm_lbl == "pedestrian"

        kept_boxes: List[Dict] = []
        for det in sorted(group, key=lambda x: x.get("confidence", 0.0), reverse=True):
            box = [float(b) for b in det.get("bbox", [0, 0, 0, 0])]
            conf = float(det.get("confidence", 0.0))

            if is_hazard:
                merged = False
                for m in kept_boxes:
                    mb = m["bbox"]
                    iou = _bbox_iou(box, mb)
                    x_overlap = not (box[0] > mb[2] + proximity_px or box[2] < mb[0] - proximity_px)
                    y_overlap = not (box[1] > mb[3] + proximity_px or box[3] < mb[1] - proximity_px)
                    if iou >= iou_threshold or (x_overlap and y_overlap):
                        m["bbox"] = [
                            float(min(box[0], mb[0])),
                            float(min(box[1], mb[1])),
                            float(max(box[2], mb[2])),
                            float(max(box[3], mb[3])),
                        ]
                        m["confidence"] = round(max(m["confidence"], conf), 2)
                        merged = True
                        break
                if not merged:
                    item = dict(det)
                    item["bbox"] = box
                    item["confidence"] = conf
                    kept_boxes.append(item)
            else:
                # Preserve distinct person and object boxes; suppress only near-identical duplicate boxes
                dup_iou = 0.50 if is_person else 0.70
                is_duplicate = any(_bbox_iou(box, m["bbox"]) >= dup_iou for m in kept_boxes)
                if not is_duplicate:
                    item = dict(det)
                    item["bbox"] = box
                    item["confidence"] = conf
                    kept_boxes.append(item)

        if is_person:
            kept_boxes = _filter_giant_person_boxes(kept_boxes, image_shape=image_shape, image=image)

        consolidated.extend(kept_boxes)

    # Suppress duplicate cross-label vehicle predictions on the same vehicle (e.g. car + truck at IoU >= 0.65)
    # while preserving real multi-vehicle collisions (which typically overlap at IoU ~ 0.25-0.45).
    four_wheel_vehicles = {"car", "truck", "bus", "vehicle"}
    vehicle_items = [d for d in consolidated if str(d.get("label", "")).lower().strip() in four_wheel_vehicles]
    if len(vehicle_items) >= 2:
        other_items = [d for d in consolidated if str(d.get("label", "")).lower().strip() not in four_wheel_vehicles]
        dedup_vehicles: List[Dict] = []
        for det in sorted(vehicle_items, key=lambda x: float(x.get("confidence", 0.0)), reverse=True):
            box = det["bbox"]
            if any(_bbox_iou(box, kept["bbox"]) >= 0.65 for kept in dedup_vehicles):
                continue
            dedup_vehicles.append(det)
        consolidated = dedup_vehicles + other_items

    return consolidated


def _is_standard_coco_model(model_obj) -> bool:
    names = getattr(model_obj, "names", None)
    if not isinstance(names, dict) or len(names) < 50:
        return False
    vals = {str(v).lower().strip() for v in names.values()}
    return "person" in vals and "car" in vals and "cat" in vals and "dog" in vals


def detect(image: np.ndarray) -> List[Dict]:
    """
    Runs disaster-object detection on a single BGR image (numpy array).
    Uses calibrated per-class thresholds, restricts generic COCO models to
    safety/traffic/screen classes (eliminating cat/dog/clutter hallucinations),
    suppresses phantom person boxes, and merges localized disaster cues.
    """
    global _model, _model_kind
    if _model_kind is None:
        _try_load_ultralytics_model()

    context_objects: List[Dict] = []
    emitted_objects: List[Dict] = []

    if _model_kind in ("yolo", "yolo_generic") and _model is not None:
        base_conf = max(0.38, min(float(settings.VISION_CONFIDENCE_THRESHOLD), 0.55))
        person_min_conf = max(0.55, base_conf)
        vehicle_min_conf = max(0.45, base_conf - 0.05)

        predict_kwargs: Dict[str, Any] = {
            "conf": min(person_min_conf, vehicle_min_conf, 0.40),
            "iou": 0.45,
            "imgsz": 640,
            "verbose": False,
        }
        use_coco_filter = _model_kind == "yolo_generic" and _is_standard_coco_model(_model)
        if use_coco_filter:
            predict_kwargs["classes"] = COCO_RELEVANT_CLASS_IDS

        try:
            results = _model.predict(image, **predict_kwargs)
        except TypeError:
            predict_kwargs.pop("classes", None)
            predict_kwargs.pop("imgsz", None)
            results = _model.predict(image, conf=predict_kwargs["conf"], iou=0.45, verbose=False)

        for r in results:
            for box in r.boxes:
                cls_id = int(box.cls[0])
                raw_label = _model.names.get(cls_id, str(cls_id)) if hasattr(_model, "names") else str(cls_id)
                norm_label = str(raw_label).lower().strip()
                conf = float(box.conf[0])
                xyxy = box.xyxy[0].tolist()

                det_item = {"label": raw_label, "confidence": round(conf, 2), "bbox": xyxy}

                if norm_label in SCREEN_CONTEXT_LABELS:
                    # Keep screen detections strictly as internal ROI context for screen-fire heuristics
                    if conf >= 0.38:
                        context_objects.append(det_item)
                    continue

                if norm_label in PERSON_CLASSES or norm_label == "pedestrian":
                    if conf < person_min_conf:
                        continue
                elif norm_label in VEHICLE_CLASSES:
                    if conf < vehicle_min_conf:
                        continue
                elif _model_kind == "yolo_generic":
                    # Drop irrelevant COCO classes (cat, dog, teddy bear, tie, bed, toothbrush, etc.)
                    if norm_label not in ALLOWED_EMITTED_LABELS:
                        continue
                    if conf < base_conf:
                        continue
                else:
                    if conf < max(0.35, base_conf - 0.10):
                        continue

                context_objects.append(det_item)
                emitted_objects.append(det_item)

        # Run heuristic disaster cues if generic COCO model or no custom fire/smoke/flood emitted yet
        if _model_kind == "yolo_generic" or not any(
            str(d.get("label", "")).lower() in ("fire", "smoke", "flood") for d in emitted_objects
        ):
            cues = _heuristic_fire_smoke_flood(image, existing_objects=context_objects)
            emitted_objects.extend(cues)

        return consolidate_detections(emitted_objects, image_shape=image.shape, image=image)

    return consolidate_detections(_heuristic_fire_smoke_flood(image), image_shape=image.shape, image=image)


def estimate_affected_area(bbox: List[float], image_shape, gsd_m_per_px: float = 0.05) -> float:
    """
    Rough affected-area estimate in square meters from a bounding box,
    given an assumed ground-sample-distance (meters/pixel).
    """
    x1, y1, x2, y2 = bbox
    width_px = max(x2 - x1, 0)
    height_px = max(y2 - y1, 0)
    return round(width_px * height_px * (gsd_m_per_px ** 2), 2)


CLASS_LIST = DISASTER_CLASSES

