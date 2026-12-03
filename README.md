# 🚨 AeroPlanAI

**An AI-Powered Multi-Agent Framework for Real-Time Disaster Monitoring, Predictive Risk Assessment, Dynamic Evacuation Planning, and Emergency Response Coordination**

AeroPlanAI is an integrated, production-grade disaster intelligence and civil safety platform. It combines **Agentic AI (LangGraph 14-Agent Architecture)**, **Computer Vision (Ultralytics YOLOv11 + Disaster Heuristics)**, **Real-Time CCTV Stream Pipelines**, **Atmospheric Downwind Plume Modeling**, **Geospatial Intelligence (OSMnx & NetworkX)**, and **Dynamic Evacuation Routing** into a unified autonomous operations system.

AeroPlanAI connects every phase of disaster response into a continuous lifecycle:

$$\textbf{Monitor} \longrightarrow \textbf{Detect} \longrightarrow \textbf{Verify} \longrightarrow \textbf{Understand} \longrightarrow \textbf{Assess Risk} \longrightarrow \textbf{Predict} \longrightarrow \textbf{Plan Evacuation} \longrightarrow \textbf{Coordinate} \longrightarrow \textbf{Reassess} \longrightarrow \textbf{Resolve}$$

---

## 🌟 Core Architectural Innovations

### 1. 🤖 14-Agent Coordinated Intelligence Workflow (LangGraph)
Unlike naive computer vision systems that run standalone detectors on single frames, AeroPlanAI orchestrates **14 specialized autonomous agents** communicating over typed state:

```
[Agent 1: Monitoring] -> [Agent 2: Vision Detection] -> [Agent 3: Verification]
                                                             |
                 +-------------------------------------------+-----------------------------------+
                 | (Confirmed Emergency)                                                         | (False Alarm / Benign)
                 v                                                                               v
     [Agent 4: Scene Understanding]                                                  [Agent 14: Explainability]
                 |                                                                               |
     [Agent 5: Satellite Intelligence]                                                           v
                 |                                                                   [Agent 13: Notification]
     [Agent 6: Weather Intelligence]                                                             |
                 |                                                                               v
     [Agent 7: Risk Assessment]                                                                 END
                 |
     [Agent 8: Hazard Prediction (Stable / Moderate / Severe)]
                 |
     [Agent 9: Geospatial Intelligence (Concentric Zones & Infrastructure)]
                 |
     [Agent 10: Evacuation Planning (3-Mode Comparative Routing)]
                 |
     [Agent 11: Dynamic Reassessment (Movement & Wind Shift Triggers)]
                 |
     [Agent 12: Rescue Coordination (Triage & Responder Dispatch)]
                 |
     [Agent 14: Explainability Agent]
                 |
     [Agent 13: Notification Agent (Deduplicated Multi-Channel Alerts)]
                 |
                END
```

---

### 2. 📹 Real-Time CCTV Surveillance & Camera Pipeline
- **Multi-Stream Support**: Live webcam (`0`), RTSP video streams (`rtsp://...`), video files (`.mp4`), and synthetic surveillance generators for headless/CI environments.
- **Bounded Queue Architecture**: Background worker threads maintain bounded frame deques (`maxlen=2`) preventing memory growth and frame latency drift.
- **Automatic Reconnection**: Exponential backoff (1s $\rightarrow$ 2s $\rightarrow$ 4s $\rightarrow$ max 15s) when network drops or camera streams disconnect.
- **REST APIs**: `GET /api/cameras`, `POST /api/cameras`, `POST /api/cameras/{id}/start`, `POST /api/cameras/{id}/stop`, `GET /api/cameras/{id}/frame`.

---

### 3. 🔮 3-Mode Evacuation Planning & Research Benchmark
AeroPlanAI formulates and compares three distinct routing paradigms:
- **Mode A (Shortest Route)**: Naive distance minimization without hazard awareness.
- **Mode B (Current-Risk-Aware Route)**: Avoids currently observed active combustion perimeters (Zone A: 100m, Zone B: 250m).
- **Mode C (Future-Scenario-Aware Route)**: Proactively circumvents projected hazard expansion and atmospheric downwind smoke/ember plumes based on prevailing meteorological vectors.

#### 📊 Benchmark Evaluation Summary (Aggregated Across Scenarios)
```
Mode                           Distance (m)    ETA (min)   Safety Score (%)   Hazard Exposure (%)   Plume Hits   Reassessments   Latency (ms)
--------------------------------------------------------------------------------------------------------------------------------------------
Mode A (Shortest Route)         1236.0 ± 162    2.5 ± 0.3    39.8% ± 25.1         27.4% ± 21.0           0              3            18.86 ms
Mode B (Current-Risk-Aware)     1236.0 ± 162    2.5 ± 0.3    57.4% ± 24.3         12.5% ± 14.5           0              2            18.86 ms
Mode C (Future-Scenario-Aware)  1150.5 ± 334    2.3 ± 0.7    83.6% ± 9.1           0.0% ± 0.0            0              0            18.86 ms
```
- **Finding**: Mode C eliminates danger zone traversal (**0.0% hazard exposure**) and requires zero emergency mid-route recalculations at a negligible distance trade-off with computation latency under **20 ms**.
- Detailed methodology in [docs/RESEARCH_METHODOLOGY.md](docs/RESEARCH_METHODOLOGY.md).

---

### 4. 🔄 Dynamic Reassessment Engine
Continuous operational trigger monitoring watches active evacuation corridors without invoking heavy ML models:
1. **Citizen Movement**: User moves $\ge 150\text{ m}$ from previous route origin.
2. **Wind Shift**: Atmospheric wind shifts $\ge 30^\circ$, altering downwind plume trajectory.
3. **Route Degradation**: Active route status drops to `UNSAFE` or safety score drops below 60%.
4. **Hazard Growth**: Observed hazard area expands $\ge 20\%$ or new road obstruction is flagged.

---

### 5. 🚑 Rescue Coordination & Triage Subsystem
- **Citizen Distress Intake (`POST /api/rescue/assistance`)**: Ingests citizen requests with GPS, category (`medical`, `trapped`, `evacuation`), people count, and urgency.
- **Priority Triage**: Automatic sorting into prioritized queue (Critical > High > Medium > Low).
- **Emergency Resource Allocation**: Correlates nearby hospitals, fire stations, and shelters with live capacity loads.
- **Responder Dispatch (`POST /api/rescue/responders/assign`)**: Direct assignment of ALS Trauma Ambulances, HazMat Fire Engines, and NDRF Water Extraction Units.

---

### 6. 🚨 Dual Operational Interfaces (Executive Tactical Obsidian & Telemetry)
- **Visual Design System**: Deep tactical obsidian canvas (`#060A13`), elevated translucent glass panels (`rgba(15, 23, 42, 0.72)` with `backdrop-filter: blur(16px)`), crisp 1px hairline borders (`rgba(148, 163, 184, 0.14)`), inner top highlights (`box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08)`), pulsing live indicators, and typography paired with `Plus Jakarta Sans`, `Inter`, and `JetBrains Mono` (`tabular-nums font-mono`).
- **Centerpiece Interactive Map (`frontend/src/components/map/IncidentMap.tsx`)**:
  - Full-bleed tactical Leaflet map with dark tiles and smooth camera fly-to interpolation on incident triggering or GPS acquisition.
  - Floating HUD overlays: Top-left incident status card (type, coordinates, risk score, satellite overpass badge), top-right floating layer switcher dock (toggling concentric zones A/B/C, downwind plume cone, routes Mode A/B/C, shelters, hospitals, emergency units, and what-if scenarios), bottom-left floating route inspection card (distance, ETA, hazard exposure %, safety score, Google Maps navigation button).
  - Tactical DivIcon markers with pulsating radar rings for evacuees and animated shockwaves for incident epicenters.
- **Shield: Public / Citizen Safety Portal (`frontend/src/portals/PublicPortal.tsx`)**:
  - **3-Stage Guided Layout**:
    1. *Live Location & Incident Report*: Native HTML5 GPS acquisition (`navigator.geolocation.getCurrentPosition` with high accuracy, timestamp, source provenance, error handling, zero demo fallback) + drag-and-drop file upload, live camera snapshot, or scenario selector.
    2. *Hazard & Risk Briefing*: Plain-language risk briefing (SAFE/CAUTION/CRITICAL), risk score, danger radius, prevailing wind/weather vectors, satellite overpass status, and decision support warning.
    3. *Safe Evacuation & Assistance*: 3-Mode Evacuation Route Comparison Cards (Shortest, Current-Risk, Future-Scenario) with 1-click Google Maps navigation, safe assembly shelter selector, and one-click "Request Emergency Assistance" SOS form with live ticket status tracker.
  - Strictly sanitized of raw CCTV feeds, responder identities, and internal agent traces.
- **Command: Emergency Responder Command Center (`frontend/src/portals/ResponderPortal.tsx`)**:
  - **Role-Based Access Control (RBAC)**: Master key barrier (`RESPONDER-77` / environment token).
  - **5 Specialized Operational Modules**:
    1. *Live CCTV & Verification Deck*: Multi-camera streaming grid with start/stop/restart controls, FPS telemetry, and 3 verification audit tiers (`CONFIRMED`, `UNCONFIRMED`, `REJECTED`).
    2. *Scene, Satellite & What-If Matrix*: Pedestrian density as preliminary welfare cues (never injury diagnosis), satellite CNN orbital change detection ($v_{\text{spread}}$, centroid shift), and side-by-side Stable (1.05x), Moderate (1.55x), and Severe (2.45x) scenario projections.
    3. *Dynamic Reassessment & Route Audit*: Live monitor across 6 operational triggers, anti-jitter hysteresis suppression status, and archived route history table.
    4. *Rescue & Alert Dispatch Console*: Urgency-ranked civilian distress queue, emergency units (Trauma Ambulances, HazMat Engines, Water Extraction), mandatory human commander authorization signoff checkbox before dispatch, and notification delivery logs.
    5. *14-Agent Graph Orchestration & Explainable AI Drawer*: Interactive 14-node stepper (`Monitor -> Detect -> Verify -> ... -> Resolve`), structured inputs/outputs, latency (ms), and auditable decision lineage.

---

## ⚡ Quickstart Guide

### 1. Installation & Environment Setup
```powershell
# Clone repository & enter workspace
git clone https://github.com/YourUsername/AeroPlanAI.git
cd AeroPlanAI

# Activate Python virtual environment & install dependencies
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Install frontend dependencies
cd frontend
pnpm install
cd ..
```

### 2. Launch FastAPI Backend & WebSocket Gateway
```powershell
# Terminal 1: Launch FastAPI backend on port 8000
.\venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
- Interactive API Docs: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`
- WebSocket Gateway: `ws://localhost:8000/ws/updates`

### 3. Launch React + TypeScript Frontend
```powershell
# Terminal 2: Launch Vite development server on port 3000
cd frontend
pnpm run dev
```
- Application URL: `http://localhost:3000`
- Responder Command Center Access Key: `RESPONDER-77`

*(Note: The legacy Streamlit dashboard remains available in `dashboard/app.py` via `streamlit run dashboard/app.py --server.port 8501`).*

---

## 🧪 Comprehensive Automated Testing (56/56 Tests Passing)

All tests execute with a **100% pass rate**:

```powershell
$env:PYTHONPATH="."
.\venv\Scripts\pytest.exe -v
```

| Test Suite | Purpose | Tests | Result |
| :--- | :--- | :--- | :--- |
| `tests/test_agents.py` | Multi-agent reasoning, false alarm rejection, heuristic detectors | 20 | **20/20 PASSED** |
| `tests/test_api_and_graph.py` | FastAPI endpoints, schema validation, LangGraph state transitions | 6 | **6/6 PASSED** |
| `tests/test_ui_flow.py` | Geocoding resolvers, distance metrics, safe UI rendering | 4 | **4/4 PASSED** |
| `tests/test_realtime_features.py` | Weather TTL caching, danger zones, recalculation API, GPS telemetry, satellite spread | 10 | **10/10 PASSED** |
| `tests/test_continuous_monitoring.py`| Route safety monitor, temporal tracking, coordinate validation | 10 | **10/10 PASSED** |
| `tests/test_e2e_workflows.py` | 6 Mandatory operational workflows (A through F) | 6 | **6/6 PASSED** |
| **Total Test Suite** | **Comprehensive Platform Verification** | **56** | **56/56 PASSED (100%)** |

---

## 📚 Complete Documentation Suite

- 📖 [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md): Complete feature status matrix across all 14 agents.
- 🏗️ [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): System architecture, LangGraph state machine, database ORM, and security.
- 📡 [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md): OpenAPI REST endpoints specification and payloads.
- 📊 [docs/RESEARCH_METHODOLOGY.md](docs/RESEARCH_METHODOLOGY.md): Academic research methodology, mathematical formulation, and benchmark evaluation.
- 🗃️ [docs/DATASET_GUIDE.md](docs/DATASET_GUIDE.md): Multi-hazard dataset directory structure, YOLO annotation formats, and manifests.
- ⚙️ [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md): Environment variables, dependencies, and GPU/CPU instructions.
- 🧪 [docs/TESTING_GUIDE.md](docs/TESTING_GUIDE.md): Test suite execution instructions and benchmark reproduction.
- 📜 [docs/IMPLEMENTATION_LOG.md](docs/IMPLEMENTATION_LOG.md): Complete chronological implementation history and architectural decisions.

---

## 🛡️ License & Academic Disclaimer

AeroPlanAI was developed as a final-year engineering project. All alert dispatching is strictly simulated (`SIMULATE_ALERTS_ONLY = True`). Real emergency services numbers (112, 911) are never contacted.
