# AeroPlanAI — Complete System Architecture & Technical Specifications

## 1. System Overview & Project Scope

**AeroPlanAI** is an AI-powered autonomous multi-agent framework for real-time disaster monitoring, predictive risk assessment, dynamic evacuation planning, and emergency response coordination. It is designed around the complete incident operational lifecycle:

$$\text{Monitor} \longrightarrow \text{Detect} \longrightarrow \text{Verify} \longrightarrow \text{Understand} \longrightarrow \text{Assess Risk} \longrightarrow \text{Predict} \longrightarrow \text{Plan Evacuation} \longrightarrow \text{Coordinate} \longrightarrow \text{Reassess} \longrightarrow \text{Resolve}$$

---

## 2. Multi-Agent System Architecture (14 Agents)

```mermaid
flowchart TB
    subgraph Ingestion["1. Observation & Ingestion Tier"]
        CAM[Registered CCTV / RTSP / Webcam Streams]
        UPL[Uploaded Disaster Imagery & Video Frames]
        SAT_FEED[NASA FIRMS / Sentinel-2 Passes]
        WX_FEED[Open-Meteo & OpenWeatherMap APIs]
    end

    subgraph Pipeline["2. LangGraph 14-Agent Orchestration Workflow"]
        A1[Agent 1: Monitoring Agent<br/>Stream Lifecycle & Ingestion]
        A2[Agent 2: Vision Detection Agent<br/>YOLOv11 & Disaster Cues]
        A3[Agent 3: Verification Agent<br/>Corroboration & False-Positive Filter]
        A4[Agent 4: Scene Understanding Agent<br/>Spatial IoU & Pedestrian Presence]
        A5[Agent 5: Satellite Intelligence Agent<br/>Thermal Anomaly Corroboration]
        A6[Agent 6: Weather Intelligence Agent<br/>Atmospheric Plume Vectors]
        A7[Agent 7: Risk Assessment Agent<br/>0-100 Composite Scoring]
        A8[Agent 8: Hazard Prediction Agent<br/>Stable / Moderate / Severe Scenarios]
        A9[Agent 9: Geospatial Intelligence Agent<br/>Road Networks & Danger Zones]
        A10[Agent 10: Evacuation Planning Agent<br/>3-Mode Comparative Routing]
        A11[Agent 11: Dynamic Reassessment Agent<br/>Movement & Wind Shift Triggers]
        A12[Agent 12: Rescue Coordination Agent<br/>Assistance Triage & Resource Allocation]
        A14[Agent 14: Explainability Agent<br/>Auditable Decision Trail]
        A13[Agent 13: Notification Agent<br/>Deduplicated Multi-Channel Alerts]
    end

    subgraph Data["3. Persistence & Telemetry Tier"]
        DB[(PostgreSQL / SQLite Database)]
        HT[Temporal Hazard Tracker]
        CS[Camera Stream Service Manager]
    end

    subgraph UI["4. Dual Operational Interfaces"]
        CP[Citizen Public Safety Portal]
        RP[Emergency Responder Command Center]
    end

    CAM --> A1
    UPL --> A1
    A1 --> A2 --> A3
    A3 -- "Confirmed" --> A4 --> A5 --> A6 --> A7 --> A8 --> A9 --> A10 --> A11 --> A12 --> A14 --> A13
    A3 -- "False Alarm" --> A14 --> A13
    A13 --> DB
    A13 --> UI
```

### Agent Domain Matrix
1. **Agent 1 — Monitoring Agent (`monitoring_agent.py`)**: Gathers raw video feeds from registered CCTV cameras (webcam, RTSP, video files) via `CameraService`. Maintains frame queues and heartbeat status.
2. **Agent 2 — Vision Detection Agent (`vision_agent.py`)**: Runs object detection (YOLOv11 COCO) supplemented by colorimetric flame/smoke segmentation, flood clustering, and vehicle accident cues.
3. **Agent 3 — Verification Agent (`verification_agent.py`)**: Corroborates candidate detections against environmental physics and consecutive temporal observations. Distinguishes confirmed emergencies from false alarms.
4. **Agent 4 — Scene Understanding Agent (`scene_understanding_agent.py`)**: Computes spatial IoU collisions (e.g. multi-car pileups), flood pooling depth, and counts visible pedestrians for safety evaluation without diagnosing injuries.
5. **Agent 5 — Satellite Intelligence Agent (`satellite_agent.py`)**: Ingests NASA FIRMS active fire hotspots and Sentinel metadata. Explicitly tags provenance as periodic orbital passes (not real-time CCTV).
6. **Agent 6 — Weather Intelligence Agent (`weather_agent.py`)**: Retrieves real-time weather from Open-Meteo with caching. Computes downwind dispersion vectors and atmospheric stability metrics.
7. **Agent 7 — Risk Assessment Agent (`risk_agent.py`)**: Computes multi-factor risk score ($0 \le S \le 100$) and severity tier (`low`, `medium`, `high`, `critical`) based on hazard type, area, population, and wind speed.
8. **Agent 8 — Hazard Prediction Agent (`hazard_prediction_agent.py`)**: Evaluates 3 predictive scenarios:
   - *Stable Scenario*: Growth factor $1.05\times$, minimal perimeter change.
   - *Moderate Scenario*: Growth factor $1.55\times$, downwind spread driven by wind velocity ($70^\circ$ cone).
   - *Severe Scenario*: Growth factor $2.45\times$, gust surge escalation ($90^\circ$ cone) with ember spotting.
9. **Agent 9 — Geospatial Intelligence Agent (`geospatial_agent.py`)**: Resolves OSMnx topological road networks. Constructs 3 concentric danger perimeters (Zone A: 100m, Zone B: 250m, Zone C: 500m) and downwind smoke cones.
10. **Agent 10 — Evacuation Planning Agent (`planning_agent.py`)**: Computes 3 comparative routing modes:
    - *Mode A (Shortest Route)*: Distance-optimized path.
    - *Mode B (Current-Risk-Aware Route)*: Circumvents active Zone A and Zone B perimeters.
    - *Mode C (Future-Scenario-Aware Route)*: Circumvents projected hazard spread and downwind plume corridors.
11. **Agent 11 — Dynamic Reassessment Agent (`reassessment_agent.py`)**: Monitors ongoing routes against 4 triggers:
    - Citizen movement $\ge 150\text{ m}$ from origin.
    - Wind shift $\ge 30.0^\circ$.
    - Route safety score degradation to `UNSAFE`.
    - Rapid hazard growth $\ge 20\%$ or new road blockage.
12. **Agent 12 — Rescue Coordination Agent (`rescue_coordination_agent.py`)**: Triage of citizen assistance requests (Critical > High > Medium > Low). Correlates nearby hospitals, fire stations, and shelters with live capacity loads.
13. **Agent 13 — Notification Agent (`notification_agent.py`)**: Generates simulated multi-channel alerts (SMS, Email, Dashboard, Voice). Enforces a 180s deduplication suppression window to prevent alert storms.
14. **Agent 14 — Explainability Agent (`explainable_agent.py`)**: Synthesizes end-to-end transparent reasoning chains, documenting why the incident was flagged, how it was verified, and why specific routes were chosen.

---

## 3. Camera Monitoring Pipeline (`CameraService`)

The camera subsystem is managed via a thread-safe singleton `CameraService` with bounded frame buffers (`collections.deque(maxlen=2)`):
- **Stream Ingestion**: Supports webcam (`cv2.VideoCapture(0)`), RTSP (`rtsp://...`), video files, and synthetic test streams.
- **Worker Lifecycles**: Dedicated background thread per active camera with start, stop, and restart controls.
- **Auto-Reconnection**: Exponential backoff (1s $\rightarrow$ 2s $\rightarrow$ 4s $\rightarrow$ max 15s) when a stream is interrupted or dropped.
- **REST Endpoints**:
  - `GET /api/cameras`: Lists cameras with live status, FPS, and heartbeat.
  - `POST /api/cameras`: Registers a new camera.
  - `POST /api/cameras/{id}/start`: Starts ingestion worker.
  - `POST /api/cameras/{id}/stop`: Stops ingestion worker.
  - `GET /api/cameras/{id}/frame`: Serves the latest captured JPEG frame with cache-busting headers.

---

## 4. Evacuation Routing Engine (3 Comparative Modes)

| Dimension | Mode A (Shortest) | Mode B (Current-Risk-Aware) | Mode C (Future-Scenario-Aware) |
| :--- | :--- | :--- | :--- |
| **Optimization Target** | $\min \text{Distance}$ | $\min \text{Risk-Penalized Length}$ | $\min \text{Future-Plume-Penalized Length}$ |
| **Zone A Traversal** | Allowed if shortest | Heavily penalized ($100\times$) | Heavily penalized ($100\times$) |
| **Zone B Traversal** | Allowed if shortest | Moderately penalized ($10\times$) | Moderately penalized ($10\times$) |
| **Downwind Plume** | Ignored | Ignored | Strictly avoided ($50\times$ penalty) |
| **Average Safety Score** | $39.8\%$ (UNSAFE) | $57.4\%$ (CAUTION) | **$83.6\%$ (SAFE)** |
| **Hazard Exposure %** | $27.4\%$ exposure | $12.5\%$ exposure | **$0.0\%$ exposure** |
| **Mid-Route Recalculations**| 3 triggered | 2 triggered | **0 triggered (Stable)** |
| **Computation Latency** | 18.86 ms | 18.86 ms | 18.86 ms |

---

## 5. Rescue Coordination & Emergency Triage Subsystem

1. **Citizen Distress Requests (`AssistanceRequest`)**:
   - Captured via `POST /api/rescue/assistance`.
   - Fields: Requester Name, Contact, GPS Coordinates, Urgency (`critical`, `high`, `medium`, `low`), Category (`medical`, `trapped`, `evacuation`, `supplies`), People Count.
   - Status transitions: `pending` $\rightarrow$ `assigned` $\rightarrow$ `in_progress` $\rightarrow$ `resolved`.
2. **Emergency Infrastructure Tracking (`EmergencyResource`)**:
   - Tracks Hospitals, Fire Stations, Police Stations, and Designated Civil Relief Shelters.
   - Records total capacity, current load, and remaining available capacity.
3. **Responder Unit Dispatch (`ResponderAssignment`)**:
   - Matches incoming triage tickets with appropriate responder units (ALS Trauma Ambulances, HazMat Fire Engines, NDRF Water Extraction Teams).

---

## 6. Database Schema & Object Relational Model

The database is built on SQLAlchemy with automated failover: PostgreSQL (production) with automatic failover to SQLite (`aeroplan_demo.db`) for zero-dependency local demonstration.

```
+-----------------------------------+        +-----------------------------------+
|            emergencies            |        |              cameras              |
+-----------------------------------+        +-----------------------------------+
| id (PK, UUID)                     |        | id (PK, UUID)                     |
| emergency_type (String)           |        | name (String)                     |
| status (verified/false_alarm)     |        | stream_type (webcam/rtsp/file)    |
| confidence (Float)                |        | stream_url (String)               |
| severity (low/med/high/critical)  |        | latitude, longitude (Float)       |
| risk_score (Float)                |        | fps (Float)                       |
| latitude, longitude (Float)       |        | status (idle/running/error)       |
| affected_area_m2 (Float)          |        | last_heartbeat (DateTime)         |
| affected_population_estimate (Int)|        +-----------------------------------+
| reasoning (Text)                  |
| created_at, resolved_at (DateTime)|        +-----------------------------------+
+-----------------+-----------------+        |        assistance_requests        |
                  |                          +-----------------------------------+
                  +---+ 1:N                  | id (PK, UUID)                     |
                      |                      | incident_id (FK -> emergencies)   |
+---------------------+-------------+        | requester_name, contact (String)  |
|             detections            |        | latitude, longitude (Float)       |
| label, confidence, bbox           |        | urgency (critical/high/med/low)   |
+-----------------------------------+        | category (medical/evac/trapped)   |
|               routes              |        | status (pending/assigned/resolved)|
| route_type, algorithm, distance_m |        | responder_id (String)             |
| path_coordinates (JSON)           |        +-----------------------------------+
+-----------------------------------+
|               alerts              |        +-----------------------------------+
| channel, recipient, message       |        |        emergency_resources        |
+-----------------------------------+        +-----------------------------------+
|             agent_logs            |        | id, name, resource_type (String)  |
| agent_name, action, duration_ms   |        | latitude, longitude (Float)       |
+-----------------------------------+        | capacity, current_load (Int)      |
|         incident_timelines        |        | operational_status, contact       |
| stage, agent_name, event_title    |        +-----------------------------------+
+-----------------------------------+
|        scenario_predictions       |        +-----------------------------------+
| scenario_type, wind_speed, radius |        |       responder_assignments       |
| polygon_coordinates (JSON)        |        +-----------------------------------+
+-----------------------------------+        | id, responder_id, responder_name  |
                                             | role, status, assigned_at         |
                                             +-----------------------------------+
```

---

## 7. Security, Privacy & Safety Protocols

1. **Simulated Dispatch Boundary**: Enforces `SIMULATE_ALERTS_ONLY = True`. Real emergency services numbers (112, 911) are never dialed automatically.
2. **Citizen Privacy & Path Traversal Prevention**: Uploaded image filenames are sanitized via `re.sub(r"[^a-zA-Z0-9_.-]", "_", ...)`. Coordinate inputs are strictly validated within $[-90, 90]$ latitude and $[-180, 180]$ longitude.
3. **Transparent Provenance**: Sensor readings are tagged with explicit provenance (`LIVE_OPEN_METEO`, `NASA_FIRMS_VIIRS_NRT`, `OSMNX_LIVE`, `SYNTHETIC_FALLBACK`). Satellite data is explicitly tagged as periodic orbit context, not real-time video.
4. **Pedestrian Ethics**: Detected persons are quantified strictly for population density and civilian welfare review; the system never diagnoses medical condition or injury from bounding boxes alone.

---

## 8. Frontend & Real-Time Gateway Architecture (React + TypeScript + WebSockets)

```mermaid
flowchart LR
    subgraph Browser["Client Browser (Port 3000)"]
        UI_PUB[Public / Citizen Portal<br/>HTML5 Geolocation & Leaflet Map]
        UI_RES[Tactical Responder Command Desk<br/>RBAC Token Gate: RESPONDER-77]
        WS_CLIENT[Auto-Reconnecting WebSocket Client]
        REST_CLIENT[Typed Axios / Fetch REST Client]
    end

    subgraph Vite["Vite Development & Proxy Server"]
        PROXY_API[Proxy: /api -> http://127.0.0.1:8000]
        PROXY_WS[Proxy: /ws -> ws://127.0.0.1:8000]
    end

    subgraph Backend["FastAPI Backend (Port 8000)"]
        WS_MGR[WebSocketConnectionManager<br/>routes_ws.py]
        EP_EMERG[Emergency & Geo APIs<br/>routes_emergency.py]
        EP_CAM[CCTV Ingestion & Streaming<br/>routes_cameras.py]
        EP_RESC[Rescue Triage & Dispatch<br/>routes_rescue.py]
        LG[LangGraph 14-Agent Workflow]
    end

    UI_PUB --> REST_CLIENT
    UI_RES --> REST_CLIENT
    UI_PUB --> WS_CLIENT
    UI_RES --> WS_CLIENT

    REST_CLIENT --> PROXY_API --> EP_EMERG
    REST_CLIENT --> PROXY_API --> EP_CAM
    REST_CLIENT --> PROXY_API --> EP_RESC
    WS_CLIENT --> PROXY_WS --> WS_MGR

    EP_EMERG --> LG
    LG --> WS_MGR
    EP_CAM --> WS_MGR
```

### Component Hierarchy (`frontend/src/`)
- `App.tsx`: Top-level application shell with dark theme tactical header, active portal tab routing (Public Safety vs. Tactical Responder), and global real-time WebSocket connection state.
- `portals/PublicPortal.tsx`:
  - Real browser GPS acquisition via `useGeolocation` (`latitude`, `longitude`, `accuracy`, `captured_at`, `location_source`).
  - Disaster reporting via file drag-and-drop or camera snapshot with immediate incident triggering.
  - Active alert feeds with broadcast banner notifications.
  - Interactive Leaflet map (`components/map/IncidentMap.tsx`) rendering user GPS marker, incident epicenter, concentric Zone A/B/C perimeters, downwind plume cone polygon, Mode A/B/C evacuation routes, safe assembly shelters, hospitals, and field reports.
  - 3-Mode Evacuation Comparison cards (Shortest, Current-Risk, Future-Scenario) with 1-click Google Maps navigation.
  - Citizen distress assistance request submission form (sanitized of sensitive CCTV streams and private officer contact details).
- `portals/ResponderPortal.tsx`:
  - RBAC token gate barrier (`RESPONDER-77` / environment token).
  - 14-Agent pipeline telemetry showing execution status, duration, and output metadata.
  - Live CCTV surveillance grid with camera registration, start/stop/restart controls, FPS, and binary JPEG frame feeds.
  - Civilian assistance triage queue with severity badges and required human commander authorization signoff checkbox before dispatch.
  - 3-Mode Evacuation research benchmark summary and satellite change metrics ($v_{\text{spread}}$, centroid shift).
- `services/websocket.ts`: Robust auto-reconnecting WebSocket client maintaining connection to `/ws/updates` with ping/pong keepalive.
- `services/api.ts`: Fully typed REST client interfacing FastAPI endpoints.
