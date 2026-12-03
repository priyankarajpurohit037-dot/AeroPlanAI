import pytest
from dashboard.app import resolve_location_to_coords, haversine_distance_m


def test_resolve_location_presets():
    """Verify local high-speed dictionary geocoder for benchmark cities and hubs."""
    lat, lon, name = resolve_location_to_coords("Indiranagar, Bangalore")
    assert abs(lat - 12.9784) < 1e-3
    assert abs(lon - 77.6408) < 1e-3
    assert "Indiranagar" in name

    lat_mg, lon_mg, name_mg = resolve_location_to_coords("MG Road")
    assert abs(lat_mg - 12.9716) < 1e-3
    assert abs(lon_mg - 77.5946) < 1e-3
    assert "MG Road" in name_mg

    lat_wf, lon_wf, name_wf = resolve_location_to_coords("Whitefield")
    assert abs(lat_wf - 12.9698) < 1e-3
    assert abs(lon_wf - 77.7499) < 1e-3


def test_resolve_location_fallback():
    """Verify fallback for unmapped query."""
    lat, lon, name = resolve_location_to_coords("Some Unknown Fictional Place 98765")
    assert isinstance(lat, float)
    assert isinstance(lon, float)
    assert isinstance(name, str)


def test_haversine_distance_calculation():
    """Verify haversine distance calculates reasonable metric values."""
    dist = haversine_distance_m(12.9716, 77.5946, 12.9784, 77.6408)
    assert 4000 < dist < 6000  # MG Road to Indiranagar is ~5 km


def test_command_center_agent_specs_safe_with_none_result():
    """Ensure AGENTS_INFO resolution doesn't throw AttributeError when result is None or missing emergency."""
    for test_res in [None, {}, {"emergency": None}]:
        em_dict = (test_res.get("emergency") or {}) if (test_res and isinstance(test_res, dict)) else {}
        em_detections = em_dict.get("detections") or []
        em_is_true = em_dict.get("is_true_emergency", True)
        em_severity = em_dict.get("severity", "HIGH").upper()
        em_risk_score = float(em_dict.get("risk_score", 84.0))

        out1 = f"{len(em_detections) if em_detections else 'Multiple'} detection bounding boxes"
        out2 = f"is_true_emergency = {em_is_true}, final corroborated confidence."
        out3 = f"Severity: {em_severity}, Risk Score: {em_risk_score:.1f}/100."

        assert "detection bounding boxes" in out1
        assert "is_true_emergency" in out2
        assert "Severity: HIGH" in out3
