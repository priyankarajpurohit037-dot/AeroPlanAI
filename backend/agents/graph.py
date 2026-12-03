"""
AeroPlan-Agent :: LangGraph Multi-Agent Orchestration (14-Agent Architecture)

Wires all 14 agents into a directed, typed state graph:

    [Agent 1: Monitor] -> [Agent 2: Vision] -> [Agent 3: Verify]
                                                     |
                         +---------------------------+--------------------------+
                         | (confirmed emergency)                                | (false alarm / normal)
                         v                                                      v
             [Agent 4: Scene Understanding]                           [Agent 14: Explainable AI]
                         |                                                      |
             [Agent 5: Satellite Intelligence]                                  v
                         |                                            [Agent 13: Notification]
             [Agent 6: Weather Intelligence]                                    |
                         |                                                      v
             [Agent 7: Risk Assessment]                                        END
                         |
             [Agent 8: Hazard Prediction]
                         |
             [Agent 9: Geospatial Intelligence]
                         |
             [Agent 10: Evacuation Planning]
                         |
             [Agent 11: Dynamic Reassessment]
                         |
             [Agent 12: Rescue Coordination]
                         |
             [Agent 14: Explainable AI]
                         |
             [Agent 13: Notification]
                         |
                        END
"""
import logging
import datetime as dt
import uuid
from langgraph.graph import StateGraph, END

from backend.agents.state import AeroPlanState
from backend.agents.monitoring_agent import monitoring_agent
from backend.agents.vision_agent import vision_agent
from backend.agents.verification_agent import verification_agent
from backend.agents.scene_understanding_agent import scene_understanding_agent
from backend.agents.satellite_agent import satellite_agent
from backend.agents.weather_agent import weather_agent
from backend.agents.risk_agent import risk_agent
from backend.agents.hazard_prediction_agent import hazard_prediction_agent
from backend.agents.geospatial_agent import geospatial_agent
from backend.agents.planning_agent import planning_agent
from backend.agents.reassessment_agent import reassessment_agent
from backend.agents.rescue_coordination_agent import rescue_coordination_agent
from backend.agents.notification_agent import notification_agent
from backend.agents.explainable_agent import explainable_agent

logger = logging.getLogger("aeroplan.graph")


def generate_incident_id() -> str:
    """Generates an operations incident ID: INC-YYYYMMDD-XXXX."""
    today = dt.datetime.utcnow().strftime("%Y%m%d")
    suffix = uuid.uuid4().hex[:4].upper()
    return f"INC-{today}-{suffix}"


def _route_after_verification(state: AeroPlanState) -> str:
    return "agent_scene" if state.get("is_true_emergency") else "agent_explain"


def build_graph():
    graph = StateGraph(AeroPlanState)

    # Register all 14 Agents as explicit nodes (names distinct from state keys)
    graph.add_node("agent_monitor", monitoring_agent)                        # Agent 1
    graph.add_node("agent_vision", vision_agent)                            # Agent 2
    graph.add_node("agent_verify", verification_agent)                      # Agent 3
    graph.add_node("agent_scene", scene_understanding_agent)                # Agent 4
    graph.add_node("agent_satellite", satellite_agent)                      # Agent 5
    graph.add_node("agent_weather", weather_agent)                          # Agent 6
    graph.add_node("agent_risk", risk_agent)                                # Agent 7
    graph.add_node("agent_hazard_prediction", hazard_prediction_agent)      # Agent 8
    graph.add_node("agent_geospatial", geospatial_agent)                    # Agent 9
    graph.add_node("agent_plan", planning_agent)                            # Agent 10
    graph.add_node("agent_reassessment", reassessment_agent)                # Agent 11
    graph.add_node("agent_rescue", rescue_coordination_agent)               # Agent 12
    graph.add_node("agent_explain", explainable_agent)                      # Agent 14
    graph.add_node("agent_notify", notification_agent)                      # Agent 13

    # Define edges & routing
    graph.set_entry_point("agent_monitor")
    graph.add_edge("agent_monitor", "agent_vision")
    graph.add_edge("agent_vision", "agent_verify")

    graph.add_conditional_edges(
        "agent_verify",
        _route_after_verification,
        {"agent_scene": "agent_scene", "agent_explain": "agent_explain"},
    )

    # Confirmed emergency pipeline progression
    graph.add_edge("agent_scene", "agent_satellite")
    graph.add_edge("agent_satellite", "agent_weather")
    graph.add_edge("agent_weather", "agent_risk")
    graph.add_edge("agent_risk", "agent_hazard_prediction")
    graph.add_edge("agent_hazard_prediction", "agent_geospatial")
    graph.add_edge("agent_geospatial", "agent_plan")
    graph.add_edge("agent_plan", "agent_reassessment")
    graph.add_edge("agent_reassessment", "agent_rescue")
    graph.add_edge("agent_rescue", "agent_explain")

    # Final alert dispatch & completion
    graph.add_edge("agent_explain", "agent_notify")
    graph.add_edge("agent_notify", END)

    return graph.compile()


aeroplan_graph = build_graph()


def run_pipeline(
    latitude: float,
    longitude: float,
    source: str = "webcam",
    image_path: str = None,
    incident_id: str = None,
    travel_mode: str = "driving",
    user_latitude: float = None,
    user_longitude: float = None,
    camera_id: str = None,
    defer_external_twilio: bool = False,
    frame: object = None,
    precomputed_detections: list = None,
) -> AeroPlanState:
    inc_id = incident_id or generate_incident_id()
    initial_state: AeroPlanState = {
        "latitude": latitude,
        "longitude": longitude,
        "source": source,
        "image_path": image_path,
        "_frame": frame,
        "_precomputed_detections": precomputed_detections,
        "incident_id": inc_id,
        "emergency_id": inc_id,
        "travel_mode": travel_mode,
        "user_latitude": user_latitude if user_latitude is not None else latitude,
        "user_longitude": user_longitude if user_longitude is not None else longitude,
        "camera_id": camera_id,
        "_defer_external_twilio": defer_external_twilio,
        "agent_logs": [],
    }
    final_state = aeroplan_graph.invoke(initial_state)
    return final_state



