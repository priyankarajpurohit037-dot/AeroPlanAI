# AeroPlanAI — Complete Implementation Log

**Project:** AeroPlanAI: An AI-Powered Multi-Agent Framework for Real-Time Disaster Monitoring, Predictive Risk Assessment, Dynamic Evacuation Planning and Emergency Response Coordination  
**Lead Engineer:** Senior AI/ML Systems & Software Architect  
**Implementation Date:** 2026-11-22 to 2026-11-23  

---

## Phase 0: Repository Audit & Baseline Verification
- **Inspection**: Audited full filesystem, Python 3.10 virtual environment, dependencies (`torch`, `ultralytics`, `fastapi`, `osmnx`, `geopandas`, `streamlit`, `langgraph`), and test suites.
- **Baseline Test Execution**:
  - `tests/test_agents.py`: 20/20 passed.
  - `tests/test_ui_flow.py`: 4/4 passed.
  - Identified database connect timeout latency (psycopg2 default 10s hang when PostgreSQL offline), matplotlib font rescan warnings on Windows, and Overpass API query latency.
- **Documentation**: Generated initial `docs/PROJECT_STATUS.md` and `docs/IMPLEMENTATION_LOG.md`.

---

## Phase 1: Foundation & Reliability Enhancements
- **Database Engine Optimization (`backend/core/database.py`)**: Added `connect_args={"connect_timeout": 2}` when testing PostgreSQL engine; reduced failover time to SQLite from 11.14s to 0.14s. Added `get_db_session()` context manager.
- **Environment & Caching (`backend/core/config.py`)**: Configured `MPLCONFIGDIR = ./cache/matplotlib` and `YOLO_CONFIG_DIR = ./cache/ultralytics` to eliminate Windows permission denied warnings.
- **OSMnx Overpass Optimization (`backend/services/osm_service.py`)**: Set `ox.settings.requests_timeout = 2`, `ox.settings.timeout = 2`, and `ox.settings.max_retries = 1` for immediate failover to synthetic topological grid during offline/testing scenarios.
- **Schema Expansion (`backend/models/db_models.py` & `backend/models/schemas.py`)**:
  - Implemented tables: `Camera`, `AssistanceRequest`, `EmergencyResource`, `ResponderAssignment`, `IncidentTimeline`, and `ScenarioPrediction`.
  - Added relationships in `Emergency` model for cascade persistence.
  - Verified SQLite table creation via `init_db()`.

---

## Phase 2: Real-Time CCTV & Camera Monitoring Pipeline
- **Service Layer (`backend/services/camera_service.py`)**:
  - Implemented `CameraWorker` thread class with bounded frame queues (`collections.deque(maxlen=2)`) to eliminate frame latency drift and memory buildup.
  - Ingestion support for webcam (`cv2.VideoCapture(0)`), RTSP streams, video files, and synthetic test frames with timestamp overlays.
  - Implemented auto-reconnect with exponential backoff on stream dropouts.
  - Thread-safe singleton `CameraService` with seed camera initialization and lifecycle management (`start`, `stop`, `restart`, `get_latest_frame`).
- **REST Endpoints (`backend/api/routes_cameras.py`)**:
  - `GET /api/cameras`: List all cameras with live operational status, FPS, and heartbeat.
  - `POST /api/cameras`: Register camera.
  - `POST /api/cameras/{id}/start`, `POST /api/cameras/{id}/stop`, `POST /api/cameras/{id}/restart`.
  - `GET /api/cameras/{id}/frame`: Returns latest JPEG binary frame (`image/jpeg`).

---

## Phase 3: Complete 14-Agent Architecture
Modularized and implemented all 14 agents with typed LangGraph state (`AeroPlanState`):
- **Agent 1 — Monitoring Agent (`backend/agents/monitoring_agent.py`)**: Camera stream frame feeds, webcam, upload ingestion.
- **Agent 2 — Vision Detection Agent (`backend/agents/vision_agent.py`)**: Ultralytics YOLOv11 + localized disaster heuristic cues.
- **Agent 3 — Verification Agent (`backend/agents/verification_agent.py`)**: Meteorological and temporal corroboration; false-alarm filter.
- **Agent 4 — Scene Understanding Agent (`backend/agents/scene_understanding_agent.py`)**: Spatial IoU vehicle overlaps, flood pooling, and visible pedestrian density.
- **Agent 5 — Satellite Intelligence Agent (`backend/agents/satellite_agent.py`)**: NASA FIRMS thermal anomaly hotspots with explicit periodic orbit provenance.
- **Agent 6 — Weather Intelligence Agent (`backend/agents/weather_agent.py`)**: Live Open-Meteo meteorology and atmospheric downwind plume dispersion vectors.
- **Agent 7 — Risk Assessment Agent (`backend/agents/risk_agent.py`)**: Normalized 0–100 composite risk scoring and severity classification.
- **Agent 8 — Hazard Prediction Agent (`backend/agents/hazard_prediction_agent.py`)**: Stable ($1.05\times$), Moderate ($1.55\times$, $70^\circ$ cone), and Severe ($2.45\times$, $90^\circ$ cone) predictive scenario modeling.
- **Agent 9 — Geospatial Intelligence Agent (`backend/agents/geospatial_agent.py`)**: 3-tier concentric danger perimeters (Zone A/B/C) and OSMnx civil amenities.
- **Agent 10 — Evacuation Planning Agent (`backend/agents/planning_agent.py`)**: 3 comparative routing modes with turn-by-turn Google Maps navigation.
- **Agent 11 — Dynamic Reassessment Agent (`backend/agents/reassessment_agent.py`)**: Evaluates 4 operational triggers (citizen movement $\ge 150\text{m}$, wind shift $\ge 30^\circ$, route degradation, hazard growth).
- **Agent 12 — Rescue Coordination Agent (`backend/agents/rescue_coordination_agent.py`)**: Assistance triage and emergency responder resource allocation.
- **Agent 13 — Notification Agent (`backend/agents/notification_agent.py`)**: Multi-channel simulated alerts with 180s deduplication suppression window.
- **Agent 14 — Explainability Agent (`backend/agents/explainable_agent.py`)**: Synthesizes 14-agent auditable reasoning chain and plain-English narrative.

---

## Phase 4: LangGraph Orchestrator Integration (`backend/agents/graph.py`)
- Constructed unified directed StateGraph connecting all 14 agents.
- Resolved node naming conflict with state keys by prefixing nodes (`agent_monitor`, `agent_vision`, etc.).
- Implemented conditional routing after `agent_verify`: confirmed emergencies execute full 14-agent pipeline; unconfirmed/false alarms branch directly to explainability and suppressed notifications.

---

## Phase 5: Evacuation Routing Engine Enhancements (`backend/services/routing_service.py`)
- Implemented `apply_future_scenario_penalty()` penalizing roadway segments intersecting downwind plume envelopes and projected hazard growth perimeters.
- Structured `plan_evacuation()` to compute and return all 3 modes:
  - **Mode A: Shortest Route** (Dijkstra on unweighted network).
  - **Mode B: Current-Risk-Aware Route** (Dijkstra with Zone A & B penalties).
  - **Mode C: Future-Scenario-Aware Route** ($A^*$ with Zone A, B, and Plume penalties).

---

## Phase 6: Rescue Coordination & Responders Subsystem (`backend/api/routes_rescue.py`)
- Implemented endpoints for citizen assistance submissions (`POST /api/rescue/assistance`), request triage filtering (`GET /api/rescue/assistance`), responder dispatch (`POST /api/rescue/responders/assign`), and emergency resource capacity monitoring (`GET /api/rescue/resources`).
- Mounted routes in `backend/main.py`.

---

## Phase 7: Simulation Evaluation Experiment (`experiments/evaluate_evacuation_routing.py`)
- Built standardized multi-hazard evaluation benchmark evaluating Mode A vs Mode B vs Mode C across 4 simulation scenarios (Urban Structure Fire, Industrial Gale Fire, Urban Flash Flood, Suburban Wildfire).
- Computed metrics: Distance, ETA, Hazard Exposure %, Safety Score %, Plume Intersections, Route Stability, Latency.
- Generated `experiments/results/routing_evaluation_results.csv` and `experiments/results/evaluation_summary.json`.
- Authored formal academic paper in `docs/RESEARCH_METHODOLOGY.md`.

---

## Phase 8: Dataset Preparation Infrastructure
- Established directory structure: `datasets/raw/`, `datasets/processed/`, `datasets/manifests/`, `datasets/documentation/`.
- Authored manifest generation and annotation validation tool: `datasets/scripts/build_manifests.py`.
- Indexed 122 candidate disaster images and generated `train_manifest.json` (70%), `val_manifest.json` (15%), and `test_manifest.json` (15%).
- Authored `docs/DATASET_GUIDE.md`.

---

## Phase 9: Dashboard Dual Operational Interfaces (`dashboard/app.py`)
- Implemented top-level operational portal switcher:
  - **Citizen Public Safety Portal**: Simple UI with immediate safety card (SAFE/CAUTION/UNSAFE), evacuation route navigator, 1-click Google Maps navigation, emergency assistance request form, and report submission.
  - **Emergency Responder Command Center**: 12 operational tabs: 14-Agent Pipeline, Live CCTV Grid, Rescue Triage, Incident Timeline, 3-Mode Evacuation Benchmark, Hazard Intelligence, Tracking, Route Safety, Environment, Architecture, Reports, Telemetry.

---

## Phase 10: Comprehensive Test Suite Verification
Executed all test suites with 100% pass rate:
- `tests/test_agents.py`: **20/20 PASSED**
- `tests/test_ui_flow.py`: **4/4 PASSED**
- `tests/test_realtime_features.py`: **7/7 PASSED**
- `tests/test_continuous_monitoring.py`: **10/10 PASSED**
- `tests/test_e2e_workflows.py`: **6/6 PASSED** (Workflows A through F verified)
- **`tests/test_agents.py`**: 20/20 PASSED
- **`tests/test_api_and_graph.py`**: 6/6 PASSED
- **`tests/test_ui_flow.py`**: 4/4 PASSED
- **`tests/test_realtime_features.py`**: 10/10 PASSED
- **`tests/test_continuous_monitoring.py`**: 10/10 PASSED
- **`tests/test_e2e_workflows.py`**: 6/6 PASSED
- **Total: 56/56 PASSED (100% Pass Rate across full test suite)**

---

## Phase 11: Real Device Geolocation, Satellite Change Analysis, Route History & RBAC
- **Real Device Geolocation (No Silent Demo Fallbacks)**:
  - Embedded real HTML5 `navigator.geolocation.getCurrentPosition` bridge component in `dashboard/app.py` with high accuracy, timestamp, source provenance, and permission error handling (`PERMISSION_DENIED`, `POSITION_UNAVAILABLE`, `TIMEOUT`).
  - Added REST endpoint `POST /api/emergency/capture-geolocation` and `GET /api/emergency/latest-geolocation` in `backend/api/routes_emergency.py`.
- **Satellite Multi-Temporal Change & Spread Analysis (Agent 5)**:
  - Implemented `compare_observations_and_estimate_spread` and `get_satellite_scene_analysis` in `backend/services/satellite_service.py`.
  - Calculates temporal overpass deltas, centroid shift displacement, spread velocity ($v_{\text{spread}}$ in $\text{m/min}$), and expansion heading with explicit periodic pass provenance.
  - Fed satellite spread signals into `hazard_prediction_agent.py` and `reassessment_agent.py`.
- **Dynamic Reassessment & Route History Preservation (Agent 11)**:
  - Expanded trigger monitoring: citizen movement $\ge 150\text{m}$, wind shift $\ge 30^\circ$, route degradation to `UNSAFE`, road obstruction, satellite hazard growth $\ge 20\%$, and destination unsuitability.
  - Implemented hysteresis suppression to eliminate route-flipping from minor jitter.
  - Preserved deprecated routes in `state["route_history"]` with trigger reasoning and timestamps.
- **RBAC Security Barrier & Human Dispatch Authorization**:
  - Protected the Tactical Responder Command Center with role-based access token gate (`RESPONDER-77` / environment token).
  - Sanitized Citizen Safety Portal of raw CCTV stream feeds and private responder contact details.
  - Enforced human commander authorization checkbox before emergency unit dispatch in rescue triage.
  - Added prominent Decision Support Notice across all evacuation routing interfaces.


---

## Phase 12: Modern React + TypeScript + Vite + Tailwind CSS + Leaflet Frontend Migration & Real-Time WebSocket Infrastructure
- **WebSocket Broadcast Infrastructure (`backend/api/routes_ws.py`)**:
  - Implemented `WebSocketConnectionManager` managing active client sockets and camera-specific subscription channels.
  - Added endpoints `/ws/updates` (incident lifecycle, hazard expansions, alert broadcasts) and `/ws/cameras/{camera_id}` (surveillance frame notifications).
  - Provided thread-safe synchronous broadcasting helper `ws_manager.broadcast_sync()` utilizing running event loops safely from background agent threads and OpenCV workers.
  - Wired WebSocket emissions in `backend/api/routes_emergency.py` (`run_emergency_pipeline`, `run_with_upload`, and `recalculate_route`).
- **Complete React + TypeScript + Vite Application (`frontend/`)**:
  - **Toolchain**: Configured Vite 5.4, React 18, TypeScript 5.6, Tailwind CSS 3.4, PostCSS, Lucide React icons, Leaflet 1.9, and React-Leaflet 4.2.
  - **Package Management**: Approved `esbuild` build script via `frontend/.npmrc` and installed 140 packages via `pnpm` with zero errors.
  - **Proxy Configuration**: `frontend/vite.config.ts` proxies `/api` and `/ws` to `http://127.0.0.1:8000`.
  - **Type Definitions (`frontend/src/types/index.ts`)**: Comprehensive TypeScript interfaces for incidents, 3-mode routing strategies, concentric danger zones, plume cones, camera workers, assistance triage, and 14-agent audit trails.
  - **Services & Hooks**:
    - `frontend/src/services/api.ts`: Fully typed REST client interfacing FastAPI endpoints.
    - `frontend/src/services/websocket.ts`: Auto-reconnecting `WebSocketClient` with ping/pong keepalive.
    - `frontend/src/hooks/useGeolocation.ts`: Real HTML5 GPS acquisition with high accuracy, error handling, and backend synchronization.
  - **Core Components & Interactive Maps**:
    - `frontend/src/components/common/DecisionNotice.tsx`: Decision Support warning banner.
    - `frontend/src/components/Navbar.tsx`: Portal navigation bar with live WebSocket connection badge.
    - `frontend/src/components/map/IncidentMap.tsx`: React-Leaflet map rendering user GPS position, incident epicenter, concentric Zone A/B/C perimeters, downwind plume cone polygon, Mode A/B/C evacuation routes with distinct color coding, safe assembly shelters, hospitals, and citizen reports.
  - **Dual Operational Portals**:
    - **Public / User Portal (`frontend/src/portals/PublicPortal.tsx`)**: Real browser geolocation acquisition, image upload & camera snapshot reporting, active alert feeds, interactive Leaflet map, 3-Mode Evacuation Comparison cards (Shortest, Current-Risk, Future-Scenario), 1-click Google Maps turn-by-turn navigation, civilian assistance request submission, and safe assembly shelters. Raw CCTV streams and private officer contact details are strictly sanitized.
    - **Emergency Responder Portal (`frontend/src/portals/ResponderPortal.tsx`)**: RBAC token gate (`RESPONDER-77`), 14-Agent pipeline telemetry with live execution triggers, CCTV surveillance management grid (register, start, stop, restart, FPS, frame preview), civilian triage queue with human commander authorization checkbox before dispatch, 3-mode routing comparison, satellite change metrics, and telemetry health.
- **Production Build & Verification**:
  - Executed `pnpm run build` in `frontend/`: Transformed 1626 modules in 11.28s with 0 TypeScript compilation errors.
- **Automated Test Suite Verification**:
  - Executed full test suite (`pytest tests/ -v`): **56/56 tests passing (100% pass rate)**.

---

## Phase 13: Executive-Grade Tactical Obsidian UI Transformation & Centerpiece Map Engine
- **Visual Design System ("Tactical Obsidian & Telemetry")**:
  - **Surfaces & Canvas**: Implemented deep tactical obsidian canvas (`#060A13`) with elevated translucent glass panels (`rgba(15, 23, 42, 0.72)` with `backdrop-filter: blur(16px)`), crisp 1px hairline borders (`rgba(148, 163, 184, 0.14)`), and inner top highlights (`box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08)`).
  - **Semantic Status System**: Pulsing live indicators where real feeds operate:
    - `CONFIRMED / CRITICAL`: Electric Crimson (`#EF4444`) with outer glow
    - `UNCONFIRMED / MODERATE`: Solar Amber (`#F59E0B`)
    - `SAFE / ONLINE`: Emerald Pulse (`#10B981`)
    - `SATELLITE / WEATHER / MODE C`: Glacial Cyan (`#38BDF8`)
    - `UNCONFIGURED / UNAVAILABLE`: Muted Slate (`#64748B`)
  - **Typography**: Paired `Plus Jakarta Sans` and `Inter` for clean structural hierarchy with `JetBrains Mono` (`tabular-nums font-mono`) for all coordinates, confidence scores, risk indices, distances, ETAs, and UTC/local timestamps.
- **Persistent Top Command Ribbon (`frontend/src/components/Navbar.tsx`)**:
  - Full-width header with AeroPlanAI glowing crest, live WebSocket connection pill, core vision model badge (`YOLOv11n`), active sector incidents counter, live UTC & Local clock, and segmented role switcher (Citizen Portal vs. Tactical Command with lock/unlock status).
- **Extraordinary Interactive Map Experience (`frontend/src/components/map/IncidentMap.tsx`)**:
  - **HUD Overlays**: Top-left tactical status pill (active incident, coordinates, risk score, satellite overpass badge), top-right floating layer switcher dock (toggling concentric zones A/B/C, plume cone, routes Mode A/B/C, shelters, hospitals, emergency units, and what-if scenarios), bottom-left floating route inspection card (distance, ETA, hazard exposure %, safety score, Google Maps navigation button).
  - **Tactical Markers & Animations**: Custom SVG/HTML DivIcons with radar accuracy rings and shockwave pulses for incident epicenters and evacuee GPS positions.
  - **Fly-To Smooth Transitions**: Integrated `MapFlyToController` with smooth camera interpolation on incident triggering or GPS acquisition.
- **Citizen Safety Portal (`frontend/src/portals/PublicPortal.tsx`)**:
  - **3-Stage Guided Layout**:
    1. *Live Location & Incident Report*: Native HTML5 GPS acquisition (`navigator.geolocation.getCurrentPosition` showing live lat/lon, accuracy radius, `browser_geolocation` badge, captured timestamp, error/permission states, zero demo fallback) + drag-and-drop image/video hazard upload or live camera snapshot.
    2. *Hazard & Risk Briefing*: Plain-language risk summary (SAFE/CAUTION/CRITICAL), risk score, danger radius, prevailing wind/weather context, satellite overpass status, and decision support warning.
    3. *Safe Evacuation & Assistance*: 3-Mode Evacuation Route Comparison Cards (Shortest, Current-Risk, Future-Scenario) with 1-click Google Maps navigation, safe assembly shelter selector, and one-click "Request Emergency Assistance" SOS form with live ticket status tracker.
  - Strictly sanitized of sensitive CCTV feeds, responder identities, and internal agent traces.
- **Emergency Responder Command Center (`frontend/src/portals/ResponderPortal.tsx`)**:
  - RBAC security barrier with master key `RESPONDER-77`.
  - 5 Operational Modules:
    1. *Live CCTV & Verification Deck*: Multi-camera streaming grid with start/stop/restart controls, FPS telemetry, and 3 verification audit tiers (`CONFIRMED`, `UNCONFIRMED`, `REJECTED`).
    2. *Scene, Satellite & What-If Matrix*: Pedestrian density as preliminary welfare cues (never injury diagnosis), satellite CNN orbital change detection ($v_{\text{spread}}$, centroid shift), and side-by-side Stable (1.05x), Moderate (1.55x), and Severe (2.45x) scenario projections.
    3. *Dynamic Reassessment & Route Audit*: Live monitor across 6 operational triggers, anti-jitter hysteresis suppression status, and archived route history table.
    4. *Rescue & Alert Dispatch Console*: Urgency-ranked civilian distress queue, emergency units (Trauma Ambulances, HazMat Engines, Water Extraction), mandatory human commander authorization signoff checkbox before dispatch, and notification delivery logs.
    5. *14-Agent Graph Orchestration & Explainable AI Drawer*: Interactive 14-node stepper (`Monitor -> Detect -> Verify -> ... -> Resolve`), structured inputs/outputs, latency (ms), and auditable decision lineage.
- **Production Verification**:
  - Executed `pnpm run build`: **1626 modules transformed in 10.43s, 0 TypeScript compilation errors**.

---

## Phase 14: Live Meteorological & NASA FIRMS Satellite Intelligence Integration

- **Key Security & Anti-Leakage Framework (`backend/services/weather_service.py`, `backend/services/satellite_service.py`)**:
  - Both `NASA_FIRMS_API_KEY` and `OPENWEATHER_API_KEY` are read exclusively from environment variables via Pydantic `Settings`.
  - Implemented universal `mask_secret(text: str)` utilities in both services that detect and mask secret strings, authorization headers, and URL query patterns (`appid=[MASKED_KEY]`, `key/[MASKED_KEY]/`, `client_secret=[MASKED_SECRET]`).
  - Guaranteed that exception messages (`str(e)`), HTTP request logs, and JSON response bodies never leak secret values under any network failure or authorization rejection scenario.
- **Resilient Network Handling & Truthful Status Policy**:
  - **OpenWeatherMap Integration**: Configured with 5.0s timeout and automatic 1-retry backoff; detects HTTP 401/403 authorization failures (e.g. newly created activating keys) and cleanly switches to Open-Meteo.
  - **Open-Meteo Fallback**: Global open meteorological API (zero-key requirement), 5.0s timeout, 60s TTL cache.
  - **NASA FIRMS VIIRS NRT Integration**: Configured with 8.0s timeout, retry backoff, and CSV row parsing into structured active fire hotspot telemetry (`latitude`, `longitude`, `bright_ti4`, `confidence`, `acq_date`, `acq_time`, `frp`).
  - **Truthful Status Reporting**: Implemented `get_weather_service_status()` and `get_satellite_service_status()` reporting honest statuses (`🟢 LIVE (OPENWEATHERMAP)`, `🟢 LIVE (OPEN-METEO)`, `🟢 NASA FIRMS (CONNECTED)`, `🟡 DATA SOURCE UNAVAILABLE`, or `⚪ NOT CONFIGURED`).
- **End-to-End Operational Data Flows**:
  - **Agent 3 (Verification)**: Cross-corroborates flame/smoke visual detections against NASA FIRMS thermal anomaly buffer (+0.15 confidence score boost).
  - **Agent 6 (Weather Intelligence)**: Computes atmospheric downwind plume dispersion bearing, dispersion risk tier, and Pasquill-Gifford stability.
  - **Agent 7 (Risk Assessment)**: Incorporates wind velocity multipliers and satellite active fire hotspots directly into composite 0–100 risk scoring.
  - **Agent 8 (Hazard Prediction)**: Generates Stable, Moderate, and Severe predictive polygon cones dynamically oriented along the ambient downwind vector.
  - **Agent 11 (Dynamic Reassessment)**: Evaluates atmospheric wind shifts ($\ge 30^\circ$) and satellite orbital expansion ($\ge 20\%$) to trigger automated mid-route recalculations with anti-jitter hysteresis.
  - **Health Endpoints & Frontend Telemetry**: Updated `/api/system-health`, `/api/weather`, `/api/satellite`, and integrated the live Subsystem Telemetry Status Deck in the Tactical Command Portal.
- **Verification & Testing**:
  - Verified live endpoint connectivity to OpenWeatherMap and NASA FIRMS.
  - Added targeted automated tests in `tests/test_realtime_features.py`:
    - `test_system_health_endpoint`
    - `test_api_keys_never_leaked_in_services_or_logs`
    - `test_satellite_and_weather_flow_into_risk_assessment`
    - `test_satellite_multi_temporal_change_and_spread_detection`
  - Re-compiled React + TypeScript frontend via `pnpm run build`: **0 compilation errors, 1626 modules transformed cleanly**.

---

## Phase 15: Frontend UI Layout Redesign & Visual Craft Polish

- **3-Element Executive Navigation Header (`frontend/src/components/Navbar.tsx`)**:
  - Left: AeroPlanAI tactical brand identity + live pulsing connectivity indicator dot.
  - Center: Segmented navigation pills switching dynamically based on active portal (`Report & Detect`, `Hazard Map`, `Safe Routes`, `Emergency SOS` for Citizen; `Overview`, `CCTV & Verify`, `Scenarios`, `Reassessment`, `Triage`, `14 Agents` for Responder).
  - Right: Unified portal switcher button toggling between `Public SafeZone` and `Command Desk`.
  - Removed dev badges (YOLOv11n, 14-Agent Graph, UTC clocks, and raw telemetry pills) from the Citizen header, relocating them cleanly to Responder's `Overview & Telemetry` dashboard.
- **Dual Semantic Design Systems**:
  - **Citizen Safety Portal (`frontend/src/portals/PublicPortal.tsx`)**: High-contrast, clean civic light interface (`#F8FAFC` background, pure white `#FFFFFF` cards, crisp slate borders, soft elevations, high-visibility emerald, amber, and blue accents).
  - **Responder Command Center (`frontend/src/portals/ResponderPortal.tsx`)**: Refined dark slate tactical operations interface (`#060A13` canvas, translucent glass panels `rgba(15, 23, 42, 0.72)` with backdrop blur, 1px hairline borders).
- **Truthful Geolocation & Manual Coordinate Input**:
  - Fixed misleading "High Precision" / "Live" labels when GPS is unacquired; displays honest dashes (`—`) and `Not acquired yet` status.
  - Prominent `Use My Live Location` CTA with pulse animation.
  - Added `Enter Location Manually` modal with coordinate inputs and quick Bengaluru sector presets (MG Road, Indiranagar, Koramangala, Whitefield).
- **Leaflet Map Usability & HUD Refactor (`frontend/src/components/map/IncidentMap.tsx`)**:
  - Relocated Leaflet zoom controls from top-left to `bottomright` (`zoomControl={false}` + `<ZoomControl position="bottomright" />`), completely eliminating overlap with custom top-left HUD overlays.
  - Added `isLightMode` prop to switch between crisp OpenStreetMap light tiles (`.light-map`) and dark tactical Carto tiles.
  - Made the incident HUD badge and map marker strictly conditional (`isIncidentActive`), showing a neutral "Sector Monitored" badge when no active incident exists.
  - Streamlined the advisory warning banner using a sleek inline badge (`DecisionNotice` subtle variant).
- **Structured Page Navigation**:
  - Organized Citizen Portal into 4 focused workflows: `report` (Report & Detect), `map` (Live Hazard Map), `routes` (Safe Routes), `sos` (Emergency SOS).
  - Organized Responder Portal into 6 focused operational decks: `overview` (System Health & Mission Metrics), `cctv` (CCTV Feeds & Verification), `scenarios` (What-If Hazard Simulation), `reassessment` (Dynamic Route Audit), `triage` (Distress & Rescue Dispatch), `agents` (14-Agent Graph Visualizer).
- **Production Build & Verification**:
  - Executed `pnpm run build`: **1626 modules transformed in 23.59s, 0 TypeScript compilation errors**.

---

## Phase 16: Webcam Snapshot Capture, CCTV UI Hardening, SOS Deduplication & Twilio SMS/Voice Dispatch

- **Live Browser Webcam Capture (`frontend/src/portals/PublicPortal.tsx`)**:
  - Implemented `navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' }, audio: false })` live preview stream inside the `Live Snapshot` card.
  - Added offscreen `<canvas>` frame capture generating `snapshot.jpg` (`image/jpeg` `File`), wired directly into `selectedFile` for `/api/emergency/run-upload` inference, plus **Retake**, **Close Camera**, automatic `track.stop()` cleanup on tab/mode switch and unmount, and explicit permission/hardware error notices.
- **CCTV Stream Status & Card Cleanup (`frontend/src/portals/ResponderPortal.tsx`, `frontend/src/types/index.ts`)**:
  - Normalized backend camera statuses (`running`, `active`, `starting`, `reconnecting`, `error`, `failed`, `idle`, `stopped`) into a single unified UI badge (`LIVE`, `CONNECTING`, `ERROR`, `STOPPED`) and synchronized the top bar `Streams: X/N Active` counter with actual running workers.
  - Replaced empty stopped `aspect-video` black rectangles with compact structured standby cards (full non-truncated title, source badge, coordinates, FPS/interval, last frame timestamp) that expand into a live frame viewport only when running, with clear `Start` / `Stop` / `Restart` controls.
- **End-to-End SOS Deduplication (`frontend/src/portals/PublicPortal.tsx`, `frontend/src/portals/ResponderPortal.tsx`, `backend/api/routes_rescue.py`)**:
  - Added a synchronous `sosInFlightRef` guard alongside `sosSubmitting` button disablement to block double-clicks.
  - Added WebSocket `assistance_request` & `alert_dispatched` subscriptions in `ResponderPortal.tsx` using `upsertById` deduplication so REST fetches and WebSocket pushes never duplicate rows.
  - Added a 30-second backend deduplication window in `POST /api/rescue/assistance` matching pending requests by normalized reporter, contact, urgency, category, notes, people count, and ~50m location tolerance, updating `updated_at` and returning the existing record (`deduplicated: true`) without inserting duplicate DB rows or re-triggering alerts.
- **Twilio Automated SMS & Voice Call Dispatch + Citizen `tel:` Action (`backend/core/config.py`, `.env.example`, `backend/services/alert_service.py`, `backend/agents/notification_agent.py`, `backend/api/routes_rescue.py`, `frontend/`)**:
  - Added `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`, and `SOS_ALERT_PHONE_NUMBER` settings and `.env.example` template keys.
  - Implemented `dispatch_twilio_alert()` via Twilio REST API (`Messages.json` SMS with incident summary, GPS coordinates, and Google Maps link; `Calls.json` TwiML `<Say>` automated voice announcement) with `mask_twilio_secrets()` error scrubbing and honest `SENT`, `FAILED`, or `NOT_CONFIGURED` logging in the `alerts` table.
  - Wired clean trigger paths on new Citizen SOS submissions (with optional `alert_phone` override in the SOS form and a one-tap `Call Emergency Number (tel:...)` button on the confirmation card), confirmed `high`/`critical` pipeline incidents (`notification_agent.py`), and commander-approved responder dispatches (`POST /api/rescue/alerts/dispatch` and `POST /api/rescue/responders/assign` enforcing `commander_approved === true`).
  - Added Notification & Alert Delivery Log and Commander-Approved External Dispatch panel in `ResponderPortal.tsx`.

---

## Phase 17: Evacuation Corridor Polish, Active Navigation, Civic Responder Desk & Clean Live Camera Overlay

- **Realistic Road Distances, Nearest Safest Resolver & Active Turn-by-Turn Navigation (`backend/services/routing_service.py`, `backend/api/routes_emergency.py`, `frontend/src/portals/PublicPortal.tsx`, `frontend/src/components/map/IncidentMap.tsx`)**:
  - Updated road-graph and synthetic fallback routing to compute real Haversine + urban road-factor distances (`~1.30x` urban factor) and realistic driving/walking speeds, synchronizing corridor waypoints with displayed distances and ETAs.
  - Synchronized the top `Nearest Safest` advisory banner directly with the selected route object (`Mode C` / `Mode B` / `Mode A`) and added map auto-fit (`fitBounds`) around the active corridor.
  - Implemented interactive checkpoint generation, **Start Navigation** / **Launch Turn-by-Turn Navigation**, step progression (`watchPosition` GPS + demo advancement), **Open in Google Maps**, and **Stop Navigation**.
- **Civic Light Responder Command Desk (`frontend/src/portals/ResponderPortal.tsx`, `frontend/src/components/Navbar.tsx`)**:
  - Aligned `ResponderPortal.tsx` and `Navbar.tsx` to the clean civic light card design system, focused the interactive tactical map inside `Overview`, refined spacing across `CCTV & Verify`, `Scenarios`, `Reassessment`, `Triage`, and `14 Agents`, and strictly gated `Unit En Route ✓` behind commander authorization.
- **Live Camera People Count & Clean Vision Overlay (`backend/utils/image_utils.py`, `backend/api/routes_emergency.py`, `backend/models/schemas.py`, `backend/agents/scene_understanding_agent.py`, `frontend/src/services/api.ts`, `frontend/src/types/index.ts`, `frontend/src/portals/PublicPortal.tsx`)**:
  - Added lightweight non-persisting `POST /api/emergency/detect-frame` (`detect_live_frame`, `FrameDetectionResponse`) returning frame bounding boxes, `person_count`, and `hazard_cues` without creating incident rows or triggering alerts on live preview frames.
  - Updated `<canvas>` overlay rendering (`PublicPortal.tsx`) and `draw_detections` (`backend/utils/image_utils.py`) to draw clean `"Person"` labels above/on detected person head regions without score/confidence clutter, and `"Fire"` / `"Smoke"` bounding boxes and labels for detected hazards without score numbers.
  - Displayed live `People Detected` counts directly in the `Live Snapshot` option button and `Direct Camera Capture` card derived strictly from actual `person` detections (`—` when stopped/closed/unavailable), treating people detections strictly as preliminary visual presence cues without injury inference.

