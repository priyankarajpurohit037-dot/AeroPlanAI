"""
AeroPlan-Agent :: Temporal Hazard Tracking Service
Tracks incident trends, consecutive visual observations, hazard growth rates,
and triggers dynamic route re-evaluations across video/camera frames.
"""
import datetime
import math
import threading
from typing import Dict, Any, List, Optional
from backend.services.hazard_propagation import haversine_distance_m

TREND_DISCLAIMER = "Observed hazard trend based on consecutive visual observations — not a guaranteed disaster prediction."


class RecalcDecision(tuple):
    """Dual-type decision object: behaves as bool in condition checks and unpacks as (should_recalc, reason)."""
    def __new__(cls, should_recalc: bool, reason: str):
        return super().__new__(cls, (bool(should_recalc), str(reason)))

    @property
    def should_recalculate(self) -> bool:
        return self[0]

    @property
    def reason(self) -> str:
        return self[1]

    def __bool__(self) -> bool:
        return bool(self[0])


class HazardTracker:
    """Thread-safe central hazard state manager with temporal trend analysis."""

    def __init__(self):
        self._lock = threading.Lock()
        self._incidents: Dict[str, Dict[str, Any]] = {}
        self._last_active_id: Optional[str] = None

    def record_observation(
        self,
        incident_id: str,
        hazard_type: Optional[str] = None,
        incident_type: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        confidence: float = 0.0,
        severity: str = "medium",
        risk_score: float = 0.0,
        affected_area_m2: float = 0.0,
        danger_radius_m: float = 100.0,
        hazard_zones: Optional[Dict[str, Any]] = None,
        wind_direction: Optional[float] = None,
        wind_direction_deg: Optional[float] = None,
        wind_speed_ms: Optional[float] = None,
        weather_status: str = "LIVE",
        route_status: str = "SAFE",
        user_latitude: Optional[float] = None,
        user_longitude: Optional[float] = None,
        origin_lat: Optional[float] = None,
        origin_lon: Optional[float] = None,
        is_emergency: bool = True,
        **kwargs,
    ) -> Dict[str, Any]:
        """Records a new visual frame observation and updates temporal growth trends."""
        with self._lock:
            now_iso = datetime.datetime.utcnow().isoformat() + "Z"
            self._last_active_id = incident_id

            h_type = hazard_type or incident_type or "hazard"
            w_dir = wind_direction if wind_direction is not None else (wind_direction_deg or 45.0)
            u_lat = user_latitude if user_latitude is not None else origin_lat
            u_lon = user_longitude if user_longitude is not None else origin_lon

            if incident_id not in self._incidents:
                self._incidents[incident_id] = {
                    "incident_id": incident_id,
                    "hazard_type": h_type,
                    "incident_type": h_type,
                    "latitude": latitude or 0.0,
                    "longitude": longitude or 0.0,
                    "confidence": confidence,
                    "severity": severity,
                    "risk_score": risk_score,
                    "affected_area_m2": affected_area_m2,
                    "danger_radius_m": danger_radius_m,
                    "hazard_zones": hazard_zones or {},
                    "wind_direction": w_dir,
                    "wind_direction_deg": w_dir,
                    "wind_speed_ms": wind_speed_ms or 0.0,
                    "weather_status": weather_status,
                    "route_status": route_status,
                    "user_latitude": u_lat,
                    "user_longitude": u_lon,
                    "last_updated": now_iso,
                    "observation_count": 0,
                    "consecutive_detections": 0,
                    "hazard_growth_rate": 0.0,
                    "growth_rate_pct": 0.0,
                    "incident_trend": "STABLE",
                    "trend": "STABLE",
                    "trend_icon": "➡️",
                    "trend_disclaimer": TREND_DISCLAIMER,
                    "is_active": is_emergency,
                    "history": [],
                }

            inc = self._incidents[incident_id]
            inc["observation_count"] += 1
            inc["consecutive_detections"] = inc["observation_count"]
            inc["hazard_type"] = h_type
            inc["incident_type"] = h_type
            if latitude is not None:
                inc["latitude"] = latitude
            if longitude is not None:
                inc["longitude"] = longitude
            inc["confidence"] = confidence
            inc["severity"] = severity
            inc["risk_score"] = risk_score
            inc["danger_radius_m"] = danger_radius_m
            inc["weather_status"] = weather_status
            inc["route_status"] = route_status
            inc["is_active"] = is_emergency
            if hazard_zones:
                inc["hazard_zones"] = hazard_zones
            if w_dir is not None:
                inc["wind_direction"] = w_dir
                inc["wind_direction_deg"] = w_dir
            if wind_speed_ms is not None:
                inc["wind_speed_ms"] = wind_speed_ms
            if u_lat is not None:
                inc["user_latitude"] = u_lat
            if u_lon is not None:
                inc["user_longitude"] = u_lon
            inc["last_updated"] = now_iso

            # Append to time-series history
            obs_entry = {
                "observation_index": inc["observation_count"],
                "timestamp": now_iso,
                "affected_area_m2": affected_area_m2,
                "danger_radius_m": danger_radius_m,
                "risk_score": risk_score,
                "confidence": confidence,
            }
            inc["history"].append(obs_entry)
            if len(inc["history"]) > 50:
                inc["history"].pop(0)

            # Calculate temporal growth rate across observations
            history = inc["history"]
            if len(history) >= 2:
                prev_obs = history[-2]
                curr_area = float(affected_area_m2)
                prev_area = float(prev_obs.get("affected_area_m2", 0.0))

                if prev_area > 0:
                    growth_rate = (curr_area - prev_area) / prev_area
                else:
                    curr_rad = float(danger_radius_m)
                    prev_rad = float(prev_obs.get("danger_radius_m", 0.0))
                    if prev_rad > 0:
                        growth_rate = (curr_rad - prev_rad) / prev_rad
                    else:
                        curr_risk = float(risk_score)
                        prev_risk = float(prev_obs.get("risk_score", 0.0))
                        growth_rate = ((curr_risk - prev_risk) / max(prev_risk, 1.0)) * 0.5

                inc["hazard_growth_rate"] = round(growth_rate, 4)
                inc["growth_rate_pct"] = round(growth_rate * 100.0, 1)

                # Determine Trend Category
                if growth_rate >= 0.25:
                    inc["incident_trend"] = "RAPIDLY INCREASING"
                    inc["trend"] = "RAPIDLY INCREASING"
                    inc["trend_icon"] = "🚨"
                elif growth_rate >= 0.05:
                    inc["incident_trend"] = "INCREASING"
                    inc["trend"] = "INCREASING"
                    inc["trend_icon"] = "📈"
                elif growth_rate <= -0.05:
                    inc["incident_trend"] = "DECREASING"
                    inc["trend"] = "DECREASING"
                    inc["trend_icon"] = "📉"
                else:
                    inc["incident_trend"] = "STABLE"
                    inc["trend"] = "STABLE"
                    inc["trend_icon"] = "➡️"
            else:
                inc["hazard_growth_rate"] = 0.0
                inc["growth_rate_pct"] = 0.0
                inc["incident_trend"] = "STABLE"
                inc["trend"] = "STABLE"
                inc["trend_icon"] = "➡️"

            inc["affected_area_m2"] = affected_area_m2
            return dict(inc)

    def get_live_state(self, incident_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Retrieves the current hazard state for an incident or the most recent active incident."""
        with self._lock:
            target_id = incident_id or self._last_active_id
            if not target_id or target_id not in self._incidents:
                return None
            return dict(self._incidents[target_id])

    def get_current_state(self, incident_id: Optional[str] = None) -> Dict[str, Any]:
        """Returns live state dictionary or a standardized fallback state."""
        live = self.get_live_state(incident_id)
        if not live:
            return {
                "incident_id": None,
                "is_active": False,
                "hazard_type": "none",
                "severity": "none",
                "risk_score": 0.0,
                "trend": "STABLE",
                "incident_trend": "STABLE",
                "trend_icon": "➡️",
                "consecutive_detections": 0,
                "observation_count": 0,
                "growth_rate_pct": 0.0,
                "hazard_growth_rate": 0.0,
                "last_updated": datetime.datetime.utcnow().isoformat() + "Z",
            }
        return live

    def get_state_response(self, incident_id: Optional[str] = None):
        """Returns Pydantic HazardStateResponse schema."""
        from backend.models.schemas import HazardStateResponse
        state = self.get_current_state(incident_id)
        return HazardStateResponse(
            incident_id=state.get("incident_id"),
            incident_type=state.get("incident_type") or state.get("hazard_type") or "none",
            hazard_type=state.get("hazard_type") or state.get("incident_type") or "none",
            latitude=float(state.get("latitude", 12.9716)),
            longitude=float(state.get("longitude", 77.5946)),
            confidence=float(state.get("confidence", 0.0)),
            severity=state.get("severity") or "none",
            risk_score=float(state.get("risk_score", 0.0)),
            affected_area_m2=float(state.get("affected_area_m2", 0.0)),
            hazard_zones=state.get("hazard_zones"),
            wind_direction=float(state.get("wind_direction", 45.0)),
            weather_status=state.get("weather_status", "LIVE"),
            route_status=state.get("route_status", "SAFE"),
            observation_count=int(state.get("observation_count", 0)),
            consecutive_detections=int(state.get("consecutive_detections", state.get("observation_count", 0))),
            hazard_growth_rate=float(state.get("hazard_growth_rate", 0.0)),
            growth_rate_pct=float(state.get("growth_rate_pct", 0.0)),
            incident_trend=state.get("incident_trend", "STABLE"),
            trend=state.get("trend") or state.get("incident_trend", "STABLE"),
            trend_icon=state.get("trend_icon", "➡️"),
            trend_disclaimer=state.get("trend_disclaimer", ""),
            is_active=bool(state.get("is_active", False)),
            last_updated=state.get("last_updated", ""),
            history=state.get("history", []),
        )

    def should_recalculate_route(
        self,
        incident_id: Optional[str] = None,
        current_user_lat: Optional[float] = None,
        current_user_lon: Optional[float] = None,
        current_lat: Optional[float] = None,
        current_lon: Optional[float] = None,
        current_wind_deg: Optional[float] = None,
        current_route_safety_status: str = "SAFE",
        current_route_status: Optional[str] = None,
        distance_threshold_m: float = 150.0,
        wind_threshold_deg: float = 30.0,
    ) -> RecalcDecision:
        """
        Determines whether route recalculation is necessary based on:
        1. Route safety degraded to UNSAFE.
        2. User moved beyond distance threshold (default 150m).
        3. Wind direction shifted beyond angular threshold (default 30 deg).
        4. Hazard zone expanding rapidly (> 25%).
        """
        state = self.get_live_state(incident_id)
        if not state:
            return RecalcDecision(False, "No active hazard tracking state available.")

        route_status = current_route_status or current_route_safety_status
        user_lat = current_lat if current_lat is not None else current_user_lat
        user_lon = current_lon if current_lon is not None else current_user_lon

        # Condition 1: Route is unsafe
        if route_status.upper() == "UNSAFE":
            return RecalcDecision(True, "Current route status degraded to UNSAFE.")

        # Condition 2: Significant user movement
        saved_user_lat = state.get("user_latitude")
        saved_user_lon = state.get("user_longitude")
        if (
            user_lat is not None
            and user_lon is not None
            and saved_user_lat is not None
            and saved_user_lon is not None
        ):
            dist = haversine_distance_m(user_lat, user_lon, saved_user_lat, saved_user_lon)
            if dist >= distance_threshold_m:
                return RecalcDecision(True, f"User moved {dist:.0f}m from baseline origin (threshold: {distance_threshold_m:.0f}m).")

        # Condition 3: Significant wind direction shift
        saved_wind = state.get("wind_direction") or state.get("wind_direction_deg")
        if current_wind_deg is not None and saved_wind is not None:
            diff = abs(current_wind_deg - saved_wind)
            angle_diff = min(diff, 360.0 - diff)
            if angle_diff >= wind_threshold_deg:
                return RecalcDecision(True, f"Wind shifted by {angle_diff:.0f}° (threshold: {wind_threshold_deg:.0f}°).")

        # Condition 4: Rapid hazard expansion
        if state.get("incident_trend") == "RAPIDLY INCREASING":
            return RecalcDecision(True, "Hazard area expanding rapidly (> 25% growth).")

        return RecalcDecision(False, "No recalculation threshold triggered.")

    def reset(self):
        """Clears all tracked incidents (primarily used in test fixtures)."""
        with self._lock:
            self._incidents.clear()
            self._last_active_id = None


# Global singleton instance
hazard_tracker = HazardTracker()
