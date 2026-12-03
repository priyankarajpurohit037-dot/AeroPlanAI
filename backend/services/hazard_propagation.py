"""
AeroPlan-Agent :: Hazard Propagation Service
Computes 3-tier concentric danger zones, downwind smoke plume dispersion envelope,
and performs route safety auditing against active hazard zones.
"""
import math
from typing import Dict, Any, List, Tuple
from shapely.geometry import Point, Polygon


def _destination_point(lat: float, lon: float, bearing_deg: float, distance_m: float) -> Tuple[float, float]:
    """Computes destination coordinate given distance and bearing using spherical geodesy."""
    r_earth = 6371000.0  # Earth radius in meters
    delta = distance_m / r_earth
    theta = math.radians(bearing_deg)
    phi1 = math.radians(lat)
    lambda1 = math.radians(lon)

    phi2 = math.asin(
        math.sin(phi1) * math.cos(delta) + math.cos(phi1) * math.sin(delta) * math.cos(theta)
    )
    lambda2 = lambda1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(phi1),
        math.cos(delta) - math.sin(phi1) * math.sin(phi2),
    )
    return math.degrees(phi2), math.degrees(lambda2)


def calculate_danger_zones(
    center_lat: float = None,
    center_lon: float = None,
    incident_lat: float = None,
    incident_lon: float = None,
    emergency_type: str = "fire",
    severity: str = "medium",
    danger_radius_m: float = 100.0,
    wind_direction_deg: float = None,
    wind_speed_ms: float = None,
    rainfall_mm: float = None,
    weather: Dict[str, Any] = None,
    affected_area_m2: float = None,
    **kwargs,
) -> Dict[str, Any]:
    """
    Computes 3 concentric danger zones and an atmospheric downwind plume hazard cone.
    Zones:
      - Immediate Danger Zone (Zone A): Active combustion / epicentral hazard.
      - Secondary High Risk Zone (Zone B): Elevated danger perimeter.
      - Caution Buffer Zone (Zone C): Monitoring perimeter.
    Supports both center_lat/center_lon and incident_lat/incident_lon keywords.
    """
    sev_multipliers = {
        "none": 0.5,
        "low": 0.8,
        "medium": 1.0,
        "high": 1.5,
        "critical": 2.2,
    }
    sev_mult = sev_multipliers.get(severity.lower(), 1.0)
    inc_lat = float(incident_lat if incident_lat is not None else (center_lat if center_lat is not None else 12.9716))
    inc_lon = float(incident_lon if incident_lon is not None else (center_lon if center_lon is not None else 77.5946))

    w = weather or {}
    wind_dir = float(wind_direction_deg if wind_direction_deg is not None else w.get("wind_direction_deg", 45.0))
    wind_speed = float(wind_speed_ms if wind_speed_ms is not None else w.get("wind_speed_ms", 5.0))
    rainfall = float(rainfall_mm if rainfall_mm is not None else w.get("rainfall_mm", 0.0))
    incident_lat = inc_lat
    incident_lon = inc_lon


    if emergency_type in ("fire", "smoke"):
        base_imm = danger_radius_m if danger_radius_m is not None else 100.0
        imm_radius = round(max(base_imm, 100.0 * sev_mult), 1)
        high_radius = round(imm_radius * 2.2, 1)
        caut_radius = round(imm_radius * 4.5, 1)

        downwind_bearing = (wind_dir + 180.0) % 360.0
        cone_dist = round(max(450.0, (imm_radius * 3.0) + (wind_speed * 25.0)), 1)
        spread_angle = 70.0

        cone_coords = [[incident_lat, incident_lon]]
        num_arc_pts = 9
        half_spread = spread_angle / 2.0
        start_angle = downwind_bearing - half_spread
        for i in range(num_arc_pts):
            cur_angle = (start_angle + (spread_angle * i / (num_arc_pts - 1))) % 360.0
            pt_lat, pt_lon = _destination_point(incident_lat, incident_lon, cur_angle, cone_dist)
            cone_coords.append([round(pt_lat, 6), round(pt_lon, 6)])
        cone_coords.append([incident_lat, incident_lon])

        downwind_cone = {
            "active": True,
            "bearing_deg": round(downwind_bearing, 1),
            "distance_m": cone_dist,
            "spread_deg": spread_angle,
            "polygon_coordinates": cone_coords,
            "coordinates": cone_coords,
            "label": "ESTIMATED DOWNWIND RISK ZONE",
            "description": f"Plume & ember hazard driven by wind ({wind_speed:.1f} m/s).",
            "color": "#ff8c42",
        }

    elif emergency_type == "flood":
        base_imm = danger_radius_m if danger_radius_m is not None else 150.0
        imm_radius = round(max(base_imm, (150.0 + min(150.0, rainfall * 5.0)) * sev_mult), 1)
        high_radius = round(imm_radius * 1.8, 1)
        caut_radius = round(imm_radius * 3.2, 1)
        downwind_cone = {"active": False, "polygon_coordinates": [], "coordinates": []}
        downwind_bearing = 0.0

    elif emergency_type in ("road_accident", "blocked_road"):
        base_imm = danger_radius_m if danger_radius_m is not None else 60.0
        imm_radius = round(max(base_imm, 60.0 * sev_mult), 1)
        high_radius = round(imm_radius * 2.0, 1)
        caut_radius = round(imm_radius * 3.5, 1)
        downwind_cone = {"active": False, "polygon_coordinates": [], "coordinates": []}
        downwind_bearing = 0.0

    else:
        base_imm = danger_radius_m if danger_radius_m is not None else 80.0
        imm_radius = round(max(base_imm, 80.0 * sev_mult), 1)
        high_radius = round(imm_radius * 2.0, 1)
        caut_radius = round(imm_radius * 3.5, 1)
        downwind_cone = {"active": False, "polygon_coordinates": [], "coordinates": []}
        downwind_bearing = 0.0

    return {
        "incident_center": [incident_lat, incident_lon],
        "emergency_type": emergency_type,
        "severity": severity,
        "immediate_danger": {
            "radius_m": imm_radius,
            "label": "IMMEDIATE DANGER ZONE",
            "description": "High hazard zone — evacuation perimeter.",
            "color": "#ff3b5c",
        },
        "high_risk_zone": {
            "radius_m": high_radius,
            "label": "SECONDARY RISK ZONE",
            "description": "Elevated risk zone — vulnerable to rapid hazard escalation.",
            "color": "#ff8c42",
        },
        "caution_zone": {
            "radius_m": caut_radius,
            "label": "CAUTION / MONITORING ZONE",
            "description": "Buffer perimeter — maintain readiness and follow designated routes.",
            "color": "#ffb800",
        },
        "immediate_danger_radius_m": imm_radius,
        "high_risk_radius_m": high_radius,
        "caution_radius_m": caut_radius,
        "downwind_bearing_deg": round(downwind_bearing, 1),
        "downwind_cone": downwind_cone,
    }


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Computes great-circle distance between two GPS coordinates in meters."""
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = math.sin(delta_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return r * c


class SafetyEvaluationResult(float):
    """Subclass of float that is unpackable as (score, reason) and holds detailed audit attributes."""
    def __new__(
        cls,
        score: float,
        reason: str = "",
        status: str = "SAFE",
        intersects_zone_a: bool = False,
        intersects_zone_b: bool = False,
        intersects_zone_c: bool = False,
        intersects_plume: bool = False,
        min_distance_epicenter_m: float = 0.0,
        min_distance_high_risk_m: float = 0.0,
    ):
        obj = super().__new__(cls, score)
        obj.score = score
        obj.reason = reason
        obj.status = status
        obj.intersects_zone_a = intersects_zone_a
        obj.intersects_zone_b = intersects_zone_b
        obj.intersects_zone_c = intersects_zone_c
        obj.intersects_plume = intersects_plume
        obj.min_distance_epicenter_m = min_distance_epicenter_m
        obj.min_distance_high_risk_m = min_distance_high_risk_m
        return obj

    def __iter__(self):
        return iter((self.score, self.reason))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "safety_score": self.score,
            "reason": self.reason,
            "intersects_zone_a": self.intersects_zone_a,
            "intersects_zone_b": self.intersects_zone_b,
            "intersects_zone_c": self.intersects_zone_c,
            "intersects_plume": self.intersects_plume,
            "min_distance_epicenter_m": self.min_distance_epicenter_m,
            "min_distance_high_risk_m": self.min_distance_high_risk_m,
        }


def evaluate_route_safety(path_coords: List[List[float]], *args, **kwargs) -> SafetyEvaluationResult:
    """
    Evaluates the safety score (0-100%) of an evacuation path based on its
    closest approach to the incident danger perimeter and downwind plume corridor.
    Supports:
      evaluate_route_safety(path_coords, incident_lat, incident_lon, danger_radius_m)
      evaluate_route_safety(path_coords, danger_zones_dict, (incident_lat, incident_lon), danger_radius_m)
    """
    if not path_coords:
        return SafetyEvaluationResult(50.0, "Empty path coordinates", status="CAUTION")

    cone_coords = []
    if args and isinstance(args[0], dict):
        dz = args[0]
        inc_pt = dz.get("incident_center", [12.9716, 77.5946])
        if len(args) >= 2 and isinstance(args[1], (list, tuple)):
            incident_lat, incident_lon = float(args[1][0]), float(args[1][1])
        else:
            incident_lat, incident_lon = float(inc_pt[0]), float(inc_pt[1])

        if len(args) >= 3 and isinstance(args[2], (int, float)):
            radius_a = float(args[2])
        else:
            radius_a = float(dz.get("immediate_danger_radius_m") or dz.get("immediate_danger", {}).get("radius_m", 120.0))

        radius_b = float(dz.get("high_risk_radius_m") or dz.get("high_risk_zone", {}).get("radius_m", radius_a * 2.0))
        radius_c = float(dz.get("caution_radius_m") or dz.get("caution_zone", {}).get("radius_m", radius_a * 4.0))
        dc = dz.get("downwind_cone") or {}
        cone_coords = dc.get("coordinates") or dc.get("polygon_coordinates") or []
    elif len(args) >= 3:
        incident_lat, incident_lon, radius_a = float(args[0]), float(args[1]), float(args[2])
        radius_b = radius_a * 2.0
        radius_c = radius_a * 4.0
    else:
        incident_lat = float(kwargs.get("incident_lat", 12.9716))
        incident_lon = float(kwargs.get("incident_lon", 77.5946))
        radius_a = float(kwargs.get("danger_radius_m", 120.0))
        radius_b = float(kwargs.get("high_risk_radius_m", radius_a * 2.0))
        radius_c = float(kwargs.get("caution_radius_m", radius_a * 4.0))
        cone_coords = kwargs.get("cone_coords", [])

    # Calculate min distance to epicenter and check zone intersections
    min_dist = float("inf")
    intersects_zone_a = False
    intersects_zone_b = False
    intersects_zone_c = False

    for pt in path_coords:
        d = haversine_distance_m(pt[0], pt[1], incident_lat, incident_lon)
        if d < min_dist:
            min_dist = d
        if d <= radius_a:
            intersects_zone_a = True
        if d <= radius_b:
            intersects_zone_b = True
        if d <= radius_c:
            intersects_zone_c = True

    # Check downwind plume cone intersection
    intersects_plume = False
    if cone_coords and len(cone_coords) >= 3:
        try:
            plume_poly = Polygon(cone_coords)
            for pt in path_coords:
                p = Point(pt[0], pt[1])
                if plume_poly.contains(p) or plume_poly.intersects(p) or plume_poly.distance(p) < 1e-6:
                    intersects_plume = True
                    break
        except Exception:
            pass

    min_dist_epicenter = round(min_dist, 1)
    min_dist_high_risk = max(0.0, round(min_dist - radius_b, 1))

    # Scoring & Status Logic
    if intersects_zone_a:
        score = max(10.0, round((min_dist / max(radius_a, 1.0)) * 40.0, 1))
        status = "UNSAFE"
        reason = f"Critical proximity ({min_dist_epicenter:.0f}m): penetrates Immediate Danger Zone"
    elif intersects_plume:
        score = max(15.0, round((min_dist / max(radius_b, 1.0)) * 45.0, 1))
        status = "UNSAFE"
        reason = f"Toxic hazard: route penetrates active downwind smoke/plume corridor"
    elif min_dist <= radius_a:
        score = round(40.0 + ((min_dist - (radius_a * 0.5)) / max(radius_a * 0.5, 1.0)) * 30.0, 1)
        status = "UNSAFE"
        reason = f"Hazard border traversal ({min_dist_epicenter:.0f}m): within Immediate Danger Zone perimeter"
    elif intersects_zone_b:
        score = round(50.0 + ((min_dist - radius_a) / max(radius_b - radius_a, 1.0)) * 25.0, 1)
        status = "CAUTION"
        reason = f"High risk buffer ({min_dist_epicenter:.0f}m): passes through High Risk perimeter"
    elif intersects_zone_c:
        score = round(75.0 + ((min_dist - radius_b) / max(radius_c - radius_b, 1.0)) * 15.0, 1)
        status = "CAUTION"
        reason = f"Caution zone traversal ({min_dist_epicenter:.0f}m): clear of immediate and high-risk zones"
    else:
        score = min(100.0, round(92.0 + (min_dist / 1000.0), 1))
        status = "SAFE"
        reason = f"Optimal safety clearance ({min_dist_epicenter:.0f}m): well outside danger perimeters"

    return SafetyEvaluationResult(
        score=score,
        reason=reason,
        status=status,
        intersects_zone_a=intersects_zone_a,
        intersects_zone_b=intersects_zone_b,
        intersects_zone_c=intersects_zone_c,
        intersects_plume=intersects_plume,
        min_distance_epicenter_m=min_dist_epicenter,
        min_distance_high_risk_m=min_dist_high_risk,
    )
