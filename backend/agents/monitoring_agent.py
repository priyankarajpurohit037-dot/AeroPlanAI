"""
AeroPlan-Agent :: Monitoring Agent

Continuously (or on-demand, per pipeline run) gathers raw signal from all
information sources: webcam / uploaded media frame, weather, and satellite
context. This agent performs NO reasoning — it is purely a data-acquisition
node feeding the rest of the graph.
"""
import time
import logging
from backend.agents.state import AeroPlanState
from backend.services import weather_service, satellite_service
from backend.utils.image_utils import load_image, capture_webcam_frame

logger = logging.getLogger("aeroplan.agent.monitoring")


def monitoring_agent(state: AeroPlanState) -> AeroPlanState:
    t0 = time.time()
    lat, lon = state["latitude"], state["longitude"]

    # 1. Acquire frame (camera service / uploaded / webcam / satellite)
    frame_available = False
    camera_id = state.get("camera_id")
    camera_status = "idle"
    try:
        if state.get("_frame") is not None:
            frame_available = True
            camera_status = "live_frame"
        elif camera_id:
            from backend.services.camera_service import camera_service
            success, frame, ts, err = camera_service.get_latest_frame(camera_id)
            if success and frame is not None:
                state["_frame"] = frame
                frame_available = True
                camera_status = "running"
            else:
                camera_status = f"error: {err}"
                logger.warning(f"Monitoring Agent: camera stream {camera_id} unavailable ({err})")
        elif state.get("image_path"):
            frame = load_image(state["image_path"])
            state["_frame"] = frame
            frame_available = True
            camera_status = "file_loaded"
        elif state.get("source") == "webcam":
            frame = capture_webcam_frame()
            state["_frame"] = frame  # not persisted to DB; internal only
            frame_available = True
            camera_status = "webcam_captured"
    except Exception as e:
        logger.warning(f"Monitoring Agent: frame capture failed ({e}); vision agent will skip.")
        camera_status = f"exception: {e}"

    state["camera_status"] = camera_status

    # 2. Live weather
    state["weather"] = weather_service.get_current_weather(lat, lon)

    # 3. Satellite context (used later for verification only)
    state["satellite_context"] = {
        "firms": satellite_service.get_active_fire_hotspots(lat, lon),
    }

    state["frame_available"] = frame_available
    _log(state, "MonitoringAgent", "gather_signals",
         f"source={state.get('source')}", f"frame={frame_available}, weather_ok=True", t0)
    return state


def _log(state, agent, action, inp, out, t0):
    logs = state.setdefault("agent_logs", [])
    logs.append({
        "agent_name": agent, "action": action,
        "input_summary": inp, "output_summary": out,
        "duration_ms": round((time.time() - t0) * 1000, 1),
    })
