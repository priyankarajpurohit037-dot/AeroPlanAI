"""
AeroPlan-Agent :: Unit & integration tests
Run: pytest tests/ -v
"""
import numpy as np
from backend.agents.state import AeroPlanState
from backend.agents.verification_agent import verification_agent
from backend.agents.risk_agent import risk_agent
from backend.ml import detector


from backend.ml.labels import normalize_label, is_benign_class, is_emergency_class
from backend.ml.scene_understanding import analyze_scene


def test_verification_rejects_low_confidence():
    state: AeroPlanState = {
        "detections": [{"label": "fire", "confidence": 0.2, "emergency_type": "fire", "bbox": [0, 0, 10, 10]}],
        "weather": {"humidity_pct": 50, "wind_speed_ms": 2, "rainfall_mm": 0},
        "satellite_context": {"firms": {"available": False}},
        "agent_logs": [],
    }
    out = verification_agent(state)
    assert out["is_true_emergency"] is False


def test_verification_accepts_corroborated_fire():
    state: AeroPlanState = {
        "detections": [{"label": "fire", "confidence": 0.6, "emergency_type": "fire", "bbox": [0, 0, 50, 50]}],
        "weather": {"humidity_pct": 20, "wind_speed_ms": 8, "rainfall_mm": 0},
        "satellite_context": {"firms": {"available": True, "hotspot_count": 3}},
        "agent_logs": [],
    }
    out = verification_agent(state)
    assert out["is_true_emergency"] is True
    assert out["emergency_confidence"] > 0.6
    assert "confidence_breakdown" in out
    assert out["confidence_breakdown"]["weather_adjustment"] > 0


def test_risk_agent_scales_with_wind_for_fire():
    base_state: AeroPlanState = {
        "is_true_emergency": True,
        "emergency_type": "fire",
        "emergency_confidence": 0.8,
        "detections": [{"label": "fire", "affected_area_m2": 500}],
        "weather": {"wind_speed_ms": 2},
        "agent_logs": [],
    }
    low_wind = risk_agent(dict(base_state))

    high_wind_state = dict(base_state)
    high_wind_state["weather"] = {"wind_speed_ms": 14}
    high_wind = risk_agent(high_wind_state)

    assert high_wind["risk_score"] > low_wind["risk_score"]


def test_heuristic_detector_runs_on_blank_image():
    img = np.zeros((200, 200, 3), dtype=np.uint8)
    dets = detector._heuristic_fire_smoke_flood(img)
    assert isinstance(dets, list)


def test_false_alarm_skips_severity():
    state: AeroPlanState = {
        "is_true_emergency": False,
        "detections": [],
        "agent_logs": [],
    }
    out = risk_agent(state)
    assert out["severity"] == "none"
    assert out["risk_score"] == 0.0


# =========================================================================
# REQUIRED TEST SCENARIOS (Tests 1 to 6)
# =========================================================================

def test_scenario_1_normal_car():
    """
    TEST 1: Normal Car
    Input: Normal car detection.
    Expected: Emergency = False. Reason explains vehicle detected with no hazardous evidence.
    """
    raw_dets = [{"label": "car", "confidence": 0.88, "bbox": [100, 200, 400, 500]}]
    scene = analyze_scene(raw_dets, image_shape=(720, 1280, 3))
    assert scene["is_hazard_detected"] is False
    assert scene["collision_detected"] is False

    state: AeroPlanState = {
        "raw_detections": raw_dets,
        "detections": raw_dets,
        "scene_analysis": scene,
        "emergency_candidates": scene["candidates"],
        "weather": {"humidity_pct": 50, "wind_speed_ms": 3, "rainfall_mm": 0},
        "agent_logs": [],
    }
    out = verification_agent(state)
    assert out["is_true_emergency"] is False
    assert out["emergency_type"] == "none"
    assert any("no evidence of collision" in n.lower() for n in out["verification_notes"])


def test_scenario_2_normal_person():
    """
    TEST 2: Normal Person
    Input: Pedestrian detection.
    Expected: Emergency = False. Reason explains person detected with no emergency cues.
    """
    raw_dets = [{"label": "person", "confidence": 0.85, "bbox": [150, 100, 220, 350]}]
    scene = analyze_scene(raw_dets, image_shape=(720, 1280, 3))
    assert scene["is_hazard_detected"] is False
    assert scene["crowd_risk_detected"] is False

    state: AeroPlanState = {
        "raw_detections": raw_dets,
        "detections": raw_dets,
        "scene_analysis": scene,
        "emergency_candidates": scene["candidates"],
        "weather": {"humidity_pct": 50, "wind_speed_ms": 3, "rainfall_mm": 0},
        "agent_logs": [],
    }
    out = verification_agent(state)
    assert out["is_true_emergency"] is False
    assert out["emergency_type"] == "none"
    assert any("no emergency condition" in n.lower() for n in out["verification_notes"])


def test_scenario_3_fire_hazard():
    """
    TEST 3: Fire Hazard
    Input: Fire detection + weather corroboration.
    Expected: Emergency = True, emergency_type = "fire", high risk score.
    """
    dets = [{"label": "fire", "confidence": 0.75, "emergency_type": "fire", "bbox": [200, 200, 500, 500]}]
    state: AeroPlanState = {
        "raw_detections": dets,
        "detections": dets,
        "scene_analysis": {"candidates": dets, "is_hazard_detected": True, "scene_summary": "Fire detected"},
        "emergency_candidates": dets,
        "weather": {"humidity_pct": 25, "wind_speed_ms": 7.0, "rainfall_mm": 0.0},
        "satellite_context": {"firms": {"available": True, "hotspot_count": 2}},
        "agent_logs": [],
    }
    out_verify = verification_agent(state)
    assert out_verify["is_true_emergency"] is True
    assert out_verify["emergency_type"] == "fire"
    assert out_verify["emergency_confidence"] >= 0.75

    out_risk = risk_agent(out_verify)
    assert out_risk["risk_score"] > 50
    assert out_risk["severity"] in ("high", "critical")


def test_scenario_4_road_accident():
    """
    TEST 4: Road Accident
    Input: Multiple overlapping vehicles.
    Expected: Scene understanding flags road_accident candidate, Verification confirms emergency.
    """
    # Two vehicles colliding with significant bounding box overlap
    raw_dets = [
        {"label": "car", "confidence": 0.85, "bbox": [200, 250, 450, 450]},
        {"label": "truck", "confidence": 0.82, "bbox": [320, 260, 580, 470]},
    ]
    scene = analyze_scene(raw_dets, image_shape=(720, 1280, 3))
    assert scene["collision_detected"] is True
    assert len(scene["candidates"]) >= 1
    assert scene["candidates"][0]["label"] == "road_accident"

    state: AeroPlanState = {
        "raw_detections": raw_dets,
        "detections": raw_dets + scene["candidates"],
        "scene_analysis": scene,
        "emergency_candidates": scene["candidates"],
        "weather": {"humidity_pct": 50, "wind_speed_ms": 2.0, "rainfall_mm": 0.0},
        "agent_logs": [],
    }
    out_verify = verification_agent(state)
    assert out_verify["is_true_emergency"] is True
    assert out_verify["emergency_type"] == "road_accident"

    out_risk = risk_agent(out_verify)
    assert out_risk["risk_score"] > 30


def test_scenario_5_flood():
    """
    TEST 5: Flood
    Input: Flood cue + heavy rainfall.
    Expected: Emergency = True, emergency_type = "flood", rainfall amplification applied.
    """
    dets = [{"label": "flood", "confidence": 0.70, "emergency_type": "flood", "bbox": [0, 400, 1280, 720]}]
    state: AeroPlanState = {
        "raw_detections": dets,
        "detections": dets,
        "scene_analysis": {"candidates": dets, "is_hazard_detected": True, "scene_summary": "Flood water detected"},
        "emergency_candidates": dets,
        "weather": {"humidity_pct": 90, "wind_speed_ms": 4.0, "rainfall_mm": 22.0},
        "agent_logs": [],
    }
    out_verify = verification_agent(state)
    assert out_verify["is_true_emergency"] is True
    assert out_verify["emergency_type"] == "flood"
    assert out_verify["confidence_breakdown"]["weather_adjustment"] > 0

    out_risk = risk_agent(out_verify)
    assert out_risk["risk_score"] > 40


def test_scenario_6_normal_scene():
    """
    TEST 6: Normal Scene
    Input: Empty/neutral indoor/outdoor image with zero detections.
    Expected: Emergency = False, risk = 0, no false alarm.
    """
    scene = analyze_scene([], image_shape=(720, 1280, 3))
    state: AeroPlanState = {
        "raw_detections": [],
        "detections": [],
        "scene_analysis": scene,
        "emergency_candidates": [],
        "weather": {"humidity_pct": 45, "wind_speed_ms": 3.0, "rainfall_mm": 0.0},
        "agent_logs": [],
    }
    out_verify = verification_agent(state)
    assert out_verify["is_true_emergency"] is False
    assert out_verify["emergency_type"] == "none"
    assert out_verify["emergency_confidence"] == 0.0


def test_label_normalization_and_categorization():
    assert normalize_label("car") == "car"
    assert normalize_label("truck") == "truck"
    assert is_benign_class("car") is True
    assert is_benign_class("person") is True
    assert is_emergency_class("fire") is True
    assert is_emergency_class("road_accident") is True
    assert is_emergency_class("flood") is True


# =========================================================================
# ADDITIONAL POLISH & RELIABILITY UNIT TESTS
# =========================================================================

def test_fire_smoke_duplicate_consolidation():
    """Verify that multiple overlapping fire contours are merged into one consolidated bbox."""
    from backend.ml.detector import consolidate_detections
    dets = [
        {"label": "fire", "confidence": 0.85, "bbox": [100, 100, 200, 200]},
        {"label": "fire", "confidence": 0.75, "bbox": [105, 102, 198, 205]},
        {"label": "fire", "confidence": 0.80, "bbox": [110, 110, 210, 210]},
        {"label": "fire", "confidence": 0.70, "bbox": [120, 115, 205, 200]},
        {"label": "fire", "confidence": 0.65, "bbox": [115, 105, 195, 208]},
        {"label": "car", "confidence": 0.90, "bbox": [400, 400, 550, 500]},
    ]
    consolidated = consolidate_detections(dets, iou_threshold=0.3, proximity_px=50.0)
    # The 5 fire boxes should consolidate into 1, plus 1 car box = 2 total
    fire_dets = [d for d in consolidated if d["label"] == "fire"]
    car_dets = [d for d in consolidated if d["label"] == "car"]
    assert len(fire_dets) == 1
    assert len(car_dets) == 1
    assert fire_dets[0]["confidence"] == 0.85


def test_collision_confidence_tiers():
    """Verify 3-tier collision logic: 0-30 Normal, 31-60 Suspicious, 61-100 Probable Collision."""
    # Case 1: Separate vehicles -> Normal Traffic (0-30)
    dets_normal = [
        {"label": "car", "confidence": 0.85, "bbox": [50, 50, 150, 150]},
        {"label": "truck", "confidence": 0.82, "bbox": [400, 400, 550, 550]},
    ]
    res_normal = analyze_scene(dets_normal, image_shape=(720, 1280, 3))
    assert res_normal["collision_tier"] == "NORMAL TRAFFIC"
    assert res_normal["collision_confidence"] <= 30
    assert not any(c["label"] == "road_accident" for c in res_normal["candidates"])

    # Case 2: Slight touching/overlap (~8% IoU) -> Suspicious Vehicle Interaction (31-60)
    # car: width=100, height=100, area=10000. truck overlaps by 20x50 = 1000 => ~6% IoU
    dets_suspicious = [
        {"label": "car", "confidence": 0.85, "bbox": [100, 100, 200, 200]},
        {"label": "truck", "confidence": 0.82, "bbox": [180, 150, 280, 250]},
    ]
    res_susp = analyze_scene(dets_suspicious, image_shape=(720, 1280, 3))
    assert res_susp["collision_tier"] in ("SUSPICIOUS VEHICLE INTERACTION", "NORMAL TRAFFIC")
    if res_susp["collision_tier"] == "SUSPICIOUS VEHICLE INTERACTION":
        assert 31 <= res_susp["collision_confidence"] <= 60
        # No emergency candidate generated below 61
        assert not any(c["label"] == "road_accident" for c in res_susp["candidates"])

    # Case 3: Significant overlap (>20% IoU) -> Probable Collision (61-100)
    dets_collision = [
        {"label": "car", "confidence": 0.88, "bbox": [200, 200, 400, 400]},
        {"label": "truck", "confidence": 0.84, "bbox": [250, 220, 450, 420]},
    ]
    res_coll = analyze_scene(dets_collision, image_shape=(720, 1280, 3))
    assert res_coll["collision_tier"] == "PROBABLE COLLISION"
    assert res_coll["collision_confidence"] >= 61
    assert any(c["label"] == "road_accident" for c in res_coll["candidates"])


def test_flood_statuses_and_uncorroborated_rejection():
    """Verify flood status tiers and strict verification rejection for dry uncorroborated flood cues."""
    # Scene analysis without flood cue
    res_none = analyze_scene([], image_shape=(720, 1280, 3))
    assert res_none["flood_status"] == "NO FLOOD EVIDENCE"

    # Scene analysis with flood cue alone
    flood_dets = [{"label": "flood", "confidence": 0.65, "bbox": [0, 400, 1280, 720]}]
    res_flood = analyze_scene(flood_dets, image_shape=(720, 1280, 3))
    assert res_flood["flood_status"] == "POSSIBLE FLOOD"

    # Verification Agent Gating: Uncorroborated flood cue (0 mm rain) must be rejected
    state_dry: AeroPlanState = {
        "raw_detections": flood_dets,
        "detections": flood_dets,
        "scene_analysis": res_flood,
        "emergency_candidates": flood_dets,
        "weather": {"humidity_pct": 30, "wind_speed_ms": 2.0, "rainfall_mm": 0.0},
        "agent_logs": [],
    }
    out_dry = verification_agent(state_dry)
    assert out_dry["is_true_emergency"] is False

    # Verification Agent Gating: Corroborated flood cue (>5 mm rain) accepted
    state_wet: AeroPlanState = {
        "raw_detections": flood_dets,
        "detections": flood_dets,
        "scene_analysis": res_flood,
        "emergency_candidates": flood_dets,
        "weather": {"humidity_pct": 95, "wind_speed_ms": 5.0, "rainfall_mm": 18.0},
        "agent_logs": [],
    }
    out_wet = verification_agent(state_wet)
    assert out_wet["is_true_emergency"] is True
    assert out_wet["emergency_type"] == "flood"


def test_weather_service_provenance_and_schema():
    """Verify weather service returns standardized schema with provenance and timestamp."""
    from backend.services.weather_service import get_weather_sync
    w = get_weather_sync(12.9716, 77.5946)
    assert "source" in w
    assert w["source"] in ("OpenWeatherMap", "Open-Meteo", "synthetic_fallback")
    assert "is_live" in w
    assert isinstance(w["is_live"], bool)
    assert "timestamp" in w
    assert "T" in w["timestamp"]  # ISO format
    assert "temperature_c" in w
    assert "humidity_pct" in w
    assert "wind_speed_ms" in w
    assert "rainfall_mm" in w
    assert "condition" in w


def test_image_quality_analysis():
    """Verify image quality analyzer produces expected metrics and flags low-quality input."""
    from backend.utils.image_utils import analyze_image_quality
    # Good quality synthetic frame
    good_frame = np.random.randint(50, 200, (720, 1280, 3), dtype=np.uint8)
    q_good = analyze_image_quality(good_frame)
    assert q_good["resolution_tier"] in ("EXCELLENT", "GOOD", "MODERATE")
    assert q_good["reliability_score"] >= 40
    assert "brightness" in q_good
    assert "sharpness" in q_good

    # Low quality tiny black frame
    low_frame = np.zeros((60, 60, 3), dtype=np.uint8)
    q_low = analyze_image_quality(low_frame)
    assert q_low["resolution_tier"] == "LOW"
    assert q_low["is_low_quality"] is True
    assert len(q_low["quality_warnings"]) > 0


def test_html_report_generator():
    """Verify HTML incident dossier generator produces valid standalone HTML."""
    from backend.utils.report_generator import generate_html_incident_report
    mock_result = {
        "emergency": {
            "incident_id": "INC-TEST-001",
            "is_true_emergency": True,
            "emergency_type": "fire",
            "confidence": 0.85,
            "severity": "high",
            "risk_score": 75.0,
            "latitude": 12.9716,
            "longitude": 77.5946,
            "reasoning": "SITUATION SUMMARY:\nVerified industrial fire.",
            "detections": [{"label": "fire", "confidence": 0.85, "bbox": [10, 10, 50, 50]}],
            "routes": [
                {
                    "route_type": "primary",
                    "algorithm": "dijkstra",
                    "destination_name": "Test Assembly",
                    "distance_m": 850,
                    "estimated_time_min": 11,
                }
            ],
        },
        "weather": {
            "source": "Open-Meteo",
            "is_live": True,
            "temperature_c": 28.5,
            "humidity_pct": 45,
            "wind_speed_ms": 6.2,
            "rainfall_mm": 0.0,
            "condition": "clear",
        },
        "agent_logs": [
            {
                "agent_name": "VisionAnalysisAgent",
                "action": "detect_objects",
                "input_summary": "1280x720 frame",
                "output_summary": "1 detection",
                "duration_ms": 42,
            }
        ],
        "reasoning_chain": [{"step": "Vision", "detail": "Detected fire"}],
    }
    html = generate_html_incident_report(mock_result)
    assert "<!DOCTYPE html>" in html
    assert "INC-TEST-001" in html
    assert "Open-Meteo" in html
    assert "AeroPlan-Agent Incident Report" in html


def test_webcam_person_and_indoor_desk_not_flood_emergency():
    """Verify that a webcam frame of a person/indoor objects is not misclassified as flood."""
    import numpy as np
    frame = np.ones((720, 1280, 3), dtype=np.uint8) * np.array([120, 150, 180], dtype=np.uint8)
    existing = [{"label": "person", "confidence": 0.90, "bbox": [300.0, 100.0, 900.0, 700.0]}]
    cues = detector._heuristic_fire_smoke_flood(frame, existing_objects=existing)
    flood_cues = [c for c in cues if c["label"] == "flood"]
    assert len(flood_cues) == 0

    scene = analyze_scene(existing + cues, image_shape=(720, 1280, 3))
    state: AeroPlanState = {
        "raw_detections": existing,
        "detections": existing,
        "scene_analysis": scene,
        "emergency_candidates": scene["candidates"],
        "weather": {"humidity_pct": 50, "wind_speed_ms": 2.0, "rainfall_mm": 0.0},
        "agent_logs": [],
    }
    out = verification_agent(state)
    assert out["is_true_emergency"] is False
    assert out["emergency_type"] == "none"
    assert any("person" in n.lower() for n in out["verification_notes"])


def test_flat_surface_not_detected_as_flood():
    """Verify that flat solid surfaces (desks, floors, walls) do not trigger flood detection."""
    import numpy as np
    desk_img = np.ones((720, 1280, 3), dtype=np.uint8) * np.array([100, 140, 175], dtype=np.uint8)
    dets = detector.detect(desk_img)
    assert not any(d["label"] == "flood" for d in dets)


def test_side_by_side_person_detections_not_merged():
    """Verify adjacent/slightly overlapping people are kept distinct and giant spanning boxes are filtered."""
    raw = [
        {"label": "person", "confidence": 0.86, "bbox": [40.0, 50.0, 340.0, 460.0]},
        {"label": "person", "confidence": 0.82, "bbox": [310.0, 55.0, 610.0, 465.0]},
        # Giant full-frame spanning box enclosing both individual people
        {"label": "person", "confidence": 0.72, "bbox": [20.0, 30.0, 625.0, 475.0]},
    ]
    out = detector.consolidate_detections(raw, image_shape=(480, 640, 3))
    people = [d for d in out if d["label"] == "person"]
    assert len(people) == 2
    assert people[0]["bbox"] == [40.0, 50.0, 340.0, 460.0]
    assert people[1]["bbox"] == [310.0, 55.0, 610.0, 465.0]


def test_verification_confirms_visual_smoke_and_fire_without_firms():
    """Clear visual fire/smoke cues confirm without orbital FIRMS hotspots while low-conf noise stays rejected."""
    smoke_state: AeroPlanState = {
        "raw_detections": [{"label": "smoke", "confidence": 0.52, "bbox": [100, 40, 420, 260]}],
        "detections": [{"label": "smoke", "confidence": 0.52, "emergency_type": "fire", "bbox": [100, 40, 420, 260]}],
        "scene_analysis": {"candidates": [{"label": "smoke", "emergency_type": "fire", "confidence": 0.52}]},
        "agent_logs": [],
    }
    smoke_out = verification_agent(smoke_state)
    assert smoke_out["is_true_emergency"] is True
    assert smoke_out["emergency_type"] == "fire"
    assert any("CONFIRMED via visual smoke evidence" in n for n in smoke_out["verification_notes"])

    fire_state: AeroPlanState = {
        "raw_detections": [{"label": "fire", "confidence": 0.42, "bbox": [120, 120, 320, 320]}],
        "detections": [{"label": "fire", "confidence": 0.42, "emergency_type": "fire", "bbox": [120, 120, 320, 320]}],
        "scene_analysis": {"candidates": [{"label": "fire", "emergency_type": "fire", "confidence": 0.42}]},
        "satellite_context": {"firms": {"available": True, "hotspot_count": 0}},
        "weather": {"humidity_pct": 48, "wind_speed_ms": 3.0, "rainfall_mm": 0.0},
        "agent_logs": [],
    }
    fire_out = verification_agent(fire_state)
    assert fire_out["is_true_emergency"] is True
    assert fire_out["emergency_type"] == "fire"


def test_fire_on_phone_screen_next_to_person_detected():
    """Verify incandescent fire displayed on a phone/screen beside a person is not suppressed."""
    import numpy as np
    frame = np.full((480, 640, 3), 40, dtype=np.uint8)
    # Paint a realistic incandescent flame block (BGR: blue=30, green=155, red=245) inside a phone screen region
    frame[140:260, 40:180] = (30, 155, 245)
    frame[170:230, 75:145] = (120, 225, 255)
    existing = [
        {"label": "person", "confidence": 0.90, "bbox": [20.0, 40.0, 580.0, 470.0]},
        {"label": "cell phone", "confidence": 0.72, "bbox": [10.0, 80.0, 220.0, 400.0]},
    ]
    cues = detector._heuristic_fire_smoke_flood(frame, existing_objects=existing)
    assert any(d["label"] == "fire" for d in cues)


def test_overexposed_phone_screen_fire_inside_person_box_detected():
    """Verify slightly desaturated bright yellow/orange flames inside a cell phone held over a person emit fire."""
    import numpy as np
    frame = np.full((360, 640, 3), 45, dtype=np.uint8)
    # Bright webcam capture of a phone flame (BGR: B=115, G=215, R=250 yellow-orange flame + core B=130, G=230, R=255)
    frame[120:220, 240:330] = (115, 215, 250)
    frame[145:195, 260:305] = (130, 230, 255)
    existing = [
        {"label": "person", "confidence": 0.90, "bbox": [120.0, 20.0, 520.0, 355.0]},
        {"label": "cell phone", "confidence": 0.65, "bbox": [210.0, 95.0, 360.0, 290.0]},
    ]
    cues = detector._heuristic_fire_smoke_flood(frame, existing_objects=existing)
    fire_cues = [d for d in cues if d["label"] == "fire"]
    assert len(fire_cues) >= 1
    fx1, fy1, fx2, fy2 = fire_cues[0]["bbox"]
    assert 230.0 <= fx1 <= 250.0 and 110.0 <= fy1 <= 130.0
    assert 320.0 <= fx2 <= 340.0 and 210.0 <= fy2 <= 230.0


def test_warm_wall_and_wood_door_not_detected_as_fire():
    """Verify warm indoor walls, wood doors, and orange clothing do not false-trigger fire."""
    import numpy as np

    warm_wall = np.full((480, 640, 3), (110, 175, 240), dtype=np.uint8)
    warm_wall[20:240, 440:630] = (95, 165, 242)
    assert not any(d["label"] == "fire" for d in detector._heuristic_fire_smoke_flood(warm_wall))

    wood_door = np.full((480, 640, 3), (85, 145, 215), dtype=np.uint8)
    wood_door[0:300, 450:640] = (65, 145, 232)
    assert not any(d["label"] == "fire" for d in detector._heuristic_fire_smoke_flood(wood_door))

    orange_shirt = np.full((480, 640, 3), (50, 140, 235), dtype=np.uint8)
    existing = [{"label": "person", "confidence": 0.9, "bbox": [120.0, 40.0, 520.0, 470.0]}]
    assert not any(
        d["label"] == "fire"
        for d in detector._heuristic_fire_smoke_flood(orange_shirt, existing_objects=existing)
    )


def test_phantom_person_sliver_hanging_clothes_and_animal_filtering(monkeypatch):
    """
    Verify:
    1) Border slivers and hanging-garment/duplicate sub-boxes beside a single person are suppressed.
    2) Non-emergency animal/indoor clutter classes (cat, dog, teddy bear, tie) are excluded from detect().
    """
    import numpy as np

    # Build a synthetic webcam frame: flat cloth in top-right (no skin/face) + realistic skin-tone patch in foreground center
    frame = np.full((480, 640, 3), (45, 45, 45), dtype=np.uint8)
    # Top-right hanging cloth strip (dark/striped gray fabric, no skin chroma)
    frame[0:220, 400:540] = (90, 92, 95)
    # Foreground person face/skin region (YCrCb skin-range BGR ~(110, 145, 195))
    frame[200:340, 230:380] = (110, 145, 195)

    class _FakeBox:
        def __init__(self, cls_id, conf, xyxy):
            import torch
            self.cls = [torch.tensor(cls_id)]
            self.conf = [torch.tensor(conf)]
            self.xyxy = [torch.tensor(xyxy, dtype=torch.float32)]

    class _FakeRes:
        def __init__(self, boxes):
            self.boxes = boxes

    class _FakeYOLO:
        names = {
            0: "person",
            2: "car",
            15: "cat",
            16: "dog",
            67: "cell phone",
            77: "teddy bear",
        }

        def predict(self, img, **kwargs):
            return [
                _FakeRes([
                    _FakeBox(0, 0.88, [160, 175, 440, 475]),   # real foreground person
                    _FakeBox(0, 0.61, [385, 2, 540, 235]),     # hanging cloth false person in upper-right corner
                    _FakeBox(0, 0.60, [618, 260, 639, 475]),   # thin border sliver
                    _FakeBox(15, 0.72, [30, 30, 120, 140]),    # cat hallucination
                    _FakeBox(16, 0.68, [20, 260, 110, 400]),   # dog hallucination
                    _FakeBox(77, 0.54, [300, 10, 500, 180]),   # teddy bear clutter
                ])
            ]

    monkeypatch.setattr(detector, "_model", _FakeYOLO())
    monkeypatch.setattr(detector, "_model_kind", "yolo_generic")
    try:
        out = detector.detect(frame)
    finally:
        detector._model = None
        detector._model_kind = None

    labels = [d["label"] for d in out]
    people = [d for d in out if d["label"] == "person"]
    assert len(people) == 1
    assert people[0]["confidence"] == 0.88
    assert "cat" not in labels
    assert "dog" not in labels
    assert "teddy bear" not in labels


def test_aerial_muddy_flood_detected_and_verified(monkeypatch):
    """
    Aerial muddy brown floodwater streaming vertically through a town (without vehicles
    and under zero local rainfall) should still be visually detected, marked as
    VERIFIED FLOOD HAZARD, and confirmed as a flood emergency.
    """
    import cv2
    import numpy as np
    import backend.ml.detector as detector
    from backend.ml.scene_understanding import analyze_scene
    from backend.agents.verification_agent import verification_agent

    # Build a 360x480 textured aerial scene: green banks/roofs flanking a wide muddy tan river channel
    frame = np.full((360, 480, 3), (52, 88, 48), dtype=np.uint8)
    # Crisp town roof accents on left/right edges
    for ry in range(40, 320, 55):
        cv2.rectangle(frame, (20, ry), (85, ry + 32), (225, 225, 228), -1)
        cv2.rectangle(frame, (395, ry + 10), (460, ry + 42), (75, 85, 165), -1)

    # Vertical muddy tan floodwater stream (BGR around (145, 185, 220) -> H~14, S~87, V~220)
    river_pts = np.array([[185, 90], [305, 90], [350, 360], [135, 360]], dtype=np.int32)
    cv2.fillPoly(frame, [river_pts], (145, 185, 220))
    # Subtle water ripples
    rng = np.random.default_rng(11)
    ripple = rng.integers(-10, 11, frame.shape, dtype=np.int16)
    river_mask = np.zeros((360, 480), dtype=np.uint8)
    cv2.fillPoly(river_mask, [river_pts], 255)
    noisy = np.clip(frame.astype(np.int16) + ripple, 0, 255).astype(np.uint8)
    frame[river_mask > 0] = noisy[river_mask > 0]

    monkeypatch.setattr(detector, "_model", None)
    monkeypatch.setattr(detector, "_model_kind", None)

    dets = detector.detect(frame)
    flood_dets = [d for d in dets if d["label"] == "flood"]
    assert len(flood_dets) >= 1
    assert max(d["confidence"] for d in flood_dets) >= 0.72

    scene = analyze_scene(dets, frame.shape)
    assert scene["flood_status"] == "VERIFIED FLOOD HAZARD"

    ver = verification_agent({
        "detections": dets,
        "weather": {"rainfall_mm": 0.0, "temperature": 27.0, "wind_speed": 4.0},
        "fire_data": {"fire_count": 0, "fires": []},
        "scene_analysis": scene,
    })
    assert ver["is_true_emergency"] is True
    assert ver["emergency_type"] == "flood"


def test_standalone_smoke_plume_detected_and_verified(monkeypatch):
    """
    Both light/noisy billowing smoke plumes and smooth dark charcoal smoke plumes
    without visible open flames must be detected as smoke and verified as emergencies.
    """
    import cv2
    import numpy as np
    import backend.ml.detector as detector
    from backend.ml.scene_understanding import analyze_scene
    from backend.agents.verification_agent import verification_agent

    monkeypatch.setattr(detector, "_model", None)
    monkeypatch.setattr(detector, "_model_kind", None)

    # 1) Light textured smoke plume rising over greenery
    light_smoke = np.full((360, 480, 3), 210, dtype=np.uint8)
    light_smoke[250:, :] = (50, 70, 50)
    cv2.circle(light_smoke, (220, 160), 95, (145, 145, 148), -1)
    cv2.circle(light_smoke, (265, 110), 80, (125, 125, 128), -1)
    rng = np.random.default_rng(7)
    light_smoke = np.clip(
        light_smoke.astype(np.int16) + rng.integers(-18, 18, light_smoke.shape, dtype=np.int16),
        0,
        255,
    ).astype(np.uint8)

    # 2) Dark billowing charcoal smoke plume without visible flame
    dark_smoke = np.full((360, 480, 3), 210, dtype=np.uint8)
    dark_smoke[280:, :] = (50, 70, 50)
    for cx, cy, r, col in [
        (210, 210, 70, (48, 48, 50)),
        (235, 165, 80, (68, 68, 70)),
        (270, 115, 75, (92, 92, 95)),
        (250, 65, 65, (125, 125, 128)),
    ]:
        cv2.circle(dark_smoke, (cx, cy), r, col, -1)
    dark_smoke = cv2.GaussianBlur(dark_smoke, (21, 21), 0)

    for frame in (light_smoke, dark_smoke):
        dets = detector.detect(frame)
        assert any(d["label"] == "smoke" for d in dets), f"Expected smoke detection, got {dets}"
        scene = analyze_scene(dets, frame.shape)
        ver = verification_agent({
            "detections": dets,
            "weather": {"rainfall_mm": 0.0, "temperature": 28.0, "wind_speed": 6.0},
            "fire_data": {"fire_count": 0, "fires": []},
            "scene_analysis": scene,
        })
        assert ver["is_true_emergency"] is True
        assert ver["emergency_type"] in ("smoke", "fire")





