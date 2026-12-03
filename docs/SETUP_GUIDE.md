# AeroPlanAI — Installation & Setup Guide

This guide covers complete instructions for installing, configuring, and launching the AeroPlanAI platform on Windows, Linux, and macOS environments.

---

## 1. Prerequisites

- **Python**: Python 3.10 or 3.11 recommended (tested on Python 3.10.8).
- **Git**: Git version control tool.
- **Operating System**: Windows 10/11, Ubuntu 20.04+, or macOS.
- **Hardware**:
  - Minimum: 4-core CPU, 8 GB RAM.
  - Recommended: 8-core CPU, 16 GB RAM, NVIDIA GPU (CUDA 11.8+ or 12.1+) with 6+ GB VRAM for accelerated YOLOv11 inference.
  - Note: System automatically runs in CPU fallback mode if CUDA is unavailable.

---

## 2. Quickstart Installation

### Step 1: Clone Repository
```powershell
git clone https://github.com/YourUsername/AeroPlanAI.git
cd AeroPlanAI
```

### Step 2: Create & Activate Virtual Environment
```powershell
# Windows PowerShell
python -m venv venv
.\venv\Scripts\Activate.ps1

# Linux / macOS
python3 -m venv venv
source venv/bin/activate
```

### Step 3: Install Dependencies
```powershell
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
```

---

## 3. Environment Configuration

Copy `.env.example` to `.env` or customize configuration parameters:

```powershell
Copy-Item .env.example .env
```

### Key Environment Variables (`.env`)

| Variable | Default Value | Description |
| :--- | :--- | :--- |
| `APP_NAME` | `AeroPlan-Agent` | Application title |
| `DATABASE_URL` | `sqlite:///./aeroplan_demo.db` | PostgreSQL connection string or SQLite fallback |
| `OPENWEATHER_API_KEY`| `""` | Optional key for OpenWeatherMap (Open-Meteo runs free without key) |
| `NASA_FIRMS_API_KEY` | `""` | Optional key for live NASA FIRMS thermal anomaly satellite query |
| `ANTHROPIC_API_KEY` | `""` | Optional key for Claude LLM narrative generation (template fallback active) |
| `SIMULATE_ALERTS_ONLY`| `True` | Enforces simulation mode; prevents unauthorized external emergency calls |
| `YOLO_CONFIG_DIR` | `./cache/ultralytics` | Relocates Ultralytics settings to local writable cache |
| `MPLCONFIGDIR` | `./cache/matplotlib` | Relocates Matplotlib font cache to avoid permission errors |

---

## 4. Running the Application

### 1. Launch FastAPI Backend & WebSocket Gateway
```powershell
# In the repository root:
.\venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
- API Documentation (Swagger UI): `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`
- WebSocket Telemetry Stream: `ws://localhost:8000/ws/updates`

### 2. Launch React + TypeScript Frontend
Open a second terminal window:
```powershell
# Navigate to the frontend directory:
cd frontend

# Development server (with hot module reload):
pnpm run dev

# Or build and preview production bundle:
pnpm run build
pnpm run preview
```
- Access the modern web interface at `http://localhost:3000`.
- **Public / Citizen Safety Portal**: Available immediately on load.
- **Emergency Responder Command Desk**: Click "Tactical Command" and enter access key `RESPONDER-77`.

*(Note: The legacy Streamlit dashboard remains available in `dashboard/app.py` via `.\venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.port 8501`).*

---

## 5. Offline & Headless Execution Modes

AeroPlanAI is architected for zero-dependency local operation:
- **Database**: Automatically creates and initializes `aeroplan_demo.db` SQLite database if PostgreSQL is offline.
- **Road Network**: Automatically falls back to synthetic topological grid if OSMnx Overpass API is unreachable.
- **Weather**: Queries live public Open-Meteo API with automatic fallback to synthetic meteorological profile if offline.
- **CCTV Ingestion**: Features synthetic surveillance frame generation for CI/testing without physical webcam hardware.

