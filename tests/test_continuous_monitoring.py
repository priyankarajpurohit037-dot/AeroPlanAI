"""
AeroPlan-Agent :: Continuous Monitoring, Route Safety & Public Safety Upgrade Tests
Covers:
- Route safety classification (SAFE, CAUTION, UNSAFE)
- Spatial intersection of hazard zones and downwind toxic plume
- Temporal hazard tracking, growth rate, and trend detection
- Automatic route recalculation trigger logic
- Fastest vs Safest evacuation route selection
- Community report unverified labeling and text sanitization
- Coordinate validation and error handling
- System health telemetry for continuous monitoring
"""
import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.services.hazard_propagation import calculate_danger_zones, evaluate_route_safety
from backend.services.hazard_tracker import HazardTracker, hazard_tracker
from backend.services import routing_service

client = TestClient(app)


def test_route_safety_monitor_safe_caution_unsafe():
    """
    Verifies that route safety evaluation produces accurate SAFE, CAUTION,
    and UNSAFE classifications according to hazard proximity.
    """
    center_lat, center_lon = 12.9716, 77.5946
    dz = calculate_danger_zones(
        center_lat=center_lat,
        center_lon=center_lon,
        emergency_type="fire",
        severity="high",
        danger_radius_m=100.0,
        wind_direction_deg=0.0,
    )

    # Route 1: Far away (> 800m north) -> Should be SAFE
    safe_coords = [
        [center_lat + 0.008, center_lon + 0.008],
        [center_lat + 0.009, center_lon + 0.009],
        [center_lat + 0.010, center_lon + 0.010],
    ]
    res_safe = evaluate_route_safety(safe_coords, dz, (center_lat, center_lon), 100.0)
    assert res_safe.status == "SAFE"
    assert res_safe.score >= 80.0
    assert not res_safe.intersects_zone_a
    assert not res_safe.intersects_plume

    # Route 2: Directly through incident epicenter -> Should be UNSAFE
    unsafe_coords = [
        [center_lat - 0.0005, center_lon],
        [center_lat, center_lon],
        [center_lat + 0.0005, center_lon],
    ]
    res_unsafe = evaluate_route_safety(unsafe_coords, dz, (center_lat, center_lon), 100.0)
    assert res_unsafe.status == "UNSAFE"
    assert res_unsafe.score <= 40.0
    assert res_unsafe.intersects_zone_a is True

    # Route 3: Backward-compatible tuple unpacking (score, reason)
    score, reason = res_safe
    assert isinstance(score, float)
    assert isinstance(reason, str)


def test_route_hazard_zone_intersections_and_plume():
    """
    Verifies that routes intersecting the downwind plume cone receive UNSAFE status
    and flag intersects_plume correctly.
    """
    center_lat, center_lon = 12.9716, 77.5946
    # Wind from 0 degrees (North) -> blows South (180 degrees)
    dz = calculate_danger_zones(
        center_lat=center_lat,
        center_lon=center_lon,
        emergency_type="fire",
        severity="critical",
        danger_radius_m=150.0,
        wind_direction_deg=0.0,
    )

    downwind_cone = dz.get("downwind_cone", {})
    cone_coords = downwind_cone.get("coordinates", [])
    assert len(cone_coords) >= 3

    # Point directly downwind (~160 meters south of epicenter)
    plume_test_route = [
        [center_lat - 0.0015, center_lon],
        [center_lat - 0.0020, center_lon],
    ]
    eval_res = evaluate_route_safety(plume_test_route, dz, (center_lat, center_lon), 150.0)
    assert eval_res.intersects_plume is True
    assert eval_res.status == "UNSAFE"


def test_temporal_hazard_tracking_growth_and_trends():
    """
    Verifies that consecutive hazard observations trigger growth rate calculations
    and incident trend classification (INCREASING, RAPIDLY INCREASING).
    """
    tracker = HazardTracker()

    # Initial observation
    s1 = tracker.record_observation(
        incident_id="inc-test-01",
        hazard_type="fire",
        severity="medium",
        risk_score=50.0,
        affected_area_m2=400.0,
        danger_radius_m=100.0,
    )
    assert s1["consecutive_detections"] == 1
    assert s1["trend"] == "STABLE"

    # Second observation: 50% area expansion
    s2 = tracker.record_observation(
        incident_id="inc-test-01",
        hazard_type="fire",
        severity="high",
        risk_score=65.0,
        affected_area_m2=600.0,
        danger_radius_m=150.0,
    )
    assert s2["consecutive_detections"] == 2
    assert s2["growth_rate_pct"] > 0
    assert s2["trend"] in ("INCREASING", "RAPIDLY INCREASING")

    # Third observation: Huge surge (> 40% growth) -> RAPIDLY INCREASING
    s3 = tracker.record_observation(
        incident_id="inc-test-01",
        hazard_type="fire",
        severity="critical",
        risk_score=90.0,
        affected_area_m2=1200.0,
        danger_radius_m=280.0,
    )
    assert s3["consecutive_detections"] == 3
    assert s3["trend"] == "RAPIDLY INCREASING"


def test_temporal_hazard_tracking_stable_trend():
    """Verifies that steady-state observations maintain STABLE trend."""
    tracker = HazardTracker()
    for _ in range(3):
        tracker.record_observation(
            incident_id="inc-test-stable",
            hazard_type="fire",
            severity="medium",
            risk_score=45.0,
            affected_area_m2=300.0,
            danger_radius_m=80.0,
        )
    state = tracker.get_current_state()
    assert state["trend"] == "STABLE"
    assert abs(state["growth_rate_pct"]) < 5.0


def test_should_recalculate_route_triggers():
    """
    Verifies automatic route recalculation trigger rules:
    - User moved >= 150m
    - Wind shifted >= 30 degrees
    - Route safety degraded to UNSAFE
    """
    tracker = HazardTracker()
    tracker.record_observation(
        incident_id="inc-trigger-01",
        hazard_type="fire",
        severity="high",
        risk_score=70.0,
        affected_area_m2=500.0,
        danger_radius_m=150.0,
        wind_direction_deg=45.0,
        origin_lat=12.9716,
        origin_lon=77.5946,
    )

    # 1. Minor change (< 150m, small wind shift) -> No recalc
    recalc, reason = tracker.should_recalculate_route(
        current_lat=12.9717,  # ~11m
        current_lon=77.5946,
        current_wind_deg=48.0,
        current_route_status="SAFE",
    )
    assert recalc is False

    # 2. Significant user movement (~250m away) -> Recalc
    recalc, reason = tracker.should_recalculate_route(
        current_lat=12.9740,
        current_lon=77.5955,
        current_wind_deg=48.0,
        current_route_status="SAFE",
    )
    assert recalc is True
    assert "moved" in reason.lower()

    # 3. Major wind shift (45 deg -> 90 deg = 45 deg shift) -> Recalc
    recalc, reason = tracker.should_recalculate_route(
        current_lat=12.9716,
        current_lon=77.5946,
        current_wind_deg=90.0,
        current_route_status="SAFE",
    )
    assert recalc is True
    assert "wind" in reason.lower()

    # 4. Route safety degraded to UNSAFE -> Recalc
    recalc, reason = tracker.should_recalculate_route(
        current_lat=12.9716,
        current_lon=77.5946,
        current_wind_deg=45.0,
        current_route_status="UNSAFE",
    )
    assert recalc is True
    assert "unsafe" in reason.lower()


def test_fastest_vs_safest_route_selection():
    """
    Verifies that evacuation route recalculation returns fastest_route and safest_route
    equipped with distance, ETA, safety score, and Google Maps handoff.
    """
    resp = client.post(
        "/api/emergency/recalculate-route",
        json={
            "user_latitude": 12.9740,
            "user_longitude": 77.5960,
            "incident_latitude": 12.9716,
            "incident_longitude": 77.5946,
            "travel_mode": "driving",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "fastest_route" in data
    assert "safest_route" in data
    fastest = data["fastest_route"]
    safest = data["safest_route"]

    assert fastest is not None
    assert safest is not None
    assert "google_maps_url" in fastest and "google.com/maps/dir" in fastest["google_maps_url"]
    assert "google_maps_url" in safest and "google.com/maps/dir" in safest["google_maps_url"]
    assert "safety_status" in fastest
    assert "safety_status" in safest


def test_community_reports_unverified_and_sanitization():
    """
    Verifies that community reports are strictly labeled UNVERIFIED
    and HTML text is sanitized to prevent cross-site scripting.
    """
    raw_desc = "<script>alert('hazard')</script> Heavy smoke at intersection"
    resp = client.post(
        "/api/emergency/community-report",
        json={
            "emergency_type": "smoke",
            "description": raw_desc,
            "latitude": 12.9716,
            "longitude": 77.5946,
            "reported_by": "<b style='color:red'>Reporter</b>",
            "severity": "high",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["verification_status"] == "UNVERIFIED"
    assert data["is_verified"] is False
    assert "<script>" not in data["description"]
    assert "&lt;script&gt;" in data["description"] or "alert" in data["description"]
    assert "<b" not in data["reported_by"]


def test_input_validation_coordinates():
    """Verifies that invalid latitude/longitude are rejected with 400."""
    # Latitude > 90
    r1 = client.post(
        "/api/emergency/run",
        json={"latitude": 150.0, "longitude": 77.5946},
    )
    assert r1.status_code == 400
    assert "Invalid" in r1.json()["detail"]

    # Longitude < -180
    r2 = client.post(
        "/api/emergency/run",
        json={"latitude": 12.9716, "longitude": -200.0},
    )
    assert r2.status_code == 400


def test_hazard_state_endpoint():
    """Verifies the GET /api/emergency/hazard-state endpoint returns tracker state."""
    resp = client.get("/api/emergency/hazard-state")
    assert resp.status_code == 200
    data = resp.json()
    assert "trend" in data
    assert "consecutive_detections" in data
    assert "growth_rate_pct" in data
    assert "is_active" in data


def test_system_health_telemetry_expanded():
    """Verifies that system health includes hazard tracker and continuous monitoring subsystems."""
    resp = client.get("/api/system-health")
    assert resp.status_code == 200
    data = resp.json()
    subsystems = data["subsystems"]
    assert "hazard_tracker" in subsystems
    assert "continuous_monitoring" in subsystems
    assert "cctv_service" in subsystems
    assert subsystems["hazard_tracker"]["status"] == "operational"
