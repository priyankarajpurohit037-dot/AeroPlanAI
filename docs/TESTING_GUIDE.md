# AeroPlanAI — Testing & Verification Guide

This guide details how to execute the comprehensive automated test suite, end-to-end workflow verifications, and research benchmarks.

---

## 1. Test Suite Architecture

The test suite is organized into five complementary tiers:

| Test Module | Coverage Area | Test Count |
| :--- | :--- | :--- |
| `tests/test_agents.py` | Multi-agent reasoning, false positive rejection, weather scaling, image quality | 20 Tests |
| `tests/test_api_and_graph.py` | FastAPI application endpoints, schema validation, LangGraph state transitions | 6 Tests |
| `tests/test_ui_flow.py` | Geocoding resolvers, distance metrics, safe UI rendering | 4 Tests |
| `tests/test_realtime_features.py` | TTL weather caching, danger zones, 3-mode routing, real GPS telemetry, satellite change analysis | 10 Tests |
| `tests/test_continuous_monitoring.py` | Route safety monitor, hazard tracking, trend analysis, input validation | 10 Tests |
| `tests/test_e2e_workflows.py` | 6 Mandatory operational workflows (A through F) | 6 Tests |
| **Total Test Suite** | **Comprehensive System Verification (100% Pass Rate)** | **56 Tests** |

---

## 2. Executing Automated Tests

### Run Full Test Suite
```powershell
$env:PYTHONPATH="."
.\venv\Scripts\pytest.exe -v
```

### Run Specific Test Modules

```powershell
# 1. Multi-Agent Reasoning Tests
.\venv\Scripts\pytest.exe tests/test_agents.py -v

# 2. End-to-End Workflow Verifications (Workflows A - F)
.\venv\Scripts\pytest.exe tests/test_e2e_workflows.py -v

# 3. Continuous Monitoring & Hazard Tracking Tests
.\venv\Scripts\pytest.exe tests/test_continuous_monitoring.py -v

# 4. Real-Time Geocoding & Danger Zone Tests
.\venv\Scripts\pytest.exe tests/test_realtime_features.py -v

# 5. UI Flow & Coordinate Resolver Tests
.\venv\Scripts\pytest.exe tests/test_ui_flow.py -v
```

---

## 3. End-to-End Operational Workflow Verifications

The `tests/test_e2e_workflows.py` suite explicitly verifies the 6 required operational workflows:

- **Workflow A (`test_workflow_a_upload_to_notification`)**:
  Uploads synthetic disaster imagery $\rightarrow$ verifies detection $\rightarrow$ calculates multi-factor risk $\rightarrow$ plans evacuation routes $\rightarrow$ dispatches multi-channel alerts $\rightarrow$ synthesizes explainability chain.
- **Workflow B (`test_workflow_b_live_camera_lifecycle`)**:
  Registers camera $\rightarrow$ starts background worker thread $\rightarrow$ captures and samples JPEG frames $\rightarrow$ stops camera $\rightarrow$ verifies lifecycle status transitions.
- **Workflow C (`test_workflow_c_scenarios_and_3_modes`)**:
  Generates 3 comparative routing modes (Mode A: Shortest, Mode B: Current-Risk-Aware, Mode C: Future-Scenario-Aware) and verifies that Mode C safety score exceeds or matches baseline.
- **Workflow D (`test_workflow_d_dynamic_reassessment`)**:
  Simulates citizen displacement ($\ge 150\text{m}$), wind direction shift ($\ge 30^\circ$), and route degradation to `UNSAFE`, verifying automated reassessment trigger emission.
- **Workflow E (`test_workflow_e_assistance_triage_and_dispatch`)**:
  Submits citizen distress ticket $\rightarrow$ prioritizes in queue $\rightarrow$ dispatches emergency responder unit $\rightarrow$ verifies status updates to `assigned`.
- **Workflow F (`test_workflow_f_system_resilience_and_fallbacks`)**:
  Verifies weather fallback resilience, corrupted frame rejection, and emergency infrastructure fallback.

---

## 4. Running the Research Benchmark Evaluation

To execute the comparative evaluation of the 3 evacuation routing modes across simulation scenarios:

```powershell
$env:PYTHONPATH="."
.\venv\Scripts\python.exe experiments/evaluate_evacuation_routing.py
```

### Output Files Generated:
- `experiments/results/routing_evaluation_results.csv`: Raw scenario dataset.
- `experiments/results/evaluation_summary.json`: Aggregated metrics and key statistical findings.


---

## 5. Frontend TypeScript & Production Build Verification

To verify that the React + TypeScript frontend compiles with zero errors:

```powershell
cd frontend
pnpm run build
```

Expected Output:
```
vite v5.4.11 building for production...
✓ 1626 modules transformed.
dist/index.html                   0.94 kB │ gzip:  0.49 kB
dist/assets/index-D77c6K1g.css   23.41 kB │ gzip:  5.23 kB
dist/assets/index-Bqy5gP4v.js   384.12 kB │ gzip: 112.54 kB
✓ built in 11.28s
```
- **TypeScript Check**: `tsc --noEmit` completes with **0 errors**.
- **Production Asset Bundle**: Generates optimized static assets in `frontend/dist/`.
