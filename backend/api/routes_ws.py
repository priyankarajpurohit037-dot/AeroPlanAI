"""
AeroPlan-Agent :: WebSocket Real-Time Broadcast Router
Provides real-time event streaming for incidents, hazard recalculations,
surveillance camera feeds, and emergency alerts to the React frontend.
"""
import asyncio
import json
import logging
from typing import List, Dict, Any, Set
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

logger = logging.getLogger("aeroplan.ws")

router = APIRouter(tags=["websockets"])


class WebSocketConnectionManager:
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.camera_subscribers: Dict[str, Set[WebSocket]] = {}
        self._loop: asyncio.AbstractEventLoop = None

    def set_loop(self, loop: asyncio.AbstractEventLoop):
        self._loop = loop

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info(f"WebSocket client connected. Total clients: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.discard(websocket)
        for subscribers in self.camera_subscribers.values():
            subscribers.discard(websocket)
        logger.info(f"WebSocket client disconnected. Total clients: {len(self.active_connections)}")

    async def broadcast(self, event_type: str, payload: Dict[str, Any]):
        """Broadcasts a JSON-encoded event to all connected clients."""
        if not self.active_connections:
            return

        message = json.dumps({"event": event_type, "data": payload, "timestamp": payload.get("timestamp")})
        dead_connections = set()
        for connection in list(self.active_connections):
            try:
                await connection.send_text(message)
            except Exception as e:
                logger.warning(f"Failed to send to client: {e}")
                dead_connections.add(connection)

        for dead in dead_connections:
            self.disconnect(dead)

    def broadcast_sync(self, event_type: str, payload: Dict[str, Any]):
        """Thread-safe synchronous broadcast entrypoint for background worker threads."""
        try:
            target_loop = self._loop
            if target_loop is None:
                try:
                    target_loop = asyncio.get_running_loop()
                except RuntimeError:
                    target_loop = None

            if target_loop and target_loop.is_running():
                asyncio.run_coroutine_threadsafe(self.broadcast(event_type, payload), target_loop)
        except Exception as e:
            logger.debug(f"Sync broadcast skipped (no active event loop): {e}")


ws_manager = WebSocketConnectionManager()


@router.websocket("/ws/updates")
async def websocket_updates_endpoint(websocket: WebSocket):
    """
    Main WebSocket channel for the React frontend:
    Streams live incident lifecycle changes, 3-mode evacuation updates,
    hazard expansion triggers, and alert transmissions.
    """
    await ws_manager.connect(websocket)
    # Ensure event loop reference is captured
    ws_manager.set_loop(asyncio.get_running_loop())

    # Send initial welcome payload
    try:
        await websocket.send_json({
            "event": "connection_established",
            "data": {
                "message": "Connected to AeroPlanAI Real-Time Emergency Telemetry Gateway",
                "active_clients": len(ws_manager.active_connections),
                "channels": ["incident_update", "route_reassessment", "alert_dispatched", "hazard_state"],
            },
        })
        while True:
            # Keep connection alive; process client pings or filters
            text_data = await websocket.receive_text()
            try:
                msg = json.loads(text_data)
                if msg.get("action") == "ping":
                    await websocket.send_json({"event": "pong", "timestamp": msg.get("timestamp")})
            except Exception:
                pass
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket session error: {e}")
        ws_manager.disconnect(websocket)


@router.websocket("/ws/cameras/{camera_id}")
async def websocket_camera_stream_endpoint(websocket: WebSocket, camera_id: str):
    """
    Streams camera status and frame notifications to frontend subscribers.
    """
    await ws_manager.connect(websocket)
    ws_manager.camera_subscribers.setdefault(camera_id, set()).add(websocket)
    try:
        await websocket.send_json({
            "event": "camera_subscribed",
            "camera_id": camera_id,
            "status": "active",
        })
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)


def emit_incident_update(incident_id: str, status: str, result: Dict[str, Any]):
    """Global helper to notify frontend clients of an incident event."""
    ws_manager.broadcast_sync("incident_update", {
        "incident_id": incident_id,
        "status": status,
        "verification_status": result.get("verification_status"),
        "emergency": result.get("emergency", {}),
        "primary_route": result.get("primary_route"),
        "routes": result.get("routes"),
        "routing_modes": result.get("routing_modes"),
        "danger_zones": result.get("danger_zones"),
        "scenarios": result.get("scenarios"),
        "reassessment": {
            "triggers": result.get("reassessment_triggers", []),
            "needs_reassessment": result.get("needs_reassessment", False),
            "suppressed_jitter": result.get("suppressed_jitter", []),
            "summary": result.get("reassessment_summary"),
        },
    })


def emit_alert_dispatched(alert: Dict[str, Any]):
    """Global helper to notify frontend clients of an alert dispatch."""
    ws_manager.broadcast_sync("alert_dispatched", alert)


def emit_reassessment_trigger(incident_id: str, triggers: List[str], routes: Dict[str, Any]):
    """Global helper to notify frontend clients of dynamic route recalculation."""
    ws_manager.broadcast_sync("route_reassessment", {
        "incident_id": incident_id,
        "triggers": triggers,
        "recalculated_routes": routes,
    })
