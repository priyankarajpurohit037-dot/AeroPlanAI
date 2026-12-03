"""
AeroPlan-Agent :: Real-Time Disaster Intelligence & Geospatial Routing Tests
Tests for weather TTL caching, hazard propagation, multi-modal routing,
danger zone avoidance, Google Maps URL generation, community reporting,
dynamic route recalculation, and system health telemetry.
"""
import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.services.weather_service import get_weather_sync, _weather_cache
from backend.services.hazard_propagation import calculate_danger_zones, evaluate_route_safety
from backend.services.routing_service import (
    generate_routes,
    generate_google_maps_url,
    calculate_route_synthetic,
)

client = TestClient(app)


def test_weather_ttl_caching_and_freshness():
    """Test that weather fetching caches data within 60s TTL and records age."""
    lat, lon = 12.9716, 77.5946
    
    # First call
    w1 = get_weather_sync(lat, lon)
    assert "temperature_c" in w1
    assert "wind_speed_ms" in w1
    assert "wind_direction_deg" in w1
    assert "wind_cardinal" in w1
    assert w1["status"] in ("LIVE", "FALLBACK", "CACHED")
    assert "data_age_seconds" in w1

    # Second call for the same coordinates should hit the cache
    w2 = get_weather_sync(lat, lon)
    assert w2["status"] in ("CACHED", "LIVE")
    assert w2["data_age_seconds"] >= 0.0
    assert w2["temperature_c"] == w1["temperature_c"]


def test_hazard_propagation_danger_zones_and_cone():
    """Test 3-tier concentric danger zones and downwind plume cone calculation."""
    lat, lon = 12.9716, 77.5946
    wind_dir = 45.0  # Wind blowing from NE (45 deg) -> blows towards SW (225 deg)
    
    dz = calculate_danger_zones(
        center_lat=lat,
        center_lon=lon,
        emergency_type="fire",
        severity="critical",
        danger_radius_m=120.0,
        wind_direction_deg=wind_dir,
    )

    # Validate 3 concentric zones
    assert dz["immediate_danger_radius_m"] >= 120.0
    assert dz["high_risk_radius_m"] > dz["immediate_danger_radius_m"]
    assert dz["caution_radius_m"] > dz["high_risk_radius_m"]

    # Validate downwind smoke cone
    assert dz["downwind_bearing_deg"] == pytest.approx(225.0, abs=1.0)
    assert dz["downwind_cone"] is not None
    cone_coords = dz["downwind_cone"]["coordinates"]
    assert len(cone_coords) >= 4  # Polygon: apex -> right -> left -> apex

    # Route safety evaluation
    safe_path = [[lat + 0.05, lon + 0.05], [lat + 0.06, lon + 0.06]]
    score_safe, reason_safe = evaluate_route_safety(safe_path, dz)
    assert score_safe >= 90.0

    danger_path = [[lat, lon], [lat + 0.0005, lon + 0.0005]]
    score_danger, reason_danger = evaluate_route_safety(danger_path, dz)
    assert score_danger < 50.0
    assert "Immediate Danger Zone" in reason_danger


def test_multi_route_generation_and_modes():
    """Test generation of 3 distinct routes (Primary, Alt 1, Alt 2) for driving and walking."""
    start_lat, start_lon = 12.9716, 77.5946
    end_lat, end_lon = 12.9800, 77.6000

    # Driving routes
    routes_drive = generate_routes(
        start_lat, start_lon, end_lat, end_lon,
        destination_name="Central Safe Shelter",
        travel_mode="driving",
    )
    assert len(routes_drive) == 3
    assert routes_drive[0].route_type == "primary"
    assert routes_drive[1].route_type == "alternative_1"
    assert routes_drive[2].route_type == "alternative_2"
    assert routes_drive[0].travel_mode == "driving"
    assert routes_drive[0].safety_score > 0.0
    assert "google.com/maps/dir" in routes_drive[0].google_maps_url

    # Walking routes
    routes_walk = generate_routes(
        start_lat, start_lon, end_lat, end_lon,
        destination_name="Central Safe Shelter",
        travel_mode="walking",
    )
    assert len(routes_walk) == 3
    assert routes_walk[0].travel_mode == "walking"
    # Walking travel time should be longer than driving time for equivalent distance
    assert routes_walk[0].estimated_time_min > routes_drive[0].estimated_time_min


def test_google_maps_url_generation():
    """Test external navigation link generation with coordinates and travel modes."""
    url_drive = generate_google_maps_url(12.9716, 77.5946, 12.9800, 77.6000, "driving")
    assert "google.com/maps/dir" in url_drive
    assert "12.9716" in url_drive
    assert "77.5946" in url_drive
    assert "travelmode=driving" in url_drive

    url_walk = generate_google_maps_url(12.9716, 77.5946, 12.9800, 77.6000, "walking")
    assert "travelmode=walking" in url_walk


def test_community_report_submission_unverified():
    """Test citizen incident reporting endpoint with UNVERIFIED label."""
    payload = {
        "emergency_type": "smoke",
        "description": "Thick black smoke rising near electrical substation",
        "latitude": 12.9750,
        "longitude": 77.5980,
        "reported_by": "Citizen Volunteer #42",
        "severity": "high",
    }
    resp = client.post("/api/emergency/community-report", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["emergency_type"] == "smoke"
    assert data["verification_status"] == "UNVERIFIED"
    assert data["id"] is not None

    # Retrieve community reports list
    get_resp = client.get("/api/emergency/community-reports")
    assert get_resp.status_code == 200
    reports = get_resp.json()
    assert any(r["id"] == data["id"] for r in reports)


def test_recalculate_route_api():
    """Test dynamic route recalculation endpoint avoiding danger zones."""
    payload = {
        "user_latitude": 12.9750,
        "user_longitude": 77.5980,
        "incident_latitude": 12.9716,
        "incident_longitude": 77.5946,
        "travel_mode": "walking",
        "danger_zones": {
            "immediate_danger_radius_m": 150.0,
            "high_risk_radius_m": 300.0,
            "caution_radius_m": 600.0,
        },
    }
    resp = client.post("/api/emergency/recalculate-route", json=payload)
    assert resp.status_code == 200
    res = resp.json()
    assert res["primary_route"] is not None
    assert len(res["alternative_routes"]) >= 1
    assert len(res["routes"]) >= 2
    assert res["primary_route"]["travel_mode"] == "walking"
    assert "google_maps_url" in res["primary_route"]


def test_system_health_endpoint():
    """Test subsystem telemetry health endpoint including live weather and satellite services."""
    resp = client.get("/api/system-health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ("healthy", "degraded")
    subsystems = data.get("subsystems", {})
    assert "backend_api" in subsystems
    assert "database" in subsystems
    assert "vision_engine" in subsystems or "vision_yolo" in subsystems
    assert "weather_service" in subsystems
    assert "satellite_service" in subsystems
    assert "routing_engine" in subsystems
    assert subsystems["backend_api"]["status"] in ("healthy", "operational")
    assert subsystems["weather_service"]["status"] in ("operational", "fallback")
    assert subsystems["satellite_service"]["status"] in ("operational", "not_configured", "unavailable", "degraded", "standby")


def test_api_keys_never_leaked_in_services_or_logs():
    """Verifies that API keys and secrets are cleanly masked and never leaked."""
    from backend.services.weather_service import mask_secret as weather_mask, get_weather_service_status
    from backend.services.satellite_service import mask_secret as sat_mask, get_satellite_service_status
    from backend.core.config import get_settings

    cfg = get_settings()
    sample_text_with_keys = (
        f"Request failed: https://firms.modaps.eosdis.nasa.gov/api/area/csv/{cfg.NASA_FIRMS_API_KEY}/VIIRS_SNPP_NRT/1 "
        f"and https://api.openweathermap.org/data/2.5/weather?appid={cfg.OPENWEATHER_API_KEY}"
    )

    masked_sat = sat_mask(sample_text_with_keys)
    masked_wtr = weather_mask(sample_text_with_keys)

    # Neither secret should be present in the masked text if configured
    if cfg.NASA_FIRMS_API_KEY and len(cfg.NASA_FIRMS_API_KEY) >= 6:
        assert cfg.NASA_FIRMS_API_KEY not in masked_sat
        assert cfg.NASA_FIRMS_API_KEY not in masked_wtr
    if cfg.OPENWEATHER_API_KEY and len(cfg.OPENWEATHER_API_KEY) >= 6:
        assert cfg.OPENWEATHER_API_KEY not in masked_sat
        assert cfg.OPENWEATHER_API_KEY not in masked_wtr

    # Health status payloads must never contain the raw secret keys
    w_status = get_weather_service_status()
    s_status = get_satellite_service_status()
    w_str = str(w_status)
    s_str = str(s_status)
    if cfg.NASA_FIRMS_API_KEY and len(cfg.NASA_FIRMS_API_KEY) >= 6:
        assert cfg.NASA_FIRMS_API_KEY not in w_str
        assert cfg.NASA_FIRMS_API_KEY not in s_str
    if cfg.OPENWEATHER_API_KEY and len(cfg.OPENWEATHER_API_KEY) >= 6:
        assert cfg.OPENWEATHER_API_KEY not in w_str
        assert cfg.OPENWEATHER_API_KEY not in s_str


def test_satellite_and_weather_flow_into_risk_assessment():
    """Verifies that weather wind speed and NASA FIRMS active hotspots amplify risk score."""
    from backend.agents.risk_agent import risk_agent

    # Baseline fire state
    base_state = {
        "is_true_emergency": True,
        "emergency_type": "fire",
        "emergency_confidence": 0.8,
        "detections": [{"label": "fire", "affected_area_m2": 500.0}],
        "weather": {"wind_speed_ms": 2.0, "rainfall_mm": 0.0},
        "satellite_context": {"firms": {"hotspot_count": 0}},
    }
    base_evaluated = risk_agent(dict(base_state))
    base_score = base_evaluated["risk_score"]

    # State with high wind and satellite hotspot corroboration
    amplified_state = {
        "is_true_emergency": True,
        "emergency_type": "fire",
        "emergency_confidence": 0.8,
        "detections": [{"label": "fire", "affected_area_m2": 500.0}],
        "weather": {"wind_speed_ms": 14.0, "rainfall_mm": 0.0},
        "satellite_context": {
            "firms": {"hotspot_count": 5, "available": True},
            "spread_analysis": {"spread_detected": True, "growth_rate_pct": 25.0},
        },
    }
    amp_evaluated = risk_agent(dict(amplified_state))
    amp_score = amp_evaluated["risk_score"]

    assert amp_score > base_score
    assert amp_evaluated["severity"] in ("high", "critical")


def test_real_browser_geolocation_capture_and_telemetry():
    """Verifies that real browser geolocation coordinates and metadata are correctly captured and queried."""
    sample_payload = {
        "latitude": 12.97554,
        "longitude": 77.59682,
        "accuracy_m": 14.5,
        "location_source": "navigator.geolocation.getCurrentPosition",
        "captured_at": "2026-11-23T18:00:00Z",
    }
    post_resp = client.post("/api/emergency/capture-geolocation", json=sample_payload)
    assert post_resp.status_code == 200
    pdata = post_resp.json()
    assert pdata["status"] == "success"
    assert pdata["latitude"] == 12.97554
    assert pdata["longitude"] == 77.59682
    assert pdata["accuracy_m"] == 14.5
    assert pdata["location_source"] == "navigator.geolocation.getCurrentPosition"

    get_resp = client.get("/api/emergency/latest-geolocation")
    assert get_resp.status_code == 200
    gdata = get_resp.json()
    assert gdata["status"] == "captured"
    assert gdata["latitude"] == 12.97554
    assert gdata["longitude"] == 77.59682


def test_satellite_multi_temporal_change_and_spread_detection():
    """Verifies multi-temporal satellite overpass comparison, centroid displacement, and spread rate estimation."""
    from backend.services.satellite_service import compare_observations_and_estimate_spread

    prev_pass = {
        "timestamp": "2026-11-23T06:00:00Z",
        "latitude": 12.9716,
        "longitude": 77.5946,
        "hotspot_count": 4,
    }
    cur_pass = {
        "timestamp": "2026-11-23T18:00:00Z",
        "latitude": 12.9756,
        "longitude": 77.5986,
        "hotspot_count": 8,
    }

    result = compare_observations_and_estimate_spread(cur_pass, prev_pass)
    assert result["spread_detected"] is True
    assert result["growth_rate_pct"] == 100.0
    assert result["displacement_m"] > 0
    assert "SATELLITE_PERIODIC_PASS" in result["provenance"]
    assert result["confidence"] > 0.7


def test_dynamic_reassessment_satellite_spread_and_route_history():
    """Verifies that rapid satellite hazard spread triggers route reassessment and preserves route history."""
    from backend.agents.reassessment_agent import reassessment_agent

    mock_state = {
        "latitude": 12.9716,
        "longitude": 77.5946,
        "primary_route": {
            "route_type": "primary",
            "distance_m": 1200,
            "estimated_time_min": 4.5,
            "safety_status": "SAFE",
            "destination_name": "Relief Shelter Alpha",
        },
        "satellite_spread": {
            "spread_detected": True,
            "growth_rate_pct": 35.0,
            "spread_rate_m_min": 2.2,
        },
    }

    out_state = reassessment_agent(mock_state)
    assert out_state["needs_reassessment"] is True
    assert any("SATELLITE_HAZARD_SPREAD" in t for t in out_state["reassessment_triggers"])
    assert len(out_state.get("route_history", [])) == 1
    archived = out_state["route_history"][0]
    assert archived["route_summary"]["destination"] == "Relief Shelter Alpha"
    assert "SATELLITE_HAZARD_SPREAD" in archived["trigger_reasons"][0]


def test_sos_deduplication_prevents_duplicate_rows():
    """Verifies SOS submissions within 10 minutes deduplicate by reporter+phone or description+50m."""
    import uuid
    unique_name = f"Dedup Citizen {uuid.uuid4().hex[:6]}"
    unique_notes = f"Smoke inhalation near gate {uuid.uuid4().hex[:6]}"
    payload = {
        "requester_name": unique_name,
        "contact": "+919900011223",
        "latitude": 12.9718,
        "longitude": 77.5948,
        "urgency": "critical",
        "category": "medical",
        "people_count": 2,
        "condition_notes": unique_notes,
    }
    r1 = client.post("/api/rescue/assistance", json=payload)
    assert r1.status_code == 201
    d1 = r1.json()
    try:
        assert d1["deduplicated"] is False
        assert d1["notification_delivery"]["sms"]["status"] in ("NOT_CONFIGURED", "SENT", "FAILED")

        # Duplicate by same reporter + phone
        r2 = client.post("/api/rescue/assistance", json=payload)
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["deduplicated"] is True
        assert d2["id"] == d1["id"]

        # Duplicate by same description + coordinates within 50m (even with slightly different name/phone)
        payload_nearby = dict(payload)
        payload_nearby["requester_name"] = f"{unique_name} Alt"
        payload_nearby["contact"] = "+919900099999"
        payload_nearby["latitude"] = 12.9719
        payload_nearby["longitude"] = 77.5949
        r3 = client.post("/api/rescue/assistance", json=payload_nearby)
        assert r3.status_code == 200
        d3 = r3.json()
        assert d3["deduplicated"] is True
        assert d3["id"] == d1["id"]

        listing = client.get("/api/rescue/assistance").json()
        matches = [row for row in listing if row["id"] == d1["id"]]
        assert len(matches) == 1
    finally:
        client.delete(f"/api/rescue/assistance/{d1['id']}")


def test_twilio_alert_not_configured_and_mocked_dispatch(monkeypatch):
    """Verifies honest NOT_CONFIGURED, SENT, and sanitized FAILED statuses for Twilio SMS & Voice."""
    from unittest.mock import MagicMock
    from backend.services.alert_service import dispatch_twilio_alert

    # 1. Unconfigured environment must never fake a sent SMS/call
    for key in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER", "SOS_ALERT_PHONE_NUMBER"):
        monkeypatch.delenv(key, raising=False)
    unconf = dispatch_twilio_alert(
        target_phone=None,
        summary="Test fire alert",
        latitude=12.9716,
        longitude=77.5946,
    )
    assert unconf["configured"] is False
    assert unconf["sms"]["status"] == "NOT_CONFIGURED"
    assert unconf["voice_call"]["status"] == "NOT_CONFIGURED"

    # 2. Configured environment with successful Twilio REST responses
    fake_sid = "AC_MOCK_ACCOUNT_SID_TEST_00000000"
    fake_token = "super_secret_twilio_token_9876"
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", fake_sid)
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", fake_token)
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15005550006")
    monkeypatch.setenv("SOS_ALERT_PHONE_NUMBER", "+919876543210")

    calls = []

    def fake_post_ok(url, auth=None, data=None, timeout=8):
        calls.append((url, data))
        resp = MagicMock()
        resp.status_code = 201
        resp.json.return_value = {"sid": "SM_MOCK_123"}
        return resp

    monkeypatch.setattr("backend.services.alert_service.requests.post", fake_post_ok)
    sent = dispatch_twilio_alert(
        target_phone=None,
        summary="CRITICAL SOS from Test",
        latitude=12.9716,
        longitude=77.5946,
    )
    assert sent["configured"] is True
    assert sent["sms"]["status"] == "SENT"
    assert sent["voice_call"]["status"] == "SENT"
    assert len(calls) == 2
    assert "google.com/maps?q=12.97160,77.59460" in calls[0][1]["Body"]
    assert "<Response><Say" in calls[1][1]["Twiml"]

    # 3. Failure response must sanitize secrets and report FAILED
    def fake_post_fail(url, auth=None, data=None, timeout=8):
        raise RuntimeError(f"Auth error for {fake_sid} with token {fake_token}")

    monkeypatch.setattr("backend.services.alert_service.requests.post", fake_post_fail)
    failed = dispatch_twilio_alert(
        target_phone="+919876543210",
        summary="CRITICAL SOS from Test",
        latitude=12.9716,
        longitude=77.5946,
    )
    assert failed["sms"]["status"] == "FAILED"
    assert failed["voice_call"]["status"] == "FAILED"
    assert fake_sid not in (failed["sms"]["error_reason"] or "")
    assert fake_token not in (failed["sms"]["error_reason"] or "")


def test_commander_gate_enforced_for_external_alert_dispatch():
    """Verifies responder external SMS/Voice dispatch rejects unapproved requests with 403."""
    r_denied = client.post(
        "/api/rescue/alerts/dispatch",
        json={
            "commander_approved": False,
            "summary": "Unauthorized alert test",
            "latitude": 12.9716,
            "longitude": 77.5946,
        },
    )
    assert r_denied.status_code == 403

    r_ok = client.post(
        "/api/rescue/alerts/dispatch",
        json={
            "commander_approved": True,
            "summary": "Authorized alert test",
            "latitude": 12.9716,
            "longitude": 77.5946,
        },
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["delivery"]["sms"]["status"] in ("NOT_CONFIGURED", "SENT", "FAILED")


def test_dynamic_location_safe_zones_and_plume_differentiation(monkeypatch):
    """Safe destinations and 3-mode hazard exposures adapt to active coordinates without Bengaluru hardcoding."""
    from backend.services import osm_service, routing_service
    from backend.services.hazard_propagation import calculate_danger_zones, haversine_distance_m

    # Force offline Overpass failure to verify location-relative safe destinations around Mumbai (19.0760, 72.8777)
    osm_service._safe_zones_cache.clear()
    monkeypatch.setattr(
        "backend.services.osm_service.ox.features_from_point",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("offline test")),
    )

    origin_lat, origin_lon = 19.0760, 72.8777
    shelters = osm_service.identify_safe_zones(origin_lat, origin_lon)
    assert len(shelters) >= 3
    for s in shelters:
        assert "Kanteerava" not in s["name"]
        assert "Cubbon" not in s["name"]
        assert "Bowring" not in s["name"]
        dist_m = haversine_distance_m(origin_lat, origin_lon, s["latitude"], s["longitude"])
        assert 400.0 <= dist_m <= 4500.0

    dz = calculate_danger_zones(
        incident_lat=origin_lat,
        incident_lon=origin_lon,
        emergency_type="fire",
        severity="high",
        wind_direction_deg=45.0,
        wind_speed_ms=6.0,
    )
    G = osm_service._synthetic_road_network(origin_lat, origin_lon, network_type="drive")
    plan = routing_service.plan_evacuation(
        G,
        origin=(origin_lat, origin_lon),
        shelters=shelters,
        travel_mode="driving",
        incident_coords=(origin_lat, origin_lon),
        danger_radius_m=dz["immediate_danger_radius_m"],
        danger_zones=dz,
    )
    mode_c = plan["modes"]["mode_c_future_scenario"]
    mode_a = plan["modes"]["mode_a_shortest"]
    assert mode_c["hazard_exposure_pct"] is not None
    assert mode_a["hazard_exposure_pct"] is not None
    assert mode_c["downwind_plume_intersect"] is False
    assert mode_c["hazard_exposure_pct"] <= mode_a["hazard_exposure_pct"]


def test_default_emergency_dial_number_is_plus919110816100(monkeypatch):
    """Default emergency SOS/alert phone routes to +919110816100 unless explicitly overridden."""
    from backend.services.alert_service import get_emergency_dial_number, dispatch_twilio_alert

    monkeypatch.delenv("SOS_ALERT_PHONE_NUMBER", raising=False)
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    assert get_emergency_dial_number() == "+919110816100"
    assert get_emergency_dial_number("+919999999999") == "+919999999999"

    # Even when Twilio credentials are missing, target_phone (+919110816100) is marked configured separately
    unconf = dispatch_twilio_alert(target_phone=None, summary="Fire check", latitude=12.9716, longitude=77.5946)
    assert unconf["target_phone"] == "+919110816100"
    assert unconf["target_phone_configured"] is True
    assert unconf["configured"] is False
    assert unconf["sms"]["status"] == "NOT_CONFIGURED"

    cfg_res = client.get("/api/rescue/alert-config")
    assert cfg_res.status_code == 200
    assert cfg_res.json()["default_alert_phone_configured"] is True
    assert cfg_res.json()["emergency_dial_number"] == "+919110816100"


def test_live_camera_detect_frame_auto_escalates_with_cooldown(monkeypatch):
    """Live camera fire detection auto-escalates SOS to +919110816100, honors overrides, and guards against frame spam."""
    from unittest.mock import MagicMock
    import cv2
    import numpy as np
    from backend.api import routes_emergency
    from backend.services import osm_service

    routes_emergency._live_camera_escalation_cache.clear()
    monkeypatch.delenv("SOS_ALERT_PHONE_NUMBER", raising=False)
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC_MOCK_ACCOUNT_SID_TEST_00000000")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "fake_token_secret")
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15005550006")

    # Stub vision detection + synthetic graph so test is fast & offline-deterministic
    monkeypatch.setattr(
        "backend.ml.detector.detect",
        lambda frame: [
            {"label": "fire", "confidence": 0.91, "bbox": [40.0, 30.0, 220.0, 200.0]},
            {"label": "person", "confidence": 0.85, "bbox": [250.0, 40.0, 340.0, 260.0]},
        ],
    )
    monkeypatch.setattr(
        "backend.services.osm_service.ox.features_from_point",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("offline test")),
    )
    monkeypatch.setattr(
        "backend.services.osm_service.get_road_network",
        lambda lat, lon, network_type="driving": osm_service._synthetic_road_network(lat, lon, network_type="drive"),
    )

    twilio_calls = []

    def fake_twilio_post(url, auth=None, data=None, timeout=8):
        twilio_calls.append(data)
        resp = MagicMock()
        resp.status_code = 201
        resp.json.return_value = {"sid": "SM_CAM_TEST"}
        return resp

    monkeypatch.setattr("backend.services.alert_service.requests.post", fake_twilio_post)

    img = np.zeros((280, 380, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    img_bytes = buf.tobytes()

    # 1. First fire frame auto-escalates immediately to +919110816100
    r1 = client.post(
        "/api/emergency/detect-frame",
        files={"file": ("cam.jpg", img_bytes, "image/jpeg")},
        data={"latitude": "12.9716", "longitude": "77.5946", "auto_escalate": "true"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert "fire" in d1["hazard_cues"]
    assert d1["person_count"] == 1
    assert d1["auto_escalation"] is not None
    assert d1["auto_escalation"]["triggered"] is True
    assert d1["auto_escalation"]["cooldown_active"] is False
    assert d1["auto_escalation"]["verification_status"] == "CONFIRMED"
    assert any(l.get("agent_name") == "VerificationAgent" for l in d1["auto_escalation"].get("agent_logs", []))
    assert d1["auto_escalation"]["assigned_unit"] is not None
    assert d1["auto_escalation"]["assigned_unit"]["status"] == "dispatched"
    assert d1["auto_escalation"]["target_phone"] == "+919110816100"
    assert d1["auto_escalation"]["notification_delivery"]["sms"]["status"] == "SENT"
    assert d1["auto_escalation"]["notification_delivery"]["voice_call"]["status"] == "SENT"
    assert len(twilio_calls) == 2

    # 2. Immediate second frame in same sector is suppressed by cooldown guard (no duplicate Twilio calls)
    r2 = client.post(
        "/api/emergency/detect-frame",
        files={"file": ("cam.jpg", img_bytes, "image/jpeg")},
        data={"latitude": "12.9716", "longitude": "77.5946", "auto_escalate": "true"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["auto_escalation"]["triggered"] is False
    assert d2["auto_escalation"]["cooldown_active"] is True
    assert len(twilio_calls) == 2

    # 3. Explicit alert_phone override routes to that target
    r3 = client.post(
        "/api/emergency/detect-frame",
        files={"file": ("cam.jpg", img_bytes, "image/jpeg")},
        data={
            "latitude": "12.9716",
            "longitude": "77.5946",
            "auto_escalate": "true",
            "alert_phone": "+919876543210",
        },
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["auto_escalation"]["triggered"] is True
    assert d3["auto_escalation"]["target_phone"] == "+919876543210"
    assert len(twilio_calls) == 4

    # 4. Separate Command Desk page can fetch the latest verified active emergency
    latest_res = client.get("/api/emergency/latest-active")
    assert latest_res.status_code == 200
    latest_body = latest_res.json()
    assert latest_body is not None
    assert latest_body["emergency"]["is_true_emergency"] is True
    assert latest_body["emergency"]["incident_id"] == d3["auto_escalation"]["incident_id"]


def test_hazard_report_and_trapped_no_exit_immediate_sos_and_survival_guidance(monkeypatch):
    """
    Submitting a hazard report or trapped_no_exit run immediately triggers SOS + alert toward +919110816100,
    surfaces indoor survival steps when trapped, and preserves honest verification_status context.
    """
    from unittest.mock import MagicMock
    from backend.api import routes_emergency

    routes_emergency._live_camera_escalation_cache.clear()
    monkeypatch.delenv("SOS_ALERT_PHONE_NUMBER", raising=False)
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC_MOCK_ACCOUNT_SID_TEST_00000000")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "fake_token_secret")
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15005550006")

    calls = []

    def fake_twilio_post(url, auth=None, data=None, timeout=8):
        calls.append(data)
        resp = MagicMock()
        resp.status_code = 201
        resp.json.return_value = {"sid": "SM_TRAPPED_TEST"}
        return resp

    monkeypatch.setattr("backend.services.alert_service.requests.post", fake_twilio_post)

    # 1. Citizen hazard community report triggers immediate SOS while remaining UNVERIFIED
    rep = client.post(
        "/api/emergency/community-report",
        json={
            "emergency_type": "fire",
            "description": "Heavy smoke and flames blocking hallway exit",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "trapped_no_exit": True,
        },
    )
    assert rep.status_code == 201
    rep_body = rep.json()
    assert rep_body["verification_status"] == "UNVERIFIED"
    assert rep_body["trapped_no_exit"] is True
    assert rep_body["emergency_dial_number"] == "+919110816100"
    assert rep_body["auto_sos"]["triggered"] is True
    assert rep_body["notification_delivery"]["sms"]["status"] == "SENT"
    assert len(calls) == 2

    # 2. Full /run with trapped_no_exit returns survival_guidance, auto_sos, and Verification status
    routes_emergency._live_camera_escalation_cache.clear()
    run_res = client.post(
        "/api/emergency/run",
        json={
            "latitude": 12.9716,
            "longitude": 77.5946,
            "source": "demo_fire",
            "trapped_no_exit": True,
        },
    )
    assert run_res.status_code == 200
    run_body = run_res.json()
    assert run_body["trapped_no_exit"] is True
    assert len(run_body["survival_guidance"]) >= 4
    assert run_body["verification_status"] in ("CONFIRMED", "UNCONFIRMED", "REJECTED")
    assert run_body["auto_sos"] is not None
    assert run_body["auto_sos"]["target_phone"] == "+919110816100"
    assert run_body["auto_sos"]["notification_delivery"]["sms"]["status"] == "SENT"


def test_detect_frame_surfaces_all_objects_without_false_escalation(monkeypatch):
    """Live frame detection surfaces people, vehicles, and general objects while only escalating real hazards."""
    import cv2
    import numpy as np
    from backend.api import routes_emergency

    routes_emergency._live_camera_escalation_cache.clear()
    monkeypatch.setattr(
        "backend.ml.detector.detect",
        lambda frame: [
            {"label": "person", "confidence": 0.92, "bbox": [30.0, 20.0, 120.0, 210.0]},
            {"label": "car", "confidence": 0.88, "bbox": [140.0, 80.0, 280.0, 200.0]},
            {"label": "cell phone", "confidence": 0.75, "bbox": [290.0, 90.0, 340.0, 160.0]},
        ],
    )

    img = np.zeros((240, 360, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok

    res = client.post(
        "/api/emergency/detect-frame",
        files={"file": ("frame.jpg", buf.tobytes(), "image/jpeg")},
        data={"latitude": "12.9716", "longitude": "77.5946", "auto_escalate": "true"},
    )
    assert res.status_code == 200
    body = res.json()
    labels = [d["label"] for d in body["detections"]]
    assert "person" in labels
    assert "car" in labels
    assert "cell_phone" in labels
    assert body["person_count"] == 1
    assert body["hazard_cues"] == []
    assert body["auto_escalation"] is None


def test_camera_worker_auto_scans_and_escalates_hazards(monkeypatch):
    """CameraWorker runs periodic hazard detection on live streams and auto-escalates smoke/fire."""
    from unittest.mock import MagicMock
    import numpy as np
    from backend.api import routes_emergency
    from backend.services import osm_service
    from backend.services.camera_service import CameraWorker

    routes_emergency._live_camera_escalation_cache.clear()
    monkeypatch.delenv("SOS_ALERT_PHONE_NUMBER", raising=False)
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC_MOCK_ACCOUNT_SID_TEST_00000000")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "fake_token_secret")
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15005550006")

    monkeypatch.setattr(
        "backend.ml.detector.detect",
        lambda frame: [
            {"label": "smoke", "confidence": 0.82, "bbox": [20.0, 10.0, 200.0, 140.0]},
            {"label": "person", "confidence": 0.89, "bbox": [210.0, 40.0, 300.0, 220.0]},
        ],
    )
    monkeypatch.setattr(
        "backend.services.osm_service.ox.features_from_point",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("offline test")),
    )
    monkeypatch.setattr(
        "backend.services.osm_service.get_road_network",
        lambda lat, lon, network_type="driving": osm_service._synthetic_road_network(lat, lon, network_type="drive"),
    )

    twilio_calls = []

    def fake_twilio_post(url, auth=None, data=None, timeout=8):
        twilio_calls.append(data)
        resp = MagicMock()
        resp.status_code = 201
        resp.json.return_value = {"sid": "SM_WORKER_TEST"}
        return resp

    monkeypatch.setattr("backend.services.alert_service.requests.post", fake_twilio_post)

    worker = CameraWorker(
        camera_id="cam-worker-test",
        name="Worker Test Cam",
        stream_type="rtsp",
        stream_url="rtsp://example/stream",
        latitude=12.9716,
        longitude=77.5946,
    )
    worker._maybe_scan_frame(np.zeros((240, 320, 3), dtype=np.uint8))

    assert worker.last_person_count == 1
    assert worker.last_hazard_cues == ["smoke"]
    assert worker.last_escalation is not None
    assert worker.last_escalation["triggered"] is True
    assert worker.last_escalation["hazard_type"] == "fire"
    assert len(twilio_calls) == 2


def test_whatsapp_retry_shortcode_block_and_simulation_mode(monkeypatch):
    """
    Verifies:
    - Twilio WhatsApp dispatch alongside SMS & Voice with retry on transient 503.
    - Public emergency shortcode blocking (112/911 never dialed automatically).
    - Simulation communication mode switch via /api/rescue/alert-config/mode.
    """
    from backend.services.alert_service import dispatch_twilio_alert, set_communication_mode

    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC_MOCK_ACCOUNT_SID_TEST_00000000")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret_token_xyz")
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15005550006")
    monkeypatch.setenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")

    attempts = {"count": 0}

    def flaky_post(url, auth=None, data=None, json=None, headers=None, timeout=8):
        attempts["count"] += 1

        class _R:
            def __init__(self, code, payload):
                self.status_code = code
                self._payload = payload
                self.text = str(payload)

            def json(self):
                return self._payload

        if attempts["count"] == 1:
            return _R(503, {"message": "Service temporarily busy"})
        return _R(201, {"sid": f"MSG{attempts['count']}"})

    monkeypatch.setattr("backend.services.alert_service.requests.post", flaky_post)
    set_communication_mode("auto")

    res = dispatch_twilio_alert(
        target_phone="+919110816100",
        summary="Factory fire detected",
        latitude=12.9716,
        longitude=77.5946,
        incident_id="INC-WA-TEST",
        hazard_type="fire",
        severity="critical",
        evidence_url="https://example.com/ev_fire.jpg",
    )
    assert res["sms"]["status"] == "SENT"
    assert res["whatsapp"]["status"] == "SENT"
    assert res["voice_call"]["status"] == "SENT"
    assert res["department"] == "Fire & Rescue Services"
    assert attempts["count"] == 4  # 1 retry on first SMS + 1 WhatsApp + 1 Voice

    blocked = dispatch_twilio_alert(
        target_phone="112",
        summary="Do not dial shortcode",
        latitude=12.9716,
        longitude=77.5946,
    )
    assert blocked["sms"]["status"] == "BLOCKED_SHORTCODE"
    assert blocked["whatsapp"]["status"] == "BLOCKED_SHORTCODE"
    assert blocked["voice_call"]["status"] == "BLOCKED_SHORTCODE"

    mode_resp = client.post("/api/rescue/alert-config/mode", json={"mode": "simulation"})
    assert mode_resp.status_code == 200
    assert mode_resp.json()["communication_mode"] == "simulation"

    sim_res = dispatch_twilio_alert(
        target_phone="+919110816100",
        summary="Simulated flood check",
        latitude=12.9716,
        longitude=77.5946,
        hazard_type="flood",
    )
    assert sim_res["sms"]["status"] == "SIMULATED"
    assert sim_res["whatsapp"]["status"] == "SIMULATED"
    assert sim_res["voice_call"]["status"] == "SIMULATED"
    assert client.post("/api/rescue/alert-config/mode", json={"mode": "auto"}).status_code == 200


def test_incident_acknowledge_progress_tracking_and_auto_escalation(monkeypatch):
    """
    Verifies end-to-end incident lifecycle:
    - Live fire detection creates verified emergency with visual evidence snapshot.
    - Unacknowledged overdue incident triggers /api/rescue/escalations/check.
    - Team acknowledgement, status progression (en_route -> resolved), and Citizen status API match.
    """
    import datetime as dt
    import io
    import cv2
    import numpy as np
    from backend.api import routes_emergency
    from backend.core.database import SessionLocal
    from backend.models.db_models import Emergency

    routes_emergency._live_camera_escalation_cache.clear()
    monkeypatch.setattr(
        "backend.ml.detector.detect",
        lambda img: [{"label": "fire", "confidence": 0.91, "bbox": [40.0, 40.0, 220.0, 220.0]}],
    )
    monkeypatch.setattr(
        "backend.agents.verification_agent.verification_agent",
        lambda state: {
            **state,
            "is_true_emergency": True,
            "emergency_type": "fire",
            "emergency_confidence": 0.91,
            "verification_status": "CONFIRMED",
            "verification_notes": ["CONFIRMED fire frame"],
        },
    )

    frame = np.full((240, 320, 3), 25, dtype=np.uint8)
    ok, enc = cv2.imencode(".jpg", frame)
    assert ok

    res = client.post(
        "/api/emergency/detect-frame",
        files={"file": ("cam_fire.jpg", io.BytesIO(enc.tobytes()), "image/jpeg")},
        data={"latitude": "12.9720", "longitude": "77.5950", "auto_escalate": "true"},
    )
    assert res.status_code == 200
    esc = res.json()["auto_escalation"]
    assert esc["triggered"] is True
    inc_id = esc["incident_id"]
    ev_url = esc["evidence_url"]
    assert ev_url and ev_url.startswith("/api/emergency/evidence/")

    # Visual evidence endpoint serves actual JPEG bytes
    ev_resp = client.get(ev_url)
    assert ev_resp.status_code == 200
    assert ev_resp.headers["content-type"].startswith("image/jpeg")

    # Backdate created_at beyond escalation threshold and trigger overdue check
    db = SessionLocal()
    try:
        em = db.query(Emergency).filter(Emergency.id == inc_id).first()
        em.acknowledged_by = None
        em.acknowledged_at = None
        em.response_status = "notified"
        em.created_at = dt.datetime.utcnow() - dt.timedelta(minutes=5)
        db.commit()
    finally:
        db.close()

    esc_check = client.post("/api/rescue/escalations/check?timeout_seconds=30")
    assert esc_check.status_code == 200
    assert esc_check.json()["escalated_count"] >= 1

    # Emergency team acknowledges and advances progress -> en_route -> resolved
    ack = client.post(
        f"/api/rescue/incidents/{inc_id}/acknowledge",
        json={"responder_name": "Station 01 Chief", "team_name": "HazMat Engine 01", "notes": "Responding now"},
    )
    assert ack.status_code == 200
    assert ack.json()["incident"]["response_status"] == "acknowledged"
    assert ack.json()["incident"]["acknowledged_by"] == "Station 01 Chief"

    prog = client.patch(
        f"/api/rescue/incidents/{inc_id}/status",
        json={"response_status": "resolved", "notes": "Fire extinguished safely"},
    )
    assert prog.status_code == 200
    assert prog.json()["incident"]["response_status"] == "resolved"
    assert prog.json()["incident"]["status"] == "resolved"

    # Citizen tracking API reflects full trail & resolved state
    track = client.get(f"/api/emergency/{inc_id}/status")
    assert track.status_code == 200
    t_body = track.json()
    assert t_body["response_status"] == "resolved"
    assert t_body["acknowledged_by"] == "Station 01 Chief"
    assert t_body["escalation_level"] >= 1
    assert t_body["evidence_url"] == ev_url


def test_video_upload_keyframe_extraction_and_pipeline(tmp_path):
    """Verifies /api/emergency/run-upload supports video uploads and extracts frames via OpenCV."""
    import cv2
    import numpy as np

    video_path = str(tmp_path / "sample_clip.avi")
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(video_path, fourcc, 5.0, (320, 240))
    for _ in range(8):
        frm = np.full((240, 320, 3), 60, dtype=np.uint8)
        writer.write(frm)
    writer.release()

    with open(video_path, "rb") as f:
        resp = client.post(
            "/api/emergency/run-upload",
            data={"latitude": "12.9716", "longitude": "77.5946"},
            files={"file": ("sample_clip.avi", f, "video/x-msvideo")},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["emergency"]["incident_id"].startswith("INC-")


def test_phone_screen_fire_detect_frame_auto_sos(monkeypatch):
    """
    Holding a phone showing fire in front of the live webcam (even when YOLO only
    detects a person and misses the phone frame) must detect fire and trigger
    automatic SOS creation and dispatch on /api/emergency/detect-frame.
    """
    from unittest.mock import MagicMock
    import cv2
    import numpy as np
    import backend.ml.detector as detector
    from backend.api import routes_emergency

    routes_emergency._live_camera_escalation_cache.clear()
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC_MOCK_ACCOUNT_SID_TEST_00000000")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "fake_token_secret")
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15005550006")
    monkeypatch.setenv("SOS_ALERT_PHONE_NUMBER", "+919110816100")

    mock_post = MagicMock()
    mock_post.return_value.status_code = 201
    mock_post.return_value.json.return_value = {"sid": "SM_PHONE_FIRE_01", "status": "queued"}
    monkeypatch.setattr("backend.services.alert_service.requests.post", mock_post)

    class _FakeBox:
        def __init__(self, c, conf, xyxy):
            import torch
            self.cls = [torch.tensor(c)]
            self.conf = [torch.tensor(conf)]
            self.xyxy = [torch.tensor(xyxy, dtype=torch.float32)]

    class _FakeRes:
        def __init__(self, b):
            self.boxes = b

    class _PersonOnlyYOLO:
        names = {0: "person"}

        def predict(self, im, **kw):
            return [_FakeRes([_FakeBox(0, 0.90, [175, 75, 465, 480])])]

    monkeypatch.setattr(detector, "_model", _PersonOnlyYOLO())
    monkeypatch.setattr(detector, "_model_kind", "yolo_generic")

    # Build a 640x480 webcam frame: person torso/face holding a glowing fire screen
    frame = np.full((480, 640, 3), (75, 78, 82), dtype=np.uint8)
    frame[160:480, 180:460] = (55, 60, 75)
    frame[80:180, 260:370] = (115, 148, 195)
    cv2.rectangle(frame, (300, 220), (380, 345), (25, 25, 25), -1)
    cv2.rectangle(frame, (308, 228), (372, 336), (30, 85, 220), -1)
    cv2.ellipse(frame, (340, 290), (22, 40), 0, 0, 360, (65, 165, 248), -1)
    cv2.ellipse(frame, (340, 300), (12, 24), 0, 0, 360, (145, 225, 255), -1)

    ok, buf = cv2.imencode(".jpg", frame)
    assert ok

    res = client.post(
        "/api/emergency/detect-frame",
        files={"file": ("webcam_phone_fire.jpg", buf.tobytes(), "image/jpeg")},
        data={"latitude": "12.9716", "longitude": "77.5946", "auto_escalate": "true"},
    )
    assert res.status_code == 200
    body = res.json()
    assert "fire" in body["hazard_cues"]
    esc = body["auto_escalation"]
    assert esc is not None
    assert esc["triggered"] is True
    assert esc["hazard_type"] == "fire"
    assert isinstance(esc["assistance_request_id"], str) and len(esc["assistance_request_id"]) > 0
    assert esc["target_phone"] == "+919110816100"
    assert esc["notification_delivery"]["sms"]["status"] == "SENT"
    assert esc["notification_delivery"]["voice_call"]["status"] == "SENT"






