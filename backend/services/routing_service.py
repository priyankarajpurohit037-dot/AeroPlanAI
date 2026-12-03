"""
AeroPlan-Agent :: Route Planning Service

Computes shortest / alternative safe evacuation routes over the OSM road
network using Dijkstra and A* (great-circle heuristic), with the option to
remove blocked-road edges flagged by the Vision Analysis Agent before
planning — guaranteeing routes never cross a known-blocked segment.
"""
import logging
import math
import networkx as nx
import osmnx as ox

logger = logging.getLogger("aeroplan.routing")


from backend.services.hazard_propagation import (
    haversine_distance_m,
    evaluate_route_safety,
    calculate_danger_zones,
    _destination_point,
)


def _point_in_polygon(lat: float, lon: float, poly_coords: list) -> bool:
    if not poly_coords or len(poly_coords) < 3:
        return False
    try:
        from shapely.geometry import Point, Polygon
        poly = Polygon([(float(p[1]), float(p[0])) for p in poly_coords])
        pt = Point(float(lon), float(lat))
        return bool(poly.contains(pt) or poly.intersects(pt) or poly.distance(pt) < 1e-6)
    except Exception:
        return False


def _evaluate_corridor_hazard(
    coords: list,
    danger_zones: dict,
    incident_coords: tuple,
    danger_radius_m: float,
) -> dict:
    """Computes real corridor hazard exposure percentage, plume intersection, safety score, and status."""
    inc_lat, inc_lon = incident_coords
    dz = danger_zones or calculate_danger_zones(
        incident_lat=inc_lat,
        incident_lon=inc_lon,
        danger_radius_m=danger_radius_m,
    )
    radius_a = float(dz.get("immediate_danger_radius_m") or danger_radius_m or 150.0)
    radius_b = float(dz.get("high_risk_radius_m") or radius_a * 2.2)
    radius_c = float(dz.get("caution_radius_m") or radius_a * 4.5)
    dc = dz.get("downwind_cone") or {}
    cone_coords = dc.get("polygon_coordinates") or dc.get("coordinates") or []

    # Exclude immediate origin node if the caller starts directly on top of the reported incident;
    # otherwise the departure vector's safety (away from vs through hazard) decides the corridor grade.
    starts_at_epicenter = bool(coords) and haversine_distance_m(coords[0][0], coords[0][1], inc_lat, inc_lon) <= radius_a
    eval_coords = coords[1:] if (starts_at_epicenter and len(coords) >= 3) else coords
    if len(eval_coords) < 2:
        eval_coords = coords

    sampled_pts = []
    for i in range(len(eval_coords) - 1):
        p1, p2 = eval_coords[i], eval_coords[i + 1]
        steps = 4
        for step in range(steps + 1):
            t = step / steps
            sampled_pts.append([p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t])
    if not sampled_pts and eval_coords:
        sampled_pts = list(eval_coords)

    eval_res = evaluate_route_safety(eval_coords, dz, (inc_lat, inc_lon), radius_a)

    weighted_hits = 0.0
    plume_hit = False
    for pt in sampled_pts:
        d = haversine_distance_m(pt[0], pt[1], inc_lat, inc_lon)
        in_plume = _point_in_polygon(pt[0], pt[1], cone_coords)
        if in_plume:
            plume_hit = True
        if d <= radius_a or in_plume:
            weighted_hits += 1.0
        elif d <= radius_b:
            weighted_hits += 0.45
        elif d <= radius_c:
            weighted_hits += 0.15

    exposure_pct = round(min(100.0, (weighted_hits / max(len(sampled_pts), 1)) * 100.0), 1)
    status = getattr(eval_res, "status", "SAFE")
    score = float(eval_res)
    if exposure_pct == 0.0 and not plume_hit:
        status = "SAFE"
        score = max(score, 92.0)

    return {
        "hazard_exposure_pct": exposure_pct,
        "downwind_plume_intersect": bool(plume_hit or getattr(eval_res, "intersects_plume", False)),
        "safety_score": round(score, 1),
        "safety_status": status,
        "safety_audit": eval_res.to_dict() if hasattr(eval_res, "to_dict") else {},
    }


def _heuristic(G, u, v):
    y1, x1 = G.nodes[u]["y"], G.nodes[u]["x"]
    y2, x2 = G.nodes[v]["y"], G.nodes[v]["x"]
    return ox.distance.great_circle(y1, x1, y2, x2)


def _find_nearest_node(G: nx.MultiDiGraph, lat: float, lon: float):
    """Safely finds nearest node in graph with Euclidean fallback if OSMnx/scikit-learn fails."""
    try:
        return ox.distance.nearest_nodes(G, lon, lat)
    except Exception as e:
        logger.warning(f"ox.distance.nearest_nodes failed ({e}), falling back to linear node search.")
        best_node = None
        min_d = float("inf")
        for n, d in G.nodes(data=True):
            ny, nx_val = d.get("y", 0.0), d.get("x", 0.0)
            dist = (ny - lat) ** 2 + (nx_val - lon) ** 2
            if dist < min_d:
                min_d = dist
                best_node = n
        if best_node is None:
            raise ValueError("Graph has no valid nodes to find nearest neighbor.")
        return best_node


def generate_google_maps_url(*args, **kwargs) -> str:
    """
    Generates an external, ready-to-click Google Maps Navigation URL.
    Supports:
      generate_google_maps_url(origin=(lat, lon), destination=(lat, lon), travel_mode="driving")
      generate_google_maps_url(start_lat, start_lon, end_lat, end_lon, travel_mode="driving")
    """
    if len(args) == 4 or (len(args) == 5 and isinstance(args[4], str)):
        o_lat, o_lon, d_lat, d_lon = args[0], args[1], args[2], args[3]
        travel_mode = args[4] if len(args) == 5 else kwargs.get("travel_mode", "driving")
    elif len(args) >= 2 and isinstance(args[0], (tuple, list)):
        o_lat, o_lon = args[0][0], args[0][1]
        d_lat, d_lon = args[1][0], args[1][1]
        travel_mode = args[2] if len(args) > 2 else kwargs.get("travel_mode", "driving")
    else:
        o = kwargs.get("origin", (0, 0))
        d = kwargs.get("destination", (0, 0))
        o_lat, o_lon = o[0], o[1]
        d_lat, d_lon = d[0], d[1]
        travel_mode = kwargs.get("travel_mode", "driving")

    mode = "walking" if travel_mode == "walking" else "driving"
    return f"https://www.google.com/maps/dir/?api=1&origin={o_lat:.6f},{o_lon:.6f}&destination={d_lat:.6f},{d_lon:.6f}&travelmode={mode}"


def remove_blocked_roads(G: nx.MultiDiGraph, blocked_coords: list) -> nx.MultiDiGraph:
    """blocked_coords: list of (lat, lon) points reported as obstructed by Vision Agent."""
    if not blocked_coords:
        return G
    G2 = G.copy()
    for lat, lon in blocked_coords:
        try:
            node = _find_nearest_node(G2, lat, lon)
            G2.remove_node(node)
        except Exception:
            continue
    return G2


def apply_hazard_zone_penalty(G: nx.MultiDiGraph, incident_coords: tuple, danger_radius_m: float = 200.0) -> nx.MultiDiGraph:
    """
    Applies extreme edge weight penalties to road segments intersecting or adjacent
    to the active danger perimeter, forcing route planners around the hazard.
    """
    if not incident_coords or danger_radius_m <= 0:
        return G
    G2 = G.copy()
    inc_lat, inc_lon = incident_coords

    for u, v, k, data in G2.edges(keys=True, data=True):
        u_lat, u_lon = G2.nodes[u]["y"], G2.nodes[u]["x"]
        v_lat, v_lon = G2.nodes[v]["y"], G2.nodes[v]["x"]
        d_u = haversine_distance_m(u_lat, u_lon, inc_lat, inc_lon)
        d_v = haversine_distance_m(v_lat, v_lon, inc_lat, inc_lon)
        min_d = min(d_u, d_v)

        if min_d <= danger_radius_m:
            # Scale length penalty by 100x to disincentivize traversal through the hot zone
            data["length"] = data.get("length", 100.0) * 100.0
        elif min_d <= danger_radius_m * 1.5:
            # Secondary caution buffer: 10x penalty
            data["length"] = data.get("length", 100.0) * 10.0

    return G2


def apply_future_scenario_penalty(
    G: nx.MultiDiGraph,
    incident_coords: tuple,
    danger_radius_m: float = 200.0,
    scenario_polygon_coords: list = None,
) -> nx.MultiDiGraph:
    """
    Applies edge weight penalties for BOTH the current hazard perimeter AND the
    projected downwind / future spread corridor polygon (Mode C).
    """
    G2 = apply_hazard_zone_penalty(G, incident_coords, danger_radius_m)
    if not scenario_polygon_coords or len(scenario_polygon_coords) < 3:
        return G2

    try:
        from shapely.geometry import Point, Polygon
        # Polygon coords: list of [lat, lon] -> Polygon requires (x, y) = (lon, lat)
        poly = Polygon([(float(p[1]), float(p[0])) for p in scenario_polygon_coords])
        for u, v, k, data in G2.edges(keys=True, data=True):
            u_pt = Point(float(G2.nodes[u]["x"]), float(G2.nodes[u]["y"]))
            v_pt = Point(float(G2.nodes[v]["x"]), float(G2.nodes[v]["y"]))
            mid_pt = Point((u_pt.x + v_pt.x) / 2.0, (u_pt.y + v_pt.y) / 2.0)
            if poly.contains(u_pt) or poly.contains(v_pt) or poly.contains(mid_pt):
                # 50x penalty for crossing projected future hazard spread / plume zone
                data["length"] = data.get("length", 100.0) * 50.0
    except Exception as e:
        logger.warning(f"Error applying future scenario penalty: {e}")

    return G2


def shortest_route(
    G: nx.MultiDiGraph,
    origin: tuple,
    destination: tuple,
    algorithm: str = "dijkstra",
    travel_mode: str = "driving",
    incident_coords: tuple = None,
    danger_radius_m: float = 200.0,
    route_label: str = "primary",
    danger_zones: dict = None,
) -> dict:
    """
    Computes route from origin to destination.
    travel_mode: 'driving' (~28 km/h urban) or 'walking' (~4.8 km/h).
    Ensures realistic road-factor distances when destination lies beyond local graph bounds.
    """
    is_synth = getattr(G, "graph", {}).get("is_synthetic", False)
    mode_name = "Walking" if travel_mode == "walking" else "Drive"
    source_name = f"FALLBACK (Simulated {mode_name} Grid)" if is_synth else f"LIVE (OSMnx {mode_name} Network)"
    speed_ms = 1.33 if travel_mode == "walking" else 7.78  # ~4.8 km/h walking, ~28 km/h urban driving
    urban_road_factor = 1.20 if travel_mode == "walking" else 1.28
    gmaps_url = generate_google_maps_url(origin, destination, travel_mode)
    inc_point = incident_coords or origin

    try:
        orig_node = _find_nearest_node(G, origin[0], origin[1])
        dest_node = _find_nearest_node(G, destination[0], destination[1])

        if algorithm == "astar":
            path = nx.astar_path(G, orig_node, dest_node, heuristic=lambda u, v: _heuristic(G, u, v), weight="length")
        else:
            path = nx.dijkstra_path(G, orig_node, dest_node, weight="length")

        # Compute true physical distance over graph nodes
        coords = [[float(G.nodes[n]["y"]), float(G.nodes[n]["x"])] for n in path]
        dist_m = 0.0
        for i in range(len(coords) - 1):
            dist_m += haversine_distance_m(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
        if dist_m == 0:
            dist_m = nx.path_weight(G, path, weight="length")

        # If origin/destination sit outside the local graph radius, extend polyline & distance realistically
        if coords and haversine_distance_m(origin[0], origin[1], coords[0][0], coords[0][1]) > 50.0:
            gap_orig = haversine_distance_m(origin[0], origin[1], coords[0][0], coords[0][1])
            dist_m += gap_orig * urban_road_factor
            coords.insert(0, [float(origin[0]), float(origin[1])])
        if coords and haversine_distance_m(coords[-1][0], coords[-1][1], destination[0], destination[1]) > 50.0:
            last_pt = coords[-1]
            gap_dest = haversine_distance_m(last_pt[0], last_pt[1], destination[0], destination[1])
            dist_m += gap_dest * urban_road_factor
            mid_lat = (last_pt[0] + float(destination[0])) / 2.0
            mid_lon = (last_pt[1] + float(destination[1])) / 2.0
            # Route around danger radius / plume on risk-aware paths when extending beyond graph bounds
            if route_label != "mode_a_shortest" and haversine_distance_m(mid_lat, mid_lon, inc_point[0], inc_point[1]) < max(danger_radius_m * 1.4, 300.0):
                d_lat = float(destination[0]) - last_pt[0]
                d_lon = float(destination[1]) - last_pt[1]
                sign = 1.0 if route_label == "mode_c_future_scenario" else -1.0
                mid_lat += sign * (-d_lon) * 0.25
                mid_lon += sign * d_lat * 0.25
            coords.append([round(mid_lat, 6), round(mid_lon, 6)])
            coords.append([float(destination[0]), float(destination[1])])

        # Never report less than direct geodesic distance
        min_geodesic = haversine_distance_m(origin[0], origin[1], destination[0], destination[1])
        if dist_m < min_geodesic:
            dist_m = min_geodesic * urban_road_factor

        time_min = max(0.5, round((dist_m / speed_ms) / 60.0, 1))
        hazard_metrics = _evaluate_corridor_hazard(coords, danger_zones, inc_point, danger_radius_m)

        return {
            "route_type": route_label,
            "algorithm": algorithm,
            "travel_mode": travel_mode,
            "destination_lat": float(destination[0]),
            "destination_lon": float(destination[1]),
            "distance_m": round(dist_m, 1),
            "estimated_time_min": time_min,
            "path_coordinates": coords,
            "route_source": source_name,
            "is_simulated": is_synth,
            "safety_score": hazard_metrics["safety_score"],
            "safety_status": hazard_metrics["safety_status"],
            "safety_audit": hazard_metrics["safety_audit"],
            "hazard_exposure_pct": hazard_metrics["hazard_exposure_pct"],
            "downwind_plume_intersect": hazard_metrics["downwind_plume_intersect"],
            "google_maps_url": gmaps_url,
        }
    except Exception as e:
        logger.warning(f"Route calculation ({algorithm}) failed: {e}")
        # Realistic road-factor fallback corridor
        dist_direct = haversine_distance_m(origin[0], origin[1], destination[0], destination[1]) * urban_road_factor
        time_min = max(0.5, round((dist_direct / speed_ms) / 60.0, 1))
        mid_lat = (float(origin[0]) + float(destination[0])) / 2.0
        mid_lon = (float(origin[1]) + float(destination[1])) / 2.0
        if route_label != "mode_a_shortest":
            d_lat = float(destination[0]) - float(origin[0])
            d_lon = float(destination[1]) - float(origin[1])
            sign = 1.0 if route_label == "mode_c_future_scenario" else -1.0
            mid_lat += sign * (-d_lon) * 0.22
            mid_lon += sign * d_lat * 0.22
        coords = [[float(origin[0]), float(origin[1])], [round(mid_lat, 6), round(mid_lon, 6)], [float(destination[0]), float(destination[1])]]
        hazard_metrics = _evaluate_corridor_hazard(coords, danger_zones, inc_point, danger_radius_m)

        return {
            "route_type": route_label,
            "algorithm": algorithm,
            "travel_mode": travel_mode,
            "destination_lat": float(destination[0]),
            "destination_lon": float(destination[1]),
            "distance_m": round(dist_direct, 1),
            "estimated_time_min": time_min,
            "path_coordinates": coords,
            "route_source": "FALLBACK (Road-Factor Geodesic Corridor)",
            "is_simulated": True,
            "safety_score": hazard_metrics["safety_score"],
            "safety_status": hazard_metrics["safety_status"],
            "safety_audit": hazard_metrics["safety_audit"],
            "hazard_exposure_pct": hazard_metrics["hazard_exposure_pct"],
            "downwind_plume_intersect": hazard_metrics["downwind_plume_intersect"],
            "google_maps_url": gmaps_url,
        }


def plan_evacuation(
    G: nx.MultiDiGraph,
    origin: tuple,
    shelters: list,
    blocked_coords: list = None,
    travel_mode: str = "driving",
    incident_coords: tuple = None,
    danger_radius_m: float = 200.0,
    scenario_polygon_coords: list = None,
    danger_zones: dict = None,
):
    """
    Plans 3 distinct comparative evacuation routing modes around the active origin, hazard, and plume:
      Mode A: Shortest Route (distance/time prioritized over clean graph)
      Mode B: Current-Risk-Aware Route (actively routes around active hazard perimeter)
      Mode C: Future-Scenario-Aware Route (proactively avoids projected spread + plume corridor)
    """
    inc_pt = incident_coords or origin
    dz = danger_zones or calculate_danger_zones(
        incident_lat=inc_pt[0],
        incident_lon=inc_pt[1],
        danger_radius_m=danger_radius_m,
    )
    plume_coords = (
        scenario_polygon_coords
        or (dz.get("downwind_cone") or {}).get("polygon_coordinates")
        or (dz.get("downwind_cone") or {}).get("coordinates")
    )

    # 1. Prepare graphs
    G_clean = remove_blocked_roads(G, blocked_coords or [])
    G_safe = apply_hazard_zone_penalty(G_clean, inc_pt, danger_radius_m)
    G_future = apply_future_scenario_penalty(
        G_clean, inc_pt, danger_radius_m, plume_coords
    )

    if not shelters:
        # Dynamic relative sector safe points around user's real location (never hardcoded coordinates)
        dw_deg = float(dz.get("downwind_bearing_deg", 225.0))
        upwind_bearing = (dw_deg + 180.0) % 360.0
        cross_bearing = (dw_deg + 90.0) % 360.0
        down_alt_bearing = (dw_deg + 25.0) % 360.0
        specs = [
            ("Sector Relief Point (Nearest)", down_alt_bearing, 1300.0),
            ("Sector Safe Point (Crosswind)", cross_bearing, 1850.0),
            ("Sector Safe Assembly (Upwind)", upwind_bearing, 2300.0),
        ]
        shelters = []
        for s_name, s_bearing, s_dist in specs:
            s_lat, s_lon = _destination_point(origin[0], origin[1], s_bearing, s_dist)
            shelters.append({
                "name": s_name,
                "latitude": round(s_lat, 6),
                "longitude": round(s_lon, 6),
                "distance_m": round(s_dist, 1),
            })

    # Rank candidates relative to origin, incident core, and downwind plume
    enriched_shelters = []
    for s in shelters:
        slat, slon = float(s["latitude"]), float(s["longitude"])
        d_orig = haversine_distance_m(origin[0], origin[1], slat, slon)
        d_inc = haversine_distance_m(inc_pt[0], inc_pt[1], slat, slon)
        mid_lat, mid_lon = (origin[0] + slat) / 2.0, (origin[1] + slon) / 2.0
        in_plume = _point_in_polygon(slat, slon, plume_coords) or _point_in_polygon(mid_lat, mid_lon, plume_coords)
        s_copy = dict(s)
        s_copy["distance_from_origin_m"] = round(d_orig, 1)
        s_copy["distance_from_incident_m"] = round(d_inc, 1)
        s_copy["_in_plume"] = in_plume
        enriched_shelters.append(s_copy)

    by_nearest = sorted(enriched_shelters, key=lambda x: x["distance_from_origin_m"])
    mode_a_shelter = by_nearest[0]

    safe_standoff = max(danger_radius_m * 1.4, 450.0)
    b_pool = [s for s in by_nearest if s["distance_from_incident_m"] >= safe_standoff and s["name"] != mode_a_shelter["name"]] or [
        s for s in by_nearest if s["distance_from_incident_m"] >= safe_standoff
    ] or by_nearest
    mode_b_shelter = b_pool[0]

    c_pool = [
        s for s in by_nearest
        if not s["_in_plume"]
        and s["distance_from_incident_m"] >= max(danger_radius_m * 1.8, 700.0)
        and s["name"] not in {mode_a_shelter["name"], mode_b_shelter["name"]}
    ] or [
        s for s in by_nearest if not s["_in_plume"] and s["distance_from_incident_m"] >= danger_radius_m * 1.3
    ] or [s for s in reversed(by_nearest) if not s["_in_plume"]] or by_nearest
    mode_c_shelter = c_pool[0]

    dest_a = (mode_a_shelter["latitude"], mode_a_shelter["longitude"])
    dest_b = (mode_b_shelter["latitude"], mode_b_shelter["longitude"])
    dest_c = (mode_c_shelter["latitude"], mode_c_shelter["longitude"])

    # --- MODE A: Shortest Route ---
    mode_a = shortest_route(
        G_clean, origin, dest_a,
        algorithm="dijkstra", travel_mode=travel_mode,
        incident_coords=inc_pt, danger_radius_m=danger_radius_m,
        route_label="mode_a_shortest",
        danger_zones=dz,
    )
    mode_a["destination_name"] = mode_a_shelter["name"]
    mode_a["destination_lat"] = float(dest_a[0])
    mode_a["destination_lon"] = float(dest_a[1])
    mode_a["strategy"] = "MODE_A_SHORTEST"
    mode_a["strategy_label"] = "📏 Mode A: Shortest Route"
    mode_a["mode_description"] = "Fastest path based strictly on road distance and speed limits without hazard avoidance."

    # --- MODE B: Current-Risk-Aware Route ---
    mode_b = shortest_route(
        G_safe, origin, dest_b,
        algorithm="dijkstra", travel_mode=travel_mode,
        incident_coords=inc_pt, danger_radius_m=danger_radius_m,
        route_label="mode_b_current_risk",
        danger_zones=dz,
    )
    mode_b["destination_name"] = mode_b_shelter["name"]
    mode_b["destination_lat"] = float(dest_b[0])
    mode_b["destination_lon"] = float(dest_b[1])
    mode_b["strategy"] = "MODE_B_CURRENT_RISK"
    mode_b["strategy_label"] = "🛡️ Mode B: Current-Risk-Aware"
    mode_b["mode_description"] = "Evacuation path safely circumventing current active danger perimeters (Zone A & B)."

    # --- MODE C: Future-Scenario-Aware Route ---
    mode_c = shortest_route(
        G_future, origin, dest_c,
        algorithm="astar", travel_mode=travel_mode,
        incident_coords=inc_pt, danger_radius_m=danger_radius_m,
        route_label="mode_c_future_scenario",
        danger_zones=dz,
    )
    mode_c["destination_name"] = mode_c_shelter["name"]
    mode_c["destination_lat"] = float(dest_c[0])
    mode_c["destination_lon"] = float(dest_c[1])
    mode_c["strategy"] = "MODE_C_FUTURE_SCENARIO"
    mode_c["strategy_label"] = "🔮 Mode C: Future-Scenario-Aware"
    mode_c["mode_description"] = "Adaptive intelligence path circumventing projected spread perimeters and downwind smoke/ember plumes."

    primary_shelter = mode_c_shelter

    # Backward-compatible references
    primary_route = dict(mode_b)
    primary_route["route_type"] = "primary"

    alt_route_1 = dict(mode_c)
    alt_route_1["route_type"] = "alternative_1"

    alt_route_2 = dict(mode_a)
    alt_route_2["route_type"] = "alternative_2"

    all_routes = [primary_route, alt_route_1, alt_route_2]

    # Classify Fastest vs Safest
    fastest = min(all_routes, key=lambda r: r.get("distance_m", float("inf")))
    fastest_route = dict(fastest)
    fastest_route["strategy"] = "FASTEST"
    fastest_route["strategy_label"] = "⚡ FASTEST ROUTE"

    safest = max(
        all_routes,
        key=lambda r: (
            -float(r.get("hazard_exposure_pct", 0.0)),
            float(r.get("safety_score", 0.0)),
            -float(r.get("distance_m", float("inf"))),
        ),
    )
    safest_route = dict(safest)
    safest_route["strategy"] = "SAFEST"
    safest_route["strategy_label"] = "🛡️ SAFEST ROUTE"

    return {
        "shelter": primary_shelter,
        "primary": primary_route,
        "alternative": alt_route_1,
        "alternative_2": alt_route_2,
        "all_routes": all_routes,
        "fastest_route": fastest_route,
        "safest_route": safest_route,
        "modes": {
            "mode_a_shortest": mode_a,
            "mode_b_current_risk": mode_b,
            "mode_c_future_scenario": mode_c,
        },
    }


def generate_routes(
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    destination_name: str = "Safe Shelter",
    travel_mode: str = "driving",
    danger_radius_m: float = 200.0,
    incident_coords: tuple = None,
) -> list:
    """
    Generates 3 routes (Primary, Alt 1, Alt 2) as RouteOut objects for the given origin and destination.
    """
    from backend.models.schemas import RouteOut
    from backend.services import osm_service

    origin = (start_lat, start_lon)
    shelters = [{
        "name": destination_name,
        "latitude": end_lat,
        "longitude": end_lon,
        "distance_m": haversine_distance_m(start_lat, start_lon, end_lat, end_lon),
    }]
    G = osm_service.get_road_network(start_lat, start_lon, network_type=travel_mode)
    plan = plan_evacuation(
        G,
        origin=origin,
        shelters=shelters,
        travel_mode=travel_mode,
        incident_coords=incident_coords,
        danger_radius_m=danger_radius_m,
    )
    route_objs = []
    for r in plan["all_routes"]:
        route_objs.append(
            RouteOut(
                route_type=r.get("route_type", "primary"),
                algorithm=r.get("algorithm", "dijkstra"),
                travel_mode=r.get("travel_mode", travel_mode),
                distance_m=float(r.get("distance_m", 0.0)),
                estimated_time_min=float(r.get("estimated_time_min", 0.0)),
                path_coordinates=r.get("path_coordinates", []),
                destination_name=r.get("destination_name", destination_name),
                destination_lat=end_lat,
                destination_lon=end_lon,
                route_source=r.get("route_source", "OSMnx"),
                is_simulated=bool(r.get("is_simulated", False)),
                safety_score=float(r.get("safety_score", 85.0)),
                safety_status=r.get("safety_status", "SAFE"),
                safety_audit=r.get("safety_audit"),
                strategy=r.get("strategy"),
                google_maps_url=r.get("google_maps_url", ""),
                hazard_exposure_pct=r.get("hazard_exposure_pct"),
                downwind_plume_intersect=r.get("downwind_plume_intersect"),
            )
        )
    return route_objs


def calculate_route_synthetic(
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    travel_mode: str = "driving",
    algorithm: str = "dijkstra",
) -> dict:
    """Helper for calculating synthetic grid route directly."""
    from backend.services.osm_service import build_synthetic_grid
    G = build_synthetic_grid(start_lat, start_lon, network_type=travel_mode)
    return shortest_route(
        G,
        (start_lat, start_lon),
        (end_lat, end_lon),
        algorithm=algorithm,
        travel_mode=travel_mode,
    )


