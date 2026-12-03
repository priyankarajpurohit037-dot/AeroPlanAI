# AeroPlanAI — Complete REST API Documentation

FastAPI base URL: `http://localhost:8000`  
Interactive Swagger UI: `http://localhost:8000/docs`  
ReDoc UI: `http://localhost:8000/redoc`

---

## 1. Emergency Detection & Multi-Agent Execution

### `POST /api/emergency/analyze-upload`
Uploads a disaster scene image or video frame to trigger the 14-agent autonomous pipeline.

- **Content-Type**: `multipart/form-data`
- **Parameters**:
  - `file`: Image file (`.jpg`, `.jpeg`, `.png`, `.webp`, max 20MB)
  - `latitude`: Float (incident latitude, e.g. `12.9716`)
  - `longitude`: Float (incident longitude, e.g. `77.5946`)
  - `user_latitude`: Float (optional citizen position)
  - `user_longitude`: Float (optional citizen position)
  - `travel_mode`: String (`driving` or `walking`, default `driving`)
- **Response**: `200 OK` (Schema: `AgentGraphResult`)
```json
{
  "emergency": {
    "id": "INC-20261123-A1B2",
    "incident_id": "INC-20261123-A1B2",
    "emergency_type": "fire",
    "status": "verified",
    "is_true_emergency": true,
    "confidence": 0.92,
    "severity": "high",
    "risk_score": 82.5,
    "latitude": 12.9716,
    "longitude": 77.5946,
    "affected_area_m2": 1450.0,
    "reasoning": "A verified Fire emergency was confirmed...",
    "scene_summary": "Active visual hazard cues identified: fire, smoke.",
    "detections": [
      { "label": "fire", "confidence": 0.94, "bbox": [120, 80, 410, 380] }
    ],
    "routes": [
      {
        "route_type": "primary",
        "algorithm": "dijkstra",
        "destination_name": "Civil Safe Shelter East",
        "distance_m": 1240.5,
        "estimated_time_min": 2.5,
        "travel_mode": "driving",
        "safety_score": 88.0,
        "safety_status": "SAFE",
        "google_maps_url": "https://www.google.com/maps/dir/..."
      }
    ]
  },
  "reasoning_chain": [ ... ],
  "alerts_dispatched": [ ... ],
  "annotated_image_base64": "/9j/4AAQSkZJRg...",
  "danger_zones": { ... },
  "routes": [ ... ]
}
```

---

### `POST /api/emergency/recalculate-route`
Dynamically recalculates safe evacuation routes avoiding active hazard perimeters and plume corridors when user position or environmental parameters change.

- **Content-Type**: `application/json`
- **Request Body**:
```json
{
  "incident_latitude": 12.9716,
  "incident_longitude": 77.5946,
  "user_latitude": 12.9740,
  "user_longitude": 77.5960,
  "incident_type": "fire",
  "travel_mode": "driving",
  "danger_radius_m": 200.0
}
```
- **Response**: `200 OK` (Schema: `RouteRecalculateResponse`)
```json
{
  "primary_route": { "distance_m": 1150.0, "estimated_time_min": 2.3, "safety_score": 90.0, "safety_status": "SAFE" },
  "alternative_routes": [ ... ],
  "fastest_route": { "strategy": "FASTEST", "distance_m": 980.0 },
  "safest_route": { "strategy": "SAFEST", "distance_m": 1150.0 },
  "recalculated_at": "2026-11-23T01:15:00Z"
}
```

---

### `GET /api/emergency/{incident_id}/timeline`
Retrieves the auditable incident lifecycle timeline events.

- **Response**: `200 OK`
```json
[
  {
    "id": "uuid-...",
    "incident_id": "INC-20261123-A1B2",
    "timestamp": "2026-11-23T01:14:00Z",
    "stage": "confirmed",
    "agent_name": "MultiAgentCoordinator",
    "event_title": "Incident Confirmed",
    "description": "A verified Fire emergency was confirmed with 92% confidence...",
    "metadata_json": { "severity": "high", "risk_score": 82.5, "routes_count": 3 }
  }
]
```

---

### `GET /api/emergency/{incident_id}/scenarios`
Retrieves predictive hazard spread scenario evaluations (Stable, Moderate, Severe).

- **Response**: `200 OK`
```json
[
  {
    "scenario_type": "severe",
    "wind_speed_ms": 12.0,
    "wind_direction_deg": 180.0,
    "projected_radius_m": 420.0,
    "projected_area_m2": 554176.0,
    "estimated_spread_rate_m_min": 4.8,
    "polygon_coordinates": [ [12.9716, 77.5946], ... ]
  }
]
```

---

## 2. Live Camera Management (`/api/cameras`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/cameras` | Lists all registered CCTV, webcam, RTSP, and synthetic streams with status and heartbeat. |
| `POST` | `/api/cameras` | Registers a new surveillance camera source (`CameraCreate`). |
| `GET` | `/api/cameras/{id}` | Retrieves detailed metadata and operational telemetry for a camera. |
| `POST` | `/api/cameras/{id}/start` | Starts background thread worker reading frames from the camera. |
| `POST` | `/api/cameras/{id}/stop` | Stops background thread worker and releases hardware capture handle. |
| `POST` | `/api/cameras/{id}/restart` | Restarts the camera stream worker. |
| `GET` | `/api/cameras/{id}/frame` | Returns the latest captured frame as JPEG binary (`image/jpeg`). |
| `DELETE`| `/api/cameras/{id}` | Deletes camera registration and terminates worker thread. |

---

## 3. Rescue Coordination & Responders (`/api/rescue`)

### `POST /api/rescue/assistance`
Submits a citizen emergency assistance request into the prioritized triage queue.

- **Request Body**:
```json
{
  "requester_name": "Sunita Verma",
  "contact": "+91-9876543210",
  "latitude": 12.9725,
  "longitude": 77.5955,
  "urgency": "critical",
  "category": "trapped",
  "people_count": 2,
  "condition_notes": "Structural debris blocking ground exit."
}
```
- **Response**: `201 Created`

### `GET /api/rescue/assistance`
Lists citizen assistance requests, optionally filtered by `incident_id`, `status_filter`, or `urgency_filter`.

### `POST /api/rescue/responders/assign`
Dispatches an emergency responder unit to an incident or assistance task.

- **Request Body**:
```json
{
  "responder_id": "UNIT-FIRE-01",
  "responder_name": "Mayo Hall HazMat Engine 01",
  "role": "firefighter",
  "assistance_request_id": "uuid-...",
  "notes": "En route with hydraulic cutting gear."
}
```
- **Response**: `201 Created`

### `GET /api/rescue/resources`
Lists regional emergency facilities (hospitals, fire stations, shelters, police stations) with total capacity, current load, and available capacity.

---

## 4. Environmental & System Telemetry

### `GET /api/weather?lat={lat}&lon={lon}`
Returns live meteorology from Open-Meteo with caching and synthetic fallback.

### `GET /api/system-health`
Returns live operational telemetry across all subsystems (Vision, Weather, OSM, Database, Camera).


---

## 5. WebSocket Real-Time Telemetry Gateway

Base URL: `ws://localhost:8000`

### `WS /ws/updates`
Primary full-duplex WebSocket stream for live incident updates, dynamic route recalculations, alert dispatches, and hazard perimeter changes.

- **Initial Handshake Payload**:
```json
{
  "event": "connection_established",
  "data": {
    "message": "Connected to AeroPlanAI Real-Time Emergency Telemetry Gateway",
    "active_clients": 1,
    "channels": ["incident_update", "route_reassessment", "alert_dispatched", "hazard_state"]
  }
}
```

- **Broadcast Event Types**:
  - `incident_update`: Broadcast upon incident detection or lifecycle state change. Contains emergency payload, primary route, routing modes, danger zones, and scenarios.
  - `route_reassessment`: Broadcast when dynamic reassessment agent flags a trigger (citizen movement, wind shift, route degradation, satellite hazard growth).
  - `alert_dispatched`: Broadcast when notification agent dispatches a simulated alert channel.
  - `pong`: Keepalive response to client `{"action": "ping", "timestamp": ...}`.

### `WS /ws/cameras/{camera_id}`
Dedicated WebSocket stream for live frame alerts and status changes for a specific surveillance camera.

---

## 6. Real HTML5 Geolocation Telemetry

### `POST /api/emergency/capture-geolocation`
Records high-accuracy browser geolocation telemetry without hardcoded demo coordinate fallbacks.

- **Request Body**:
```json
{
  "latitude": 12.9716,
  "longitude": 77.5946,
  "accuracy": 14.5,
  "altitude": null,
  "heading": null,
  "speed": null,
  "location_source": "browser_html5_geolocation",
  "captured_at": "2026-11-24T00:10:00.000Z"
}
```
- **Response**: `200 OK` (Schema: `GeolocationCaptureOut`)

### `GET /api/emergency/latest-geolocation`
Retrieves the most recent verified browser geolocation telemetry capture.
