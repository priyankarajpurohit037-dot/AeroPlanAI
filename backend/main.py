"""
AeroPlan-Agent :: FastAPI backend entrypoint

Run: uvicorn backend.main:app --reload --port 8000
Docs: http://localhost:8000/docs
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.core.config import get_settings
from backend.core.database import init_db
from backend.utils.logger import setup_logging
from backend.api import routes_emergency, routes_misc, routes_cameras, routes_rescue, routes_ws

setup_logging()
settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    description="AI-Powered Autonomous Multi-Agent Framework for Real-Time Emergency Detection and Disaster Response",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_emergency.router)
app.include_router(routes_misc.router)
app.include_router(routes_cameras.router)
app.include_router(routes_rescue.router)
app.include_router(routes_ws.router)


import datetime as dt
import logging
import threading
import time

logger = logging.getLogger("aeroplan.main")
_PROCESS_START_UTC = dt.datetime.utcnow()
init_db()


@app.on_event("startup")
def on_startup():
    init_db()

    def _warmup():
        logger.info("Pre-warming AI pipelines and models in background...")
        try:
            from backend.ml.detector import _try_load_ultralytics_model
            _try_load_ultralytics_model()
            logger.info("Vision detector model pre-warmed successfully.")
        except Exception as e:
            logger.warning(f"Startup warmup (vision model) warning: {e}")

        try:
            from backend.agents.graph import aeroplan_graph
            logger.info("LangGraph workflow pre-warmed successfully.")
        except Exception as e:
            logger.warning(f"Startup warmup (graph) warning: {e}")

    def _escalation_monitor_loop():
        from backend.core.database import get_db_session
        from backend.api.routes_rescue import check_and_run_escalations

        while True:
            time.sleep(15.0)
            try:
                with get_db_session() as db:
                    check_and_run_escalations(db, created_after=_PROCESS_START_UTC)
            except Exception as exc:
                logger.debug(f"Escalation monitor tick note: {exc}")

    threading.Thread(target=_warmup, daemon=True).start()
    threading.Thread(target=_escalation_monitor_loop, daemon=True).start()


@app.get("/")
def root():
    return {
        "app": settings.APP_NAME,
        "status": "online",
        "docs": "/docs",
        "agents": [
            "MonitoringAgent", "VisionAnalysisAgent", "VerificationAgent",
            "RiskAssessmentAgent", "GeospatialIntelligenceAgent",
            "EmergencyPlanningAgent", "ExplainableAIAgent",
        ],
    }


@app.get("/health")
def health():
    return {"status": "ok"}
