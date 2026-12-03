# AeroPlan-Agent — Real-World Deployment & Operations Guide

This guide provides technical specifications, architecture recommendations, and operational protocols for transitioning **AeroPlan-Agent** from an academic demonstration environment to a real-world municipal Emergency Operations Center (EOC) or mobile disaster response vehicle.

---

## 1. Hardware & Infrastructure Requirements

### A. Edge Deployment (Drones, Mobile Command Units, Traffic Junctions)
For on-device deployment at municipal camera poles or aerial UAV platforms:
- **Compute Unit**: NVIDIA Jetson Orin Nano (8GB) or Jetson AGX Orin (32GB/64GB).
- **Inference Runtime**: TensorRT-optimized YOLOv11 (`yolo11n.engine` / `yolo11s.engine`).
- **Power**: 15W–40W DC supply with auxiliary battery backup.
- **Networking**: 4G/5G industrial cellular modem or Starlink satellite uplink for telemetry streaming.
- **Camera Sensor**: 1080p @ 30 FPS minimum, IP67 weatherproof enclosure, RTSP/H.264 video stream support.

### B. Central EOC Cloud / On-Premises Server
For municipal city-wide multi-camera aggregation and multi-agent coordination:
- **Processor**: 8+ physical cores (AMD EPYC or Intel Xeon).
- **GPU Accelerator**: NVIDIA T4 (16GB), A10G (24GB), or L4 for concurrent multi-stream computer vision.
- **System Memory**: 32 GB RAM minimum (64 GB recommended when caching large municipal OSM road graphs).
- **Storage**: 500 GB NVMe SSD for fast geospatial tile caching, historical incident logs, and evidence retention.
- **Operating System**: Ubuntu 22.04 LTS or Windows Server 2022.

---

## 2. Live Video Feed Ingestion (CCTV & Drones)

To connect real-world RTSP, RTMP, or HLS camera streams to AeroPlan-Agent:

```python
# Sample backend integration for live RTSP camera streams
import cv2

def capture_rtsp_stream(rtsp_url: str):
    cap = cv2.VideoCapture(rtsp_url)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Minimize stream latency
    ret, frame = cap.read()
    cap.release()
    if ret:
        return frame
    raise RuntimeError("Failed to acquire frame from RTSP stream")
```

- **Municipal Camera Networks**: Standard ONVIF-compliant CCTV cameras expose RTSP URLs formatted as `rtsp://<username>:<password>@<ip_address>:<port>/stream1`.
- **Drone Aerial Video**: Platforms such as DJI Enterprise / Autel EVO provide RTMP live video broadcasting to a local media server (e.g., MediaMTX, NGINX RTMP module).

---

## 3. Continuous Monitoring & FPS Throttling Strategy

Running graph optimization and full multi-agent reasoning on every single frame at 30 FPS would overwhelm compute infrastructure. AeroPlan-Agent utilizes an **intelligent two-tier throttling architecture**:

1. **Vision Ingestion Tier (2.0 FPS / 0.5s interval)**:
   - Evaluates object detection (flames, smoke, flood, vehicles, pedestrians) and image quality.
   - Updates `HazardTracker` time-series observations in memory without blocking network calls.
2. **Hazard Trend & Route Re-evaluation Tier (10.0s interval)**:
   - Heavy geospatial graph routing (OSMnx/NetworkX) is triggered **only** when threshold rules are violated:
     - User moves $\ge 150\text{ meters}$.
     - Wind direction shifts by $\ge 30^\circ$.
     - Current route status degrades to `UNSAFE`.
     - Hazard expands rapidly (`RAPIDLY INCREASING` $\ge 25\%$).

---

## 4. Dual-Mode Deployment Architecture

### Mode 1: Public Safety Mode (Citizen Mobile Web)
- Accessible on lightweight mobile browsers via responsive HTTPS interface.
- Automatically obtains high-accuracy device GPS (`USER GPS`) with user permission.
- Displays immediate threat distance, safety protocol directives, and one-click turn-by-turn navigation handoff to Google Maps.
- Eliminates cognitive overload by focusing strictly on survival action items and fastest/safest route alternatives.

### Mode 2: EOC Command Mode (Operations Center Multi-Monitor)
- Multi-monitor mission control for Incident Commanders and Dispatchers.
- Real-time video ingestion, 9-tab analytical breakdown, and interactive Folium geospatial mapping.
- Integrates unverified community reports as orange triage markers awaiting official sensor verification.

---

## 5. Production API Configuration

Configure `.env` for production telemetry and live verification:

```bash
# Core Environment
ENVIRONMENT=production
AEROPLAN_SECRET_KEY=generate_secure_random_key_here
DATABASE_URL=postgresql://aeroplan_user:secure_password@localhost:5432/aeroplan_db

# Real-Time Weather Intelligence
OPENWEATHER_API_KEY=your_openweather_api_key_here
WEATHER_CACHE_TTL_SECONDS=60.0

# Satellite Corroboration
NASA_FIRMS_MAP_KEY=your_nasa_firms_map_key_here

# Geospatial Network Radius
OSM_NETWORK_RADIUS_M=1200
DEFAULT_TRAVEL_MODE=driving

# Continuous Monitoring
REALTIME_ENABLED=True
VISION_FRAME_INTERVAL_SECONDS=2.0
HAZARD_UPDATE_INTERVAL_SECONDS=5.0
ROUTE_RECHECK_INTERVAL_SECONDS=10.0
ROUTE_RECALC_DISTANCE_METERS=150.0
WIND_DIRECTION_RECALC_THRESHOLD=30.0

# Safety Guardrails
SIMULATE_ALERTS_ONLY=True
```

---

## 6. Safety & Operational Guardrails

1. **Simulation-Only Dispatch**:
   - `SIMULATE_ALERTS_ONLY = True` ensures the system never initiates real emergency dispatches autonomously.
   - All dispatches must be approved by authorized human commanders before relaying to emergency radio channels.
2. **No Biometric Surveillance**:
   - Computer vision models strictly reject face recognition, re-identification, or tracking of individuals.
3. **Transparent Data Provenance**:
   - Every metric on the dashboard carries clear provenance: `USER GPS`, `MANUAL LOCATION`, `LIVE`, `CACHED`, `FALLBACK`, or `UNVERIFIED COMMUNITY REPORT`.
