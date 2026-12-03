"""
AeroPlan-Agent :: FastAPI API & End-to-End Pipeline Tests
Tests endpoints and full LangGraph workflow execution with image uploads.
"""
import os
import pytest
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_root_and_health_endpoints():
    r_root = client.get("/")
    assert r_root.status_code == 200
    data = r_root.json()
    assert "AeroPlan" in data.get("app", "")
    assert len(data.get("agents", [])) == 7

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok"}


def test_weather_endpoint():
    resp = client.get("/api/weather?lat=12.9716&lon=77.5946")
    assert resp.status_code == 200
    data = resp.json()
    assert "temperature_c" in data
    assert "humidity_pct" in data
    assert "wind_speed_ms" in data


def test_e2e_car_upload_classified_benign():
    car_path = "uploads/1788696434.119391_car.png"
    if not os.path.exists(car_path):
        pytest.skip("Car test image not found.")

    with open(car_path, "rb") as f:
        resp = client.post(
            "/api/emergency/run-upload",
            data={"latitude": 12.9716, "longitude": 77.5946},
            files={"file": ("car.png", f, "image/png")}
        )

    assert resp.status_code == 200
    res = resp.json()
    emergency = res.get("emergency") or {}
    assert emergency.get("is_true_emergency") is False
    assert emergency.get("emergency_type") == "none"
    assert emergency.get("severity") in ("low", "none")
    assert emergency.get("incident_id", "").startswith("INC-")
    assert len(res.get("reasoning_chain", [])) > 0


def test_e2e_fire_upload_classified_emergency():
    fire_path = "uploads/1788664764.436793_Fire_disaster.jpeg"
    if not os.path.exists(fire_path):
        pytest.skip("Fire test image not found.")

    with open(fire_path, "rb") as f:
        resp = client.post(
            "/api/emergency/run-upload",
            data={"latitude": 12.9716, "longitude": 77.5946},
            files={"file": ("fire.jpeg", f, "image/jpeg")}
        )

    assert resp.status_code == 200
    res = resp.json()
    emergency = res.get("emergency") or {}
    assert emergency.get("is_true_emergency") is True
    assert emergency.get("emergency_type") == "fire"
    assert emergency.get("risk_score", 0) > 40
    assert len(res.get("annotated_image_base64", "")) > 0
    assert emergency.get("incident_id", "").startswith("INC-")


def test_history_alerts_logs_endpoints():
    r_hist = client.get("/api/emergency/history")
    assert r_hist.status_code == 200
    assert isinstance(r_hist.json(), list)

    r_alerts = client.get("/api/alerts")
    assert r_alerts.status_code == 200
    assert isinstance(r_alerts.json(), list)

    r_logs = client.get("/api/logs")
    assert r_logs.status_code == 200
    assert isinstance(r_logs.json(), list)


def test_e2e_webcam_snapshot_classified_non_emergency():
    webcam_path = "uploads/1788918515.148986_webcam_snapshot.jpg"
    if not os.path.exists(webcam_path):
        pytest.skip("Webcam test snapshot not found.")

    with open(webcam_path, "rb") as f:
        resp = client.post(
            "/api/emergency/run-upload",
            data={"latitude": 12.9716, "longitude": 77.5946},
            files={"file": ("webcam_snapshot.jpg", f, "image/jpeg")}
        )

    assert resp.status_code == 200
    res = resp.json()
    emergency = res.get("emergency") or {}
    assert emergency.get("is_true_emergency") is False
    assert emergency.get("emergency_type") == "none"
    assert emergency.get("severity") in ("low", "none")

