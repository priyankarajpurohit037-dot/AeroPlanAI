"""AeroPlan-Agent :: Image I/O helpers"""
import numpy as np
import cv2


def load_image(path: str) -> np.ndarray:
    img = cv2.imread(path)
    if img is None:
        raise FileNotFoundError(f"Could not read image at {path}")
    return img


def capture_webcam_frame(device_index: int = 0) -> np.ndarray:
    """Grabs a single frame from a local webcam (acts as CCTV feed)."""
    cap = cv2.VideoCapture(device_index)
    if not cap.isOpened():
        raise RuntimeError("Webcam not accessible.")
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError("Failed to capture frame from webcam.")
    return frame


import base64

COLOR_PALETTE = {
    "fire": (0, 0, 235),             # Vivid Red
    "smoke": (0, 140, 255),           # Orange
    "flood": (230, 180, 0),           # Bright Cyan/Blue
    "road_accident": (50, 0, 210),    # Crimson
    "blocked_road": (0, 180, 255),    # Amber
    "crowd_hazard": (180, 50, 210),   # Purple
    "car": (220, 120, 0),             # Steel Blue
    "truck": (200, 100, 0),
    "bus": (200, 140, 20),
    "motorcycle": (200, 80, 50),
    "bicycle": (180, 180, 50),
    "vehicle": (220, 120, 0),
    "person": (50, 200, 80),          # Emerald Green
}


def draw_detections(image: np.ndarray, detections: list) -> np.ndarray:
    """Draws color-coded bounding boxes and badges on an image."""
    if image is None or not detections:
        return image.copy() if image is not None else np.zeros((100, 100, 3), dtype=np.uint8)

    out = image.copy()
    h, w = out.shape[:2]

    for d in detections:
        bbox = d.get("bbox")
        if not bbox or len(bbox) < 4:
            continue
        x1, y1, x2, y2 = [int(v) for v in bbox]
        x1 = max(0, min(x1, w - 1))
        y1 = max(0, min(y1, h - 1))
        x2 = max(0, min(x2, w - 1))
        y2 = max(0, min(y2, h - 1))

        lbl = d.get("label", "object")
        conf = float(d.get("confidence", 0.0))
        color = COLOR_PALETTE.get(lbl, (0, 200, 255))

        # Bounding box
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)

        # Label tag: clean labels without confidence/score numbers for people, fire, and smoke
        norm_lbl = str(lbl).lower().strip()
        is_person = norm_lbl in ("person", "pedestrian")
        if is_person:
            text = "Person"
        elif norm_lbl == "fire":
            text = "Fire"
        elif norm_lbl == "smoke":
            text = "Smoke"
        else:
            text = f"{lbl.upper()} {int(conf * 100)}%"

        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = 0.55
        thickness = 1
        (tw, th), _baseline = cv2.getTextSize(text, font, scale, thickness)

        # Place Person label centered above/at the top head region of the person box
        if is_person:
            tag_x1 = max(0, min(w - tw - 8, (x1 + x2 - tw - 8) // 2))
        else:
            tag_x1 = x1
        tag_x2 = min(w, tag_x1 + tw + 8)
        tag_y2 = y1 if y1 >= th + 8 else min(h, y1 + th + 8)
        tag_y1 = max(0, tag_y2 - th - 8)

        # Draw filled background for label tag
        cv2.rectangle(out, (tag_x1, tag_y1), (tag_x2, tag_y2), color, -1)
        cv2.putText(
            out,
            text,
            (tag_x1 + 4, tag_y2 - 4),
            font,
            scale,
            (255, 255, 255),
            thickness,
            cv2.LINE_AA,
        )

    return out


def analyze_image_quality(image: np.ndarray) -> dict:
    """
    Computes image input quality metrics: resolution, brightness, sharpness, and visibility.
    Returns structured quality analysis with an overall reliability score (0-100).
    """
    if image is None or not isinstance(image, np.ndarray) or image.size == 0:
        return {
            "resolution": "0x0",
            "resolution_tier": "LOW",
            "brightness": 0.0,
            "brightness_tier": "UNDEREXPOSED",
            "sharpness": 0.0,
            "sharpness_tier": "BLURRY",
            "contrast": 0.0,
            "contrast_tier": "LOW",
            "overall_reliability": 0,
            "quality_warning": "⚠️ No valid image frame provided.",
        }

    h, w = image.shape[:2]
    total_px = h * w
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image

    # 1. Resolution Tier
    if total_px >= 1920 * 1080:
        res_tier = "EXCELLENT"
        res_score = 30
    elif total_px >= 1280 * 720:
        res_tier = "GOOD"
        res_score = 25
    elif total_px >= 640 * 480:
        res_tier = "MODERATE"
        res_score = 18
    else:
        res_tier = "LOW"
        res_score = 10

    # 2. Brightness (Luminance)
    mean_bright = float(np.mean(gray))
    if 70 <= mean_bright <= 190:
        bright_tier = "GOOD"
        bright_score = 20
    elif 45 <= mean_bright < 70 or 190 < mean_bright <= 215:
        bright_tier = "ACCEPTABLE"
        bright_score = 14
    elif mean_bright < 45:
        bright_tier = "UNDEREXPOSED"
        bright_score = 6
    else:
        bright_tier = "OVEREXPOSED"
        bright_score = 6

    # 3. Sharpness (Laplacian variance)
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if lap_var >= 140:
        sharp_tier = "SHARP"
        sharp_score = 30
    elif lap_var >= 55:
        sharp_tier = "MODERATE"
        sharp_score = 20
    else:
        sharp_tier = "BLURRY"
        sharp_score = 8

    # 4. Contrast / Visibility (Standard Deviation)
    contrast = float(np.std(gray))
    if contrast >= 45:
        contrast_tier = "GOOD"
        contrast_score = 20
    elif contrast >= 25:
        contrast_tier = "MODERATE"
        contrast_score = 14
    else:
        contrast_tier = "LOW"
        contrast_score = 6

    overall_reliability = min(100, max(10, res_score + bright_score + sharp_score + contrast_score))

    warning = ""
    if overall_reliability < 60:
        warning = "⚠️ Detection reliability may be reduced due to low image quality (low resolution or blur)."

    return {
        "resolution": f"{w}x{h}",
        "resolution_tier": res_tier,
        "dimensions": (w, h),
        "brightness": round(mean_bright, 1),
        "brightness_tier": bright_tier,
        "sharpness": round(lap_var, 1),
        "sharpness_tier": sharp_tier,
        "contrast": round(contrast, 1),
        "contrast_tier": contrast_tier,
        "overall_reliability": overall_reliability,
        "reliability_score": overall_reliability,
        "is_low_quality": overall_reliability < 60,
        "quality_warning": warning,
        "quality_warnings": [warning] if warning else [],
    }


def encode_image_to_base64(image: np.ndarray, quality: int = 85) -> str:
    """Encodes a BGR numpy image to a base64 JPEG string."""
    if image is None:
        return ""
    success, buffer = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not success:
        return ""
    return base64.b64encode(buffer).decode("utf-8")

