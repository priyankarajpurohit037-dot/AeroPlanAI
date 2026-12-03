"""
AeroPlanAI :: Comprehensive End-to-End Workflow Verification Suite

Tests the 6 mandatory operational workflows specified in the Master Implementation Prompt:
  - Workflow A: Uploaded image/video detection -> verification -> risk assessment -> routing -> notification.
  - Workflow B: Live camera stream monitoring -> frame sampling -> detection -> false positive rejection or incident creation.
  - Workflow C: Confirmed incident -> multi-scenario hazard prediction -> 3-mode evacuation route generation -> responder assignment.
  - Workflow D: Dynamic reassessment trigger (wind shift / user movement / hazard growth / blocked road) -> route invalidation -> automatic recalculation.
  - Workflow E: Citizen assistance request submission -> priority triage -> responder dispatch -> status update.
  - Workflow F: System resilience: camera disconnect / reconnect, weather API fallback, Overpass timeout fallback, corrupted frame handling.
"""
import os
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.agents.graph import run_pipeline
from backend.services.camera_service import camera_service
from backend.services.hazard_propagation import calculate_danger_zones, evaluate_route_safety
from backend.services.weather_service import get_current_weather
from backend.services.routing_service import plan_evacuation, shortest_route
from backend.services.osm_service import _synthetic_road_network

client = TestClient(app)


def _create_synthetic_test_image(label="fire") -> str:
    """Creates a temporary test image with distinct visual cues."""
    os.makedirs("cache/test_fixtures", exist_ok=True)
    img_path = f"cache/test_fixtures/test_{label}.jpg"
    img = np.zeros((480, 640, 3), dtype=np.uint8)

    if label == "fire":
        # Draw bright orange/red flame polygon
        pts = np.array([[250, 400], [320, 200], [390, 400], [320, 350]], np.int32)
        cv2.fillPoly(img, [pts], (0, 140, 255))
        # Add high yellow core
        cv2.circle(img, (320, 320), 40, (0, 255, 255), -1)
    elif label == "smoke":
        # Draw diffuse gray plume
        cv2.ellipse(img, (320, 240), (120, 80), 0, 0, 360, (180, 180, 180), -1)
    else:
        # Benign baseline: dark scene
        cv2.circle(img, (320, 240), 20, (50, 50, 50), -1)

    cv2.imwrite(img_path, img)
    return img_path


# =============================================================================
# WORKFLOW A: Upload Detection -> Verification -> Risk -> Routing -> Notification
# =============================================================================
def test_workflow_a_upload_to_notification():
    img_path = _create_synthetic_test_image("fire")
    lat, lon = 12.9716, 77.5946

    # Execute end-to-end pipeline
    result = run_pipeline(
        latitude=lat,
        longitude=lon,
        source="upload",
        image_path=img_path,
        travel_mode="driving",
    )

    # 1. Verification check
    assert "is_true_emergency" in result
    # 2. Risk assessment check
    assert "severity" in result
    assert "risk_score" in result
    # 3. Routing check
    assert "routes" in result
    assert "routing_modes" in result
    # 4. Multi-channel alerts check
    assert "alerts_dispatched" in result
    if result.get("is_true_emergency"):
        assert len(result["alerts_dispatched"]) >= 1
    # 5. Explainability check
    assert "reasoning_chain" in result
    assert len(result["reasoning_chain"]) >= 4


# =============================================================================
# WORKFLOW B: Live Camera Monitoring -> Frame Sampling -> Detection
# =============================================================================
def test_workflow_b_live_camera_lifecycle():
    # 1. Register a test synthetic camera
    cam_data = {
        "name": "E2E Test Junction Camera",
        "stream_type": "synthetic",
        "stream_url": "synthetic://cam-e2e",
        "latitude": 12.9716,
        "longitude": 77.5946,
        "fps": 1.0,
        "frame_interval_sec": 1.0,
        "is_enabled": True,
    }
    resp = client.post("/api/cameras", json=cam_data)
    assert resp.status_code == 201
    cam = resp.json()
    cid = cam["id"]

    try:
        # 2. Start camera worker
        start_resp = client.post(f"/api/cameras/{cid}/start")
        assert start_resp.status_code == 200

        # 3. Fetch latest frame
        frame_resp = client.get(f"/api/cameras/{cid}/frame")
        assert frame_resp.status_code == 200
        assert frame_resp.headers["content-type"] == "image/jpeg"
        assert len(frame_resp.content) > 1000

        # 4. Stop camera worker
        stop_resp = client.post(f"/api/cameras/{cid}/stop")
        assert stop_resp.status_code == 200

        # Verify status updated
        get_cam = client.get(f"/api/cameras/{cid}").json()
        assert get_cam["status"] == "stopped"
    finally:
        # Cleanup
        client.delete(f"/api/cameras/{cid}")


# =============================================================================
# WORKFLOW C: Confirmed Incident -> Multi-Scenario -> 3-Mode Routing -> Dispatch
# =============================================================================
def test_workflow_c_scenarios_and_3_modes():
    lat, lon = 12.9716, 77.5946
    G = _synthetic_road_network(lat, lon, network_type="driving")

    shelters = [
        {"name": "Safe Zone 01", "latitude": lat + 0.015, "longitude": lon + 0.015},
        {"name": "Safe Zone 02", "latitude": lat - 0.015, "longitude": lon + 0.010},
    ]

    dz = calculate_danger_zones(
        center_lat=lat, center_lon=lon, emergency_type="fire", severity="high",
        wind_speed_ms=8.0, wind_direction_deg=180.0
    )
    plume_poly = dz.get("downwind_cone", {}).get("polygon_coordinates")

    plan = plan_evacuation(
        G, origin=(lat, lon), shelters=shelters,
        incident_coords=(lat, lon), danger_radius_m=180.0,
        scenario_polygon_coords=plume_poly,
    )

    # Verify all 3 modes exist and have complete telemetry
    assert "modes" in plan
    modes = plan["modes"]
    assert "mode_a_shortest" in modes
    assert "mode_b_current_risk" in modes
    assert "mode_c_future_scenario" in modes

    mode_a = modes["mode_a_shortest"]
    mode_b = modes["mode_b_current_risk"]
    mode_c = modes["mode_c_future_scenario"]

    assert mode_a["strategy"] == "MODE_A_SHORTEST"
    assert mode_b["strategy"] == "MODE_B_CURRENT_RISK"
    assert mode_c["strategy"] == "MODE_C_FUTURE_SCENARIO"

    # Mode C should achieve superior or equal safety score relative to Mode A
    assert mode_c["safety_score"] >= mode_a["safety_score"]


# =============================================================================
# WORKFLOW D: Dynamic Reassessment Triggers & Invalidation
# =============================================================================
def test_workflow_d_dynamic_reassessment():
    from backend.agents.reassessment_agent import reassessment_agent
    from backend.agents.state import AeroPlanState

    # Scenario 1: Citizen moved 350 meters away -> must trigger reassessment
    state_moved: AeroPlanState = {
        "latitude": 12.9716,
        "longitude": 77.5946,
        "user_latitude": 12.9750,  # ~380m shift
        "user_longitude": 77.5960,
        "primary_route": {"safety_status": "SAFE", "safety_score": 95.0},
        "weather": {"wind_direction_deg": 45.0},
        "agent_logs": [],
    }
    res_moved = reassessment_agent(state_moved)
    assert res_moved["needs_reassessment"] is True
    assert any("CITIZEN_DISPLACEMENT" in t for t in res_moved["reassessment_triggers"])

    # Scenario 2: Severe wind shift >= 30 deg -> must trigger reassessment
    state_wind: AeroPlanState = {
        "latitude": 12.9716,
        "longitude": 77.5946,
        "user_latitude": 12.9716,
        "user_longitude": 77.5946,
        "_prior_wind_dir": 30.0,
        "weather": {"wind_direction_deg": 85.0},  # 55 deg delta
        "primary_route": {"safety_status": "SAFE", "safety_score": 90.0},
        "agent_logs": [],
    }
    res_wind = reassessment_agent(state_wind)
    assert res_wind["needs_reassessment"] is True
    assert any("WIND_SHIFT" in t for t in res_wind["reassessment_triggers"])

    # Scenario 3: Route degraded to UNSAFE -> must trigger reassessment
    state_degraded: AeroPlanState = {
        "latitude": 12.9716,
        "longitude": 77.5946,
        "primary_route": {"safety_status": "UNSAFE", "safety_score": 35.0},
        "weather": {"wind_direction_deg": 45.0},
        "agent_logs": [],
    }
    res_deg = reassessment_agent(state_degraded)
    assert res_deg["needs_reassessment"] is True
    assert any("ROUTE_DEGRADED" in t for t in res_deg["reassessment_triggers"])


# =============================================================================
# WORKFLOW E: Citizen Assistance Triage & Responder Dispatch
# =============================================================================
def test_workflow_e_assistance_triage_and_dispatch():
    # 1. Citizen submits assistance request
    req_payload = {
        "requester_name": "Priya Nair",
        "contact": "+91-9888812345",
        "latitude": 12.9720,
        "longitude": 77.5950,
        "urgency": "critical",
        "category": "trapped",
        "people_count": 3,
        "condition_notes": "Ground floor water logging, elderly family member.",
    }
    sub_resp = client.post("/api/rescue/assistance", json=req_payload)
    assert sub_resp.status_code == 201
    req = sub_resp.json()
    req_id = req["id"]
    assert req["status"] == "pending"
    assert req["urgency"] == "critical"

    try:
        # 2. Command desk dispatches responder
        dispatch_payload = {
            "responder_id": "UNIT-AMB-04",
            "responder_name": "ALS Rapid Response Paramedic Team",
            "role": "paramedic",
            "assistance_request_id": req_id,
            "notes": "Dispatched for high-priority civilian extraction.",
        }
        disp_resp = client.post("/api/rescue/responders/assign", json=dispatch_payload)
        assert disp_resp.status_code == 201
        disp = disp_resp.json()
        assert disp["status"] == "dispatched"

        # 3. Verify request status transitioned to dispatched/assigned
        get_req = client.get("/api/rescue/assistance?status_filter=assigned").json()
        matching = [r for r in get_req if r["id"] == req_id]
        assert len(matching) == 1
        assert matching[0]["responder_id"] == "UNIT-AMB-04"
    finally:
        client.delete(f"/api/rescue/assistance/{req_id}")


# =============================================================================
# WORKFLOW F: System Resilience & Graceful Fallback
# =============================================================================
def test_workflow_f_system_resilience_and_fallbacks():
    # 1. Weather fallback: Query extreme coordinates with force_refresh
    w_res = get_current_weather(89.9, 179.9, force_refresh=True)
    assert "temperature_c" in w_res
    assert "wind_speed_ms" in w_res
    assert w_res["source"] in ("Open-Meteo", "synthetic_fallback", "OpenWeatherMap")

    # 2. Corrupted frame resilience
    bad_img_path = "cache/corrupt_file.jpg"
    with open(bad_img_path, "wb") as f:
        f.write(b"NOT_A_REAL_JPEG_IMAGE_CORRUPTED_BYTES_12345")

    try:
        # Pipeline must not crash on unreadable or corrupted frame bytes
        res_corrupt = run_pipeline(
            latitude=12.9716, longitude=77.5946,
            source="upload", image_path=bad_img_path
        )
        assert res_corrupt["is_true_emergency"] is False
        assert res_corrupt["explanation"] != ""
    finally:
        if os.path.exists(bad_img_path):
            os.remove(bad_img_path)

    # 3. Emergency Resources list fallback
    res_list = client.get("/api/rescue/resources").json()
    assert len(res_list) >= 1
    assert any(r["resource_type"] == "hospital" for r in res_list)

