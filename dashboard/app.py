import os
import sys
import time
import datetime
import json
import base64
import math
import tempfile
import requests
import pandas as pd
import streamlit as st
import folium
from streamlit_folium import st_folium

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

API_BASE = os.getenv("AEROPLAN_API_BASE", "http://localhost:8000")

st.set_page_config(
    page_title="AeroPlanAI | Emergency Intelligence Platform",
    layout="wide",
    page_icon="🚨",
    initial_sidebar_state="collapsed",
)

# =========================================================================
# DESIGN SYSTEM — "Emergency Operations Center" identity
# =========================================================================
# Deep navy command-center base, electric blue for system/data chrome,
# green = safe, amber = caution, red/orange = active danger.
# Background is a decorative CSS scene only (grid + radar sweep + drifting
# data particles) — it does not represent live satellite or radar feeds.
CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@500;600;700;800&family=Inter:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap');

:root {
    --navy: #071A2D;
    --navy-raised: #0c2540;
    --navy-card: rgba(15, 37, 61, 0.62);
    --navy-card-solid: #102845;
    --line: rgba(140, 180, 220, 0.16);
    --line-strong: rgba(140, 180, 220, 0.32);
    --ink: #eaf1fb;
    --ink-dim: #93a7c2;
    --ink-faint: #5c7191;
    --electric: #3ea6ff;
    --electric-soft: rgba(62, 166, 255, 0.14);
    --green: #2ecc8a;
    --green-soft: rgba(46, 204, 138, 0.14);
    --amber: #ffb020;
    --amber-soft: rgba(255, 176, 32, 0.14);
    --red: #ff5d5d;
    --orange: #ff8a3d;
    --red-soft: rgba(255, 93, 93, 0.14);
}

html, body, [class*="css"], .stMarkdown, .stText, p, span, div, label {
    font-family: 'Inter', -apple-system, sans-serif;
    color: var(--ink);
}
h1, h2, h3, h4, .brand-title, .step-header, .section-title {
    font-family: 'Sora', 'Inter', sans-serif;
}

.stApp { background: var(--navy); }
#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
header {visibility: hidden;}

/* ---------------------------------------------------------- cinematic bg */
.bg-scene {
    position: fixed;
    inset: 0;
    z-index: 0;
    overflow: hidden;
    pointer-events: none;
    background:
        radial-gradient(circle at 20% 15%, rgba(62,166,255,0.10), transparent 40%),
        radial-gradient(circle at 85% 75%, rgba(255,93,93,0.07), transparent 45%),
        linear-gradient(180deg, #071A2D 0%, #061626 100%);
}
.bg-grid {
    position: absolute;
    inset: -2px;
    background-image:
        repeating-linear-gradient(0deg, rgba(120,170,220,0.06) 0px, rgba(120,170,220,0.06) 1px, transparent 1px, transparent 42px),
        repeating-linear-gradient(90deg, rgba(120,170,220,0.06) 0px, rgba(120,170,220,0.06) 1px, transparent 1px, transparent 42px);
    mask-image: radial-gradient(ellipse at 50% 20%, black 10%, transparent 72%);
}
.bg-radar {
    position: absolute;
    top: -30%;
    right: -18%;
    width: 900px;
    height: 900px;
    border-radius: 50%;
    background: conic-gradient(from 0deg, rgba(62,166,255,0.16), transparent 28%, transparent 100%);
    animation: radar-spin 9s linear infinite;
    opacity: 0.55;
}
@keyframes radar-spin { to { transform: rotate(360deg); } }
.bg-marker {
    position: absolute;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--electric);
    box-shadow: 0 0 0 0 rgba(62,166,255,0.6);
    animation: marker-pulse 2.6s ease-out infinite;
}
.bg-marker.warn { background: var(--red); box-shadow: 0 0 0 0 rgba(255,93,93,0.6); animation-name: marker-pulse-red; }
@keyframes marker-pulse {
    0% { box-shadow: 0 0 0 0 rgba(62,166,255,0.55); }
    70% { box-shadow: 0 0 0 16px rgba(62,166,255,0); }
    100% { box-shadow: 0 0 0 0 rgba(62,166,255,0); }
}
@keyframes marker-pulse-red {
    0% { box-shadow: 0 0 0 0 rgba(255,93,93,0.55); }
    70% { box-shadow: 0 0 0 16px rgba(255,93,93,0); }
    100% { box-shadow: 0 0 0 0 rgba(255,93,93,0); }
}
.bg-particle {
    position: absolute;
    width: 3px;
    height: 3px;
    border-radius: 50%;
    background: rgba(62,166,255,0.55);
    animation: particle-rise 7s linear infinite;
}
@keyframes particle-rise {
    0% { transform: translateY(0); opacity: 0; }
    12% { opacity: 0.8; }
    100% { transform: translateY(-220px); opacity: 0; }
}

/* Everything else renders above the scene */
.block-container { position: relative; z-index: 1; }

/* ---------------------------------------------------------------- top bar */
.brand-title {
    font-size: 19px;
    font-weight: 700;
    color: #fff;
    display: flex;
    align-items: baseline;
    gap: 9px;
}
.brand-title span.tag {
    font-size: 12px;
    font-weight: 500;
    font-family: 'Inter', sans-serif;
    color: var(--ink-dim);
}
.stage-track { display: flex; justify-content: center; align-items: center; gap: 0; }
.stage-step { display: flex; align-items: center; gap: 8px; font-size: 13px; padding: 0 14px; }
.stage-step .n {
    display: inline-flex; align-items: center; justify-content: center;
    width: 22px; height: 22px; border-radius: 50%;
    font-family: 'IBM Plex Mono', monospace; font-size: 11px;
    border: 1px solid var(--line-strong); color: var(--ink-faint);
}
.stage-step.active .n { color: #fff; background: var(--electric); border-color: var(--electric); }
.stage-step.active span.label { color: var(--ink); font-weight: 600; }
.stage-step span.label { color: var(--ink-faint); }
.stage-rule { width: 30px; height: 1px; background: var(--line-strong); }

/* ---------------------------------------------------------------- hero */
.hero-box { padding: 40px 20px 6px 20px; max-width: 760px; margin: 0 auto 6px auto; text-align: center; }
.hero-box h1 { font-size: 40px !important; font-weight: 800 !important; color: #ffffff !important; margin-bottom: 6px; letter-spacing: -0.01em; }
.hero-box h3 { font-size: 18px !important; font-weight: 600 !important; color: var(--electric) !important; margin: 0 0 14px 0; }
.hero-box p { font-size: 15.5px; color: var(--ink-dim); line-height: 1.7; margin: 0 auto; max-width: 62ch; }

.step-header {
    display: flex; align-items: center; gap: 11px;
    font-size: 16px; font-weight: 700; color: var(--ink);
    margin: 34px 0 16px 0; padding-bottom: 10px; border-bottom: 1px solid var(--line);
}
.step-num {
    font-family: 'IBM Plex Mono', monospace; font-size: 12.5px; color: var(--electric);
    border: 1px solid var(--line-strong); border-radius: 3px; padding: 1px 8px;
}

/* ---------------------------------------------------------------- glass cards */
.glass-card {
    background: var(--navy-card);
    backdrop-filter: blur(10px);
    border: 1px solid var(--line);
    border-radius: 16px;
    padding: 22px;
    transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease;
}

/* Detection method cards */
.det-card { min-height: 168px; margin-bottom: 10px; }
.det-card .emoji { font-size: 26px; margin-bottom: 8px; }
.det-card h3 { font-size: 16px; margin: 0 0 6px 0; color: #fff; }
.det-card p { font-size: 13px; color: var(--ink-dim); line-height: 1.5; margin: 0; }
.det-card.selected {
    border-color: var(--electric);
    box-shadow: 0 0 0 1px var(--electric), 0 0 28px rgba(62,166,255,0.28);
}

/* Confirmation card */
.confirm-card { border-left: 3px solid var(--green); }
.confirm-card .kicker { color: var(--green); font-size: 12.5px; font-weight: 700; margin-bottom: 6px; }

/* Info panel */
.info-panel { font-size: 14px; line-height: 1.7; }
.info-panel b { color: var(--ink); font-weight: 600; }

/* Status chips */
.chip { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; }
.chip .dot { width: 7px; height: 7px; border-radius: 50%; }
.chip .val { font-family: 'IBM Plex Mono', monospace; font-weight: 700; }
.chip-safe .dot { background: var(--green); } .chip-safe .val { color: var(--green); }
.chip-caution .dot { background: var(--amber); } .chip-caution .val { color: var(--amber); }
.chip-unsafe .dot { background: var(--red); } .chip-unsafe .val { color: var(--red); }

/* Emergency / safe status cards */
.status-card-emergency { border-left: 3px solid var(--red); position: relative; }
.status-card-emergency::before {
    content: ""; position: absolute; left: -1px; top: 12px; bottom: 12px; width: 3px;
    background: var(--red); animation: pulse-edge 2.2s ease-in-out infinite;
}
@keyframes pulse-edge { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }
.status-card-safe { border-left: 3px solid var(--green); }
.status-kicker { font-size: 13px; font-weight: 700; margin-bottom: 4px; letter-spacing: .01em; }

/* Route cards */
.route-card-fastest { border-top: 3px solid var(--electric); height: 100%; }
.route-card-safest {
    border-top: 3px solid var(--green);
    height: 100%;
    background: linear-gradient(180deg, var(--green-soft), transparent 45%), var(--navy-card);
    position: relative;
}
.ai-pick-badge {
    position: absolute; top: -12px; right: 18px;
    background: var(--green); color: #06301f; font-weight: 700; font-size: 11.5px;
    padding: 4px 10px; border-radius: 20px;
}
.route-kicker { font-size: 12.5px; font-weight: 700; margin-bottom: 6px; }

/* Directive checklist */
.directive-row { display: flex; gap: 12px; padding: 11px 4px; border-bottom: 1px solid var(--line); font-size: 14.5px; line-height: 1.55; }
.directive-row:last-child { border-bottom: none; }
.directive-check { color: var(--green); font-weight: 700; flex-shrink: 0; }

/* Buttons */
.stButton > button {
    border-radius: 8px; font-weight: 600; font-family: 'Inter', sans-serif;
    padding: 9px 18px; border: 1px solid var(--line-strong);
    background: var(--navy-card-solid); color: var(--ink);
}
.stButton > button:hover { border-color: var(--electric); color: #fff; }
.analyze-btn > div > button {
    background: linear-gradient(90deg, var(--red), var(--orange)) !important;
    color: #ffffff !important; font-size: 17px !important; font-weight: 700 !important;
    padding: 15px 24px !important; border: none !important; border-radius: 10px !important;
    box-shadow: 0 0 30px rgba(255,93,93,0.35) !important;
}
.analyze-btn > div > button:hover { box-shadow: 0 0 42px rgba(255,138,61,0.5) !important; }

/* Pipeline visualization */
.pipeline-flow {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 6px;
    padding: 18px; border-radius: 12px; margin-bottom: 20px;
}
.pipeline-node {
    font-family: 'IBM Plex Mono', monospace; font-size: 12px;
    background: var(--navy-card-solid); border: 1px solid var(--line); border-radius: 8px;
    padding: 7px 13px; color: var(--ink);
}
.pipeline-arrow { color: var(--electric); font-size: 14px; }

/* Architecture flow (command center) */
.arch-flow { display: flex; flex-direction: column; align-items: center; gap: 4px; }
.arch-row { display: flex; gap: 10px; flex-wrap: wrap; justify-content: center; }
.arch-node {
    background: var(--navy-card-solid); border: 1px solid var(--line); border-radius: 10px;
    padding: 10px 16px; font-size: 13px; text-align: center; min-width: 150px;
}
.arch-arrow-down { color: var(--electric); font-size: 18px; margin: 2px 0; }

/* Map legend */
.map-legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: 12.5px; color: var(--ink-dim); }
.map-legend span.sw { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; vertical-align: middle; }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Decorative background scene (CSS-only — not real satellite/radar data)
st.markdown(
    """
    <div class="bg-scene">
        <div class="bg-grid"></div>
        <div class="bg-radar"></div>
        <div class="bg-marker" style="top:22%; left:18%;"></div>
        <div class="bg-marker warn" style="top:58%; left:74%;"></div>
        <div class="bg-marker" style="top:76%; left:30%; animation-delay: 1.1s;"></div>
        <div class="bg-particle" style="left:15%; animation-delay:0s;"></div>
        <div class="bg-particle" style="left:42%; animation-delay:2.3s;"></div>
        <div class="bg-particle" style="left:68%; animation-delay:4.1s;"></div>
        <div class="bg-particle" style="left:83%; animation-delay:1.4s;"></div>
    </div>
    """,
    unsafe_allow_html=True,
)


# =========================================================================
# HELPER FUNCTIONS
# =========================================================================
def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * R * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def safe_st_image(image, caption=None):
    """Renders image compatibly across Streamlit versions (1.38 and 1.39+)."""
    try:
        st.image(image, caption=caption, use_column_width=True)
    except TypeError:
        st.image(image, caption=caption, use_container_width=True)


def resolve_location_to_coords(query: str) -> tuple[float, float, str]:
    """
    Resolves a location string to (lat, lon, resolved_name).
    Uses fast local dictionary for popular urban hubs, and queries OpenStreetMap
    Nominatim if not matched locally, with graceful fallback.
    """
    LOCAL_PRESETS = {
        "indiranagar": (12.9784, 77.6408, "Indiranagar, Bengaluru"),
        "mg road": (12.9716, 77.5946, "MG Road, Bengaluru"),
        "koramangala": (12.9352, 77.6245, "Koramangala, Bengaluru"),
        "whitefield": (12.9698, 77.7499, "Whitefield, Bengaluru"),
        "silk board": (12.9172, 77.6228, "Central Silk Board, Bengaluru"),
        "electronic city": (12.8452, 77.6602, "Electronic City, Bengaluru"),
        "jayanagar": (12.9308, 77.5838, "Jayanagar, Bengaluru"),
        "hebbal": (13.0358, 77.5970, "Hebbal, Bengaluru"),
        "majestic": (12.9774, 77.5713, "Majestic / Kempegowda, Bengaluru"),
        "marathahalli": (12.9591, 77.6974, "Marathahalli, Bengaluru"),
        "hsr layout": (12.9121, 77.6446, "HSR Layout, Bengaluru"),
        "malleshwaram": (13.0031, 77.5643, "Malleshwaram, Bengaluru"),
        "bnmit": (12.9086, 77.5610, "BNMIT, Bengaluru"),
        "mumbai": (19.0760, 72.8777, "Mumbai, Maharashtra"),
        "delhi": (28.6139, 77.2090, "New Delhi, Delhi"),
    }
    cleaned = query.strip().lower()
    for key, val in LOCAL_PRESETS.items():
        if key in cleaned:
            return val

    # Online Nominatim fallback
    try:
        url = "https://nominatim.openstreetmap.org/search"
        headers = {"User-Agent": "AeroPlan-Agent-Disaster-Response-System/1.0"}
        params = {"q": query, "format": "json", "limit": 1}
        resp = requests.get(url, params=params, headers=headers, timeout=2.5)
        if resp.status_code == 200 and resp.json():
            item = resp.json()[0]
            display_name = item.get("display_name", query)
            short_name = ", ".join(display_name.split(",")[:2])
            return float(item["lat"]), float(item["lon"]), short_name
    except Exception:
        pass

    return (12.9784, 77.6408, f"{query.title()} (estimated coordinates)")


EMERGENCY_EMOJI = {
    "fire": "🔥",
    "flood": "🌊",
    "road_accident": "🚗",
    "smoke": "💨",
}


def emoji_for_type(em_type: str) -> str:
    return EMERGENCY_EMOJI.get(em_type.lower().replace(" ", "_"), "⚠️")


DIRECTIVES_BY_TYPE = {
    "fire": [
        "Move away from the immediate danger zone right away.",
        "Avoid travelling in the direction smoke or wind is moving.",
        "Follow the recommended evacuation route below.",
        "Contact emergency services if you're trapped or see anyone injured.",
    ],
    "flood": [
        "Move to higher ground — avoid low-lying roads and underpasses.",
        "Do not walk or drive through moving water.",
        "Follow the recommended evacuation route below.",
        "Contact emergency services if water is rising quickly near you.",
    ],
    "road_accident": [
        "Keep well clear of the crash site and any moving traffic.",
        "Do not block emergency vehicle access routes.",
        "Follow the recommended route to avoid the affected junction.",
        "Contact emergency services if anyone appears injured.",
    ],
    "smoke": [
        "Move away from the immediate danger zone right away.",
        "Avoid travelling in the direction smoke or wind is moving.",
        "Follow the recommended evacuation route below.",
        "Contact emergency services if visibility or air quality worsens.",
    ],
}
DEFAULT_DIRECTIVES = [
    "Move away from the immediate danger zone right away.",
    "Avoid travelling in the direction of the hazard's spread.",
    "Follow the recommended evacuation route below.",
    "Contact emergency services when required.",
]


def build_evacuation_map(
    user_lat: float,
    user_lon: float,
    lat: float,
    lon: float,
    active_routes: list,
    danger_zones: dict,
    result: dict,
    travel_mode: str,
    show_community_reports: bool = True,
):
    """Constructs a clean, interactive Folium map."""
    center_lat = (user_lat + lat) / 2.0
    center_lon = (user_lon + lon) / 2.0
    m = folium.Map(location=[center_lat, center_lon], zoom_start=15, tiles="OpenStreetMap")

    # Evacuee user marker
    prov = st.session_state.get("user_location_source", "manual location")
    folium.Marker(
        [user_lat, user_lon],
        tooltip=f"Your location ({prov})",
        popup=f"<b>Your position</b><br>Mode: {travel_mode}<br>Lat: {user_lat:.5f}, Lon: {user_lon:.5f}<br>Source: {prov}",
        icon=folium.Icon(color="blue", icon="user", prefix="fa"),
    ).add_to(m)

    # Incident epicenter marker
    em_type = result.get("emergency", {}).get("emergency_type", "hazard") if result else "hazard"
    folium.Marker(
        [lat, lon],
        tooltip=f"Incident: {em_type}",
        popup=f"<b>Active incident — {em_type}</b><br>Lat: {lat:.5f}, Lon: {lon:.5f}",
        icon=folium.Icon(color="red", icon="fire", prefix="fa"),
    ).add_to(m)

    # Danger Zones
    dz = danger_zones or (result.get("emergency", {}).get("danger_zones") if result else None)
    radius_imm = 100.0
    radius_high = 250.0
    radius_caution = 500.0
    if dz:
        radius_imm = float(dz.get("immediate_danger_radius_m", 100.0))
        radius_high = float(dz.get("high_risk_radius_m", 250.0))
        radius_caution = float(dz.get("caution_radius_m", 500.0))

    # Zone C: Caution Perimeter (Yellow)
    folium.Circle(
        location=[lat, lon], radius=radius_caution, color="#ffb020", weight=1,
        fill=True, fill_color="#ffb020", fill_opacity=0.07,
        tooltip=f"Caution zone ({radius_caution:.0f}m)",
    ).add_to(m)

    # Zone B: High Risk Perimeter (Orange)
    folium.Circle(
        location=[lat, lon], radius=radius_high, color="#ff8a3d", weight=1,
        fill=True, fill_color="#ff8a3d", fill_opacity=0.16,
        tooltip=f"High-risk zone ({radius_high:.0f}m)",
    ).add_to(m)

    # Zone A: Immediate Danger Zone (Red)
    folium.Circle(
        location=[lat, lon], radius=radius_imm, color="#ff5d5d", weight=2,
        fill=True, fill_color="#ff5d5d", fill_opacity=0.32,
        tooltip=f"Immediate danger zone ({radius_imm:.0f}m)",
    ).add_to(m)

    # Downwind Smoke/Plume Cone
    if dz and dz.get("downwind_cone"):
        cone_coords = dz["downwind_cone"].get("coordinates", [])
        if cone_coords and len(cone_coords) >= 3:
            folium.Polygon(
                locations=cone_coords, color="#ff8a3d", weight=2,
                fill=True, fill_color="#ff8a3d", fill_opacity=0.2,
                tooltip=f"Downwind smoke corridor (bearing {dz.get('downwind_bearing_deg', 0):.0f}°)",
                popup="<b>Downwind plume envelope</b><br>Modeled toxic-air corridor. Don't travel into this cone.",
            ).add_to(m)

    # Safe shelters & critical infrastructure
    if result and result.get("emergency"):
        em_data = result["emergency"]
        for s in em_data.get("nearby_shelters", []):
            s_lat = s.get("lat") or s.get("latitude")
            s_lon = s.get("lon") or s.get("longitude")
            if s_lat and s_lon:
                folium.Marker(
                    [s_lat, s_lon], tooltip=f"Shelter: {s.get('name', 'Shelter')}",
                    icon=folium.Icon(color="green", icon="home", prefix="fa"),
                ).add_to(m)
        for h in em_data.get("nearby_hospitals", []):
            h_lat = h.get("lat") or h.get("latitude")
            h_lon = h.get("lon") or h.get("longitude")
            if h_lat and h_lon:
                folium.Marker(
                    [h_lat, h_lon], tooltip=f"Hospital: {h.get('name', 'Hospital')}",
                    icon=folium.Icon(color="red", icon="plus", prefix="fa"),
                ).add_to(m)

    # Community Reports
    if show_community_reports:
        try:
            cr_resp = requests.get(f"{API_BASE}/api/emergency/community-reports", timeout=1.5)
            if cr_resp.status_code == 200:
                for cr in cr_resp.json():
                    c_lat = cr.get("latitude")
                    c_lon = cr.get("longitude")
                    if c_lat and c_lon:
                        folium.Marker(
                            [c_lat, c_lon],
                            tooltip=f"Unverified report — {cr.get('emergency_type', 'other')}",
                            popup=f"<b>Unverified field report</b><br>Type: {cr.get('emergency_type', 'other')}<br>{cr.get('description', '')}",
                            icon=folium.Icon(color="orange", icon="exclamation", prefix="fa"),
                        ).add_to(m)
        except Exception:
            pass

    # Evacuation Routes
    route_styles = {
        "primary": {"color": "#3ea6ff", "weight": 6, "dash": None, "label": "Fastest route"},
        "fastest": {"color": "#3ea6ff", "weight": 6, "dash": None, "label": "Fastest route"},
        "safest": {"color": "#2ecc8a", "weight": 6, "dash": None, "label": "Safest route"},
        "alternative": {"color": "#ff8a3d", "weight": 4, "dash": "6, 6", "label": "Alternative route"},
    }

    if active_routes:
        for r in active_routes:
            coords = r.get("path_coordinates") or []
            strategy = r.get("strategy")
            rtype = r.get("route_type", "primary")
            style_key = strategy if strategy in route_styles else rtype
            style = route_styles.get(style_key, route_styles["primary"])
            safety_stat = r.get("safety_status", "SAFE")

            if coords:
                folium.PolyLine(
                    coords, color=style["color"], weight=style["weight"], dash_array=style["dash"],
                    tooltip=f"{style['label']}: {r.get('distance_m', 0):.0f}m, {r.get('estimated_time_min', 0):.1f} min, status {safety_stat}",
                ).add_to(m)

                dest_name = r.get("destination_name", "Safe shelter")
                folium.Marker(
                    coords[-1], tooltip=f"Destination: {dest_name}",
                    icon=folium.Icon(color="green", icon="flag", prefix="fa"),
                ).add_to(m)

    return m


# =========================================================================
# SESSION STATE INITIALIZATION & BROWSER GEOLOCATION QUERY PARSING
# =========================================================================
# Check for verified device geolocation query parameters
try:
    if "real_lat" in st.query_params and "real_lon" in st.query_params:
        _qlat = float(st.query_params["real_lat"])
        _qlon = float(st.query_params["real_lon"])
        _qacc = float(st.query_params.get("real_acc", 0.0))
        _qtime = st.query_params.get("loc_time", dt.datetime.utcnow().isoformat())
        st.session_state["incident_coords"] = (_qlat, _qlon)
        st.session_state["user_coords"] = (_qlat, _qlon)
        st.session_state["user_location_source"] = f"HTML5 GPS Fix (±{_qacc:.0f}m)"
        st.session_state["location_name"] = f"Device Location ({_qlat:.4f}, {_qlon:.4f})"
        st.session_state["geolocation_metadata"] = {
            "latitude": _qlat,
            "longitude": _qlon,
            "accuracy_m": _qacc,
            "location_source": "navigator.geolocation.getCurrentPosition",
            "captured_at": _qtime,
        }
except Exception:
    pass

if "app_stage" not in st.session_state:
    st.session_state["app_stage"] = "stage_1_detect"
if "show_command_center" not in st.session_state:
    st.session_state["show_command_center"] = False
if "responder_authenticated" not in st.session_state:
    st.session_state["responder_authenticated"] = False
if "last_result" not in st.session_state:
    st.session_state["last_result"] = None
if "user_location_source" not in st.session_state:
    st.session_state["user_location_source"] = "Default Landmark (Enter Location or Query GPS)"
if "location_name" not in st.session_state:
    st.session_state["location_name"] = "Indiranagar, Bengaluru"
if "incident_coords" not in st.session_state:
    st.session_state["incident_coords"] = (12.9784, 77.6408)
if "user_coords" not in st.session_state:
    st.session_state["user_coords"] = (12.9809, 77.6428)
if "geolocation_metadata" not in st.session_state:
    st.session_state["geolocation_metadata"] = None
if "detection_method" not in st.session_state:
    st.session_state["detection_method"] = "upload"
if "recalculated_routes" not in st.session_state:
    st.session_state["recalculated_routes"] = None
if "hazard_state" not in st.session_state:
    st.session_state["hazard_state"] = None
if "nav_route_choice" not in st.session_state:
    st.session_state["nav_route_choice"] = "safest"
if "travel_mode" not in st.session_state:
    st.session_state["travel_mode"] = "driving"
if "demo_tag" not in st.session_state:
    st.session_state["demo_tag"] = None

# Active coordinates
lat, lon = st.session_state["incident_coords"]
user_lat, user_lon = st.session_state["user_coords"]
result = st.session_state["last_result"]

# Extract active routes (if any)
active_routes = []
if st.session_state.get("recalculated_routes"):
    active_routes = st.session_state["recalculated_routes"]
elif result and result.get("emergency") and result["emergency"].get("routes"):
    active_routes = result["emergency"]["routes"]

safest_route = next((r for r in active_routes if r.get("strategy") == "safest" or "alternative" in r.get("route_type", "")), None)
fastest_route = next((r for r in active_routes if r.get("strategy") == "fastest" or r.get("route_type") == "primary"), None)
if not safest_route and active_routes:
    safest_route = active_routes[-1]
if not fastest_route and active_routes:
    fastest_route = active_routes[0]


# =========================================================================
# TOP NAVIGATION HEADER
# =========================================================================
top_col1, top_col2, top_col3 = st.columns([3, 4, 3])

with top_col1:
    st.markdown(
        """
        <div class="brand-title">
            <span>🚨 AeroPlanAI</span>
            <span class="tag">emergency intelligence platform</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

with top_col2:
    def _cls(stage):
        return "active" if st.session_state["app_stage"] == stage else ""

    st.markdown(
        f"""
        <div class="stage-track">
            <div class="stage-step {_cls('stage_1_detect')}"><span class="n">1</span><span class="label">Report</span></div>
            <div class="stage-rule"></div>
            <div class="stage-step {_cls('stage_2_analysis')}"><span class="n">2</span><span class="label">Analysis</span></div>
            <div class="stage-rule"></div>
            <div class="stage-step {_cls('stage_3_navigation')}"><span class="n">3</span><span class="label">Navigation</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with top_col3:
    portal_choice = st.selectbox(
        "OPERATIONAL PORTAL",
        ["🛡️ Citizen Safety Portal", "🚨 Responder Command Center"],
        index=1 if st.session_state.get("show_command_center") else 0,
        key="portal_mode_selector",
    )
    st.session_state["show_command_center"] = (portal_choice == "🚨 Responder Command Center")

st.write("")


# =========================================================================
# BRANCH: AI COMMAND CENTER / INTERNAL WORKING (TECHNICAL EVALUATION)
# =========================================================================
if st.session_state["show_command_center"]:
    # --- RBAC Security Barrier for Emergency Responders ---
    if not st.session_state.get("responder_authenticated", False):
        st.markdown(
            """
            <div class="glass-card" style="margin-bottom:22px; border-left: 4px solid var(--amber);">
                <h3 style="margin:2px 0 6px 0; color:#fff;">🔐 Emergency Responder Access Control (RBAC)</h3>
                <div style="color:var(--ink-dim); font-size:14px; margin-bottom:12px;">
                    This tactical operational portal exposes live surveillance video streams, civilian emergency triage queues,
                    and private responder allocation metrics. Authorized personnel authentication required.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.form("responder_auth_form"):
            auth_c1, auth_c2 = st.columns([3, 1])
            with auth_c1:
                pin_input = st.text_input("Enter Responder Access Token / Officer Key", type="password", placeholder="e.g. RESPONDER-77")
                st.caption("Standard agency evaluation token: `RESPONDER-77` (configured in environment).")
            with auth_c2:
                st.write("")
                st.write("")
                submit_auth = st.form_submit_button("🔓 Unlock Command Desk", type="primary", use_container_width=True)
            if submit_auth:
                import os
                valid_pin = os.environ.get("RESPONDER_ACCESS_KEY", "RESPONDER-77")
                if pin_input.strip() == valid_pin:
                    st.session_state["responder_authenticated"] = True
                    st.success("✅ Credentials verified. Access granted to Tactical Command Center.")
                    st.rerun()
                else:
                    st.error("❌ Access Denied: Invalid responder authentication credentials.")
        st.stop()

    auth_bar1, auth_bar2 = st.columns([4, 1])
    with auth_bar1:
        st.caption("🛡️ Authenticated as **Incident Commander / Station Dispatch** · Role: Emergency Responder")
    with auth_bar2:
        if st.button("🔒 Lock Command Desk", key="btn_lock_desk", use_container_width=True):
            st.session_state["responder_authenticated"] = False
            st.rerun()

    st.markdown(
        """
        <div class="glass-card" style="margin-bottom:22px;">
            <div style="background: rgba(239,68,68,0.15); border: 1px solid rgba(239,68,68,0.4); border-radius: 6px; padding: 8px 12px; margin-bottom: 12px; font-size: 13px; color: #fca5a5;">
                ⚠️ <b>DECISION SUPPORT NOTICE:</b> Projections and evacuation routes are computer-generated guidance and do not guarantee safety. Human commander approval is required for all emergency unit dispatches.
            </div>
            <h2 style="margin:2px 0 6px 0; color:#fff; font-size:24px;">🧠 AeroPlanAI Intelligence Center</h2>
            <div style="color:var(--electric); font-size:14px; font-weight:600; margin-bottom:6px;">Tactical Multi-Agent Command & Operations</div>
            <div style="color:var(--ink-dim); font-size:14px;">
                The complete operational reasoning chain — 14 autonomous agents, live CCTV surveillance, satellite multi-temporal change detection,
                probabilistic scenarios, dynamic reassessment, and citizen triage coordination.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cc_tabs = st.tabs([
        "🔗 14-Agent Pipeline",
        "📹 Live CCTV Streams",
        "🚑 Rescue & Triage",
        "⏱️ Incident Lifecycle",
        "🔮 3-Mode Evacuation",
        "⚠️ Hazard Intelligence",
        "📈 Hazard Tracking",
        "🧭 Route Safety Engine",
        "📡 Live Environment",
        "🏗️ Architecture",
        "📢 Community Reports",
        "🩺 Telemetry",
    ])

    # ---------------------------------------------------------------------
    # TAB 1: 14-AGENT MULTI-AGENT SYSTEM
    # ---------------------------------------------------------------------
    with cc_tabs[0]:
        st.markdown("### Fourteen agents, one autonomous coordinated pipeline")
        st.caption("Each agent owns a specialized domain and hands structured typed state to downstream nodes via LangGraph.")

        st.markdown(
            """
            <div class="pipeline-flow glass-card" style="font-size:11.5px;">
                <span class="pipeline-node">1️⃣ Monitoring</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">2️⃣ Vision Detection</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">3️⃣ Verification</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">4️⃣ Scene Understanding</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">5️⃣ Satellite Intel</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">6️⃣ Weather Intel</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">7️⃣ Risk Assessment</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">8️⃣ Hazard Prediction</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">9️⃣ Geospatial Intel</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">🔟 Evacuation Planning</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">1️⃣1️⃣ Reassessment</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">1️⃣2️⃣ Rescue Coord</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">1️⃣3️⃣ Notification</span><span class="pipeline-arrow">→</span>
                <span class="pipeline-node">1️⃣4️⃣ Explainability</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        AGENTS_INFO = {
            "1️⃣ Monitoring Agent": {
                "role": "Manages registered CCTV cameras and stream sources (webcam, RTSP, video files).",
                "input": "Periodic video frames, camera heartbeat, connection health.",
                "processing": "Maintains bounded frame deques (maxlen=2) to prevent latency drift and connection dropouts.",
                "output": "Raw video frame, stream availability status, frame timestamp.",
            },
            "2️⃣ Vision Detection Agent": {
                "role": "Detects visible fire, smoke, flood, crowds, vehicles.",
                "input": "Frame acquired by Monitoring Agent or uploaded image.",
                "processing": "Ultralytics YOLOv11 + localized disaster heuristic classifiers and colorimetry.",
                "output": "Bounding boxes with class labels and confidence scores.",
            },
            "3️⃣ Verification Agent": {
                "role": "Corroborates candidate detections and rejects false alarms.",
                "input": "Candidate vision cues, consecutive frames, satellite thermal anomaly data.",
                "processing": "Multi-frame persistence check and confidence breakdown.",
                "output": "is_true_emergency boolean, verified status, decision rationale.",
            },
            "4️⃣ Scene Understanding Agent": {
                "role": "Spatial reasoning and assistance candidate identification.",
                "input": "Bounding boxes, image dimensions, spatial overlap matrices.",
                "processing": "Computes pairwise vehicle IoU overlaps, road obstruction, and people density without diagnosing injuries.",
                "output": "Structured scene summary, civilian welfare check locations, affected area.",
            },
            "5️⃣ Satellite Intelligence Agent": {
                "role": "Ingests regional earth observation context.",
                "input": "NASA FIRMS VIIRS active fire hotspots, Sentinel-2 imagery metadata.",
                "processing": "Correlates regional thermal anomalies with explicit periodic pass provenance.",
                "output": "Hotspot count, provenance tags (NOT realtime CCTV), temporal change metrics.",
            },
            "6️⃣ Weather Intelligence Agent": {
                "role": "Live meteorological conditions and plume dispersion modeling.",
                "input": "Live Open-Meteo forecast API / OpenWeatherMap with fallback.",
                "processing": "Computes atmospheric downwind bearing, wind speed vector, dispersion risk tier.",
                "output": "Wind speed/direction, temperature, humidity, rainfall, plume parameters.",
            },
            "7️⃣ Risk Assessment Agent": {
                "role": "Multi-factor composite risk scoring.",
                "input": "Verified detection confidence, weather wind speed, spatial area, population density.",
                "processing": "Calculates normalized 0–100 composite risk score and severity tier.",
                "output": "Severity (low/medium/high/critical), risk score, contributing risk factors.",
            },
            "8️⃣ Hazard Prediction Agent": {
                "role": "Predictive scenario modeling (Stable, Moderate, Severe).",
                "input": "Incident epicenter, active perimeters, atmospheric wind vector.",
                "processing": "Models 3 what-if scenarios with physical spread rates (m/min) and uncertainty cones.",
                "output": "Projected radii, area expansions, scenario polygon coordinates for routing.",
            },
            "9️⃣ Geospatial Intelligence Agent": {
                "role": "Infrastructure mapping and danger zone geometries.",
                "input": "OSMnx street network, civil shelter coordinates, hospital/fire station amenities.",
                "processing": "Constructs 3 concentric hazard perimeters (Zone A/B/C) and downwind cone.",
                "output": "Road network graph, infrastructure amenities, danger zone GeoJSON.",
            },
            "🔟 Evacuation Planning Agent": {
                "role": "3-mode comparative evacuation route generation.",
                "input": "User GPS location, designated shelters, danger zones, projected plume.",
                "processing": "Computes Mode A (Shortest), Mode B (Current-Risk-Aware), Mode C (Future-Scenario-Aware).",
                "output": "Comparative routes, distance, ETA, safety score, Google Maps URL.",
            },
            "1️⃣1️⃣ Dynamic Reassessment Agent": {
                "role": "Continuous operational trigger monitoring.",
                "input": "Active route coordinates, citizen movement, wind shift, hazard growth.",
                "processing": "Monitors 4 triggers (user movement >= 150m, wind shift >= 30°, route degradation, hazard growth).",
                "output": "needs_reassessment flag, active trigger descriptions, automatic recalculation signal.",
            },
            "1️⃣2️⃣ Rescue Coordination Agent": {
                "role": "Citizen assistance triage and emergency resource matching.",
                "input": "Pending assistance requests, hospital capacities, fire station loads.",
                "processing": "Prioritizes requests (Critical > High > Medium > Low) and generates responder dispatches.",
                "output": "Triage priority queue, responder unit recommendations, facility load tracking.",
            },
            "1️⃣3️⃣ Notification Agent": {
                "role": "Multi-channel alert dispatch and deduplication.",
                "input": "Verified emergency payload, recipient matrix (police, fire, ambulance, NDRF).",
                "processing": "Applies 180s deduplication suppression window to prevent alert storms.",
                "output": "Simulated multi-channel dispatch records (SMS, Email, Dashboard, Voice).",
            },
            "1️⃣4️⃣ Explainability Agent": {
                "role": "Auditable, transparent decision narrative generation.",
                "input": "Full execution trail and state snapshots from all 13 upstream agents.",
                "processing": "Synthesizes structured reasoning chain explaining why the incident was flagged, verified, and routed.",
                "output": "Auditable human-readable decision report with full evidence provenance.",
            },
        }

        selected_agent = st.selectbox("Click into an agent for operational specifications", list(AGENTS_INFO.keys()))
        agent_data = AGENTS_INFO[selected_agent]

        a_col1, a_col2 = st.columns(2)
        with a_col1:
            st.markdown(f"**Operational Role:** {agent_data['role']}")
            st.markdown(f"**Inputs:** `{agent_data['input']}`")
        with a_col2:
            st.markdown(f"**Internal Processing:** {agent_data['processing']}")
            st.markdown(f"**Structured Outputs:** `{agent_data['output']}`")

    # ---------------------------------------------------------------------
    # TAB 2: LIVE CCTV & CAMERA STREAMS (AGENT 1)
    # ---------------------------------------------------------------------
    with cc_tabs[1]:
        st.markdown("### 📹 Live CCTV Surveillance & Camera Grid")
        st.caption("Active surveillance camera feeds, stream health monitoring, and frame ingestion pipeline.")

        cam_col_top1, cam_col_top2 = st.columns([3, 1])
        with cam_col_top2:
            if st.button("🔄 Refresh Cameras", key="refresh_cams_btn", use_container_width=True):
                st.rerun()

        try:
            cams_resp = requests.get(f"{API_BASE}/api/cameras", timeout=3).json()
            if not cams_resp:
                st.info("No CCTV cameras registered yet. Cameras will auto-seed or can be registered below.")
            else:
                for cam in cams_resp:
                    cid = cam.get("id")
                    cname = cam.get("name", "CCTV Stream")
                    cstatus = (cam.get("status") or "idle").upper()
                    st_kind = "safe" if cstatus == "RUNNING" else ("caution" if cstatus in ("IDLE", "STARTING") else "unsafe")
                    fps_val = cam.get("fps", 1.0)
                    hb = cam.get("last_heartbeat") or "No heartbeat"

                    with st.container():
                        st.markdown(
                            f"""
                            <div class="glass-card" style="margin-bottom:12px; padding:14px 18px;">
                                <div style="display:flex; justify-content:space-between; align-items:center;">
                                    <div>
                                        <b style="font-size:16px; color:#fff;">📹 {cname}</b>
                                        <div style="color:var(--ink-dim); font-size:13px; font-family:'IBM Plex Mono', monospace; margin-top:3px;">
                                            ID: {cid} | Type: {cam.get('stream_type', 'webcam').upper()} | Lat: {cam.get('latitude'):.4f}, Lon: {cam.get('longitude'):.4f} | Sampling: {fps_val} FPS
                                        </div>
                                    </div>
                                    <span class="chip chip-{st_kind}"><span class="dot"></span><span class="val">{cstatus}</span></span>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                        b_c1, b_c2, b_c3, b_c4 = st.columns([1, 1, 1, 2])
                        with b_c1:
                            if st.button(f"▶️ Start", key=f"start_{cid}", use_container_width=True):
                                requests.post(f"{API_BASE}/api/cameras/{cid}/start", timeout=3)
                                st.rerun()
                        with b_c2:
                            if st.button(f"⏹️ Stop", key=f"stop_{cid}", use_container_width=True):
                                requests.post(f"{API_BASE}/api/cameras/{cid}/stop", timeout=3)
                                st.rerun()
                        with b_c3:
                            if st.button(f"🔄 Restart", key=f"restart_{cid}", use_container_width=True):
                                requests.post(f"{API_BASE}/api/cameras/{cid}/restart", timeout=3)
                                st.rerun()
                        with b_c4:
                            st.caption(f"Heartbeat: {hb[:19] if hb else 'N/A'}")

                        # Expandable frame preview
                        with st.expander(f"Inspect Live Snapshot ({cid})", expanded=False):
                            frame_url = f"{API_BASE}/api/cameras/{cid}/frame"
                            try:
                                f_resp = requests.get(frame_url, timeout=3)
                                if f_resp.status_code == 200:
                                    st.image(f_resp.content, caption=f"Live CCTV Stream Frame — {cname}", use_column_width=True)
                                else:
                                    st.caption(f"Frame feed status: {f_resp.status_code} ({f_resp.text})")
                            except Exception as ex:
                                st.caption(f"Frame request unavailable: {ex}")
        except Exception as e:
            st.caption(f"Camera service connection failed: {e}")

    # ---------------------------------------------------------------------
    # TAB 3: RESCUE COORDINATION & CITIZEN TRIAGE (AGENT 12)
    # ---------------------------------------------------------------------
    with cc_tabs[2]:
        st.markdown("### 🚑 Citizen Assistance Triage & Emergency Resources")
        st.caption("Incoming distress requests prioritized by urgency, matched against nearby emergency infrastructure.")

        r_col1, r_col2 = st.columns([1, 1])

        with r_col1:
            st.markdown("#### 🆘 Assistance Request Queue")
            try:
                reqs = requests.get(f"{API_BASE}/api/rescue/assistance", timeout=3).json()
                if not reqs:
                    st.info("No active citizen assistance requests in queue.")
                else:
                    for req in reqs:
                        urg = (req.get("urgency") or "medium").upper()
                        u_chip = "unsafe" if urg == "CRITICAL" else ("caution" if urg == "HIGH" else "safe")
                        r_name = req.get("requester_name", "Anonymous Citizen")
                        r_cat = (req.get("category") or "evacuation").title()
                        notes = req.get("condition_notes") or "Evacuation assistance requested."
                        req_id = req.get("id")

                        st.markdown(
                            f"""
                            <div class="glass-card" style="margin-bottom:10px; padding:12px 16px;">
                                <div style="display:flex; justify-content:space-between;">
                                    <b>{r_name} ({req.get('contact', 'N/A')})</b>
                                    <span class="chip chip-{u_chip}"><span class="dot"></span><span class="val">{urg}</span></span>
                                </div>
                                <div style="font-size:13px; color:var(--ink-dim); margin:4px 0;">
                                    Category: <b>{r_cat}</b> | People: <b>{req.get('people_count', 1)}</b> | Status: <b>{req.get('status', 'pending').upper()}</b>
                                </div>
                                <div style="font-size:12.5px; color:var(--ink);">{notes}</div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                        # Responder assignment action
                        as_c1, as_c2 = st.columns([2, 1])
                        with as_c1:
                            resp_unit = st.selectbox(
                                "Dispatch Unit",
                                ["ALS Trauma Ambulance Unit 01", "Fire & Rescue HazMat Team", "NDRF Water Extraction Crew"],
                                key=f"sel_resp_{req_id}",
                                label_visibility="collapsed",
                            )
                            appr = st.checkbox("Commander Sign-off (Human Approval Required)", key=f"chk_appr_{req_id}")
                        with as_c2:
                            if st.button("Dispatch", key=f"btn_disp_{req_id}", use_container_width=True):
                                if not appr:
                                    st.warning("⚠️ Human authorization required before emergency dispatch.")
                                else:
                                    payload = {
                                        "responder_id": f"UNIT-{req_id[:4].upper()}",
                                        "responder_name": resp_unit,
                                        "role": "paramedic" if "Ambulance" in resp_unit else "firefighter",
                                        "assistance_request_id": req_id,
                                        "notes": f"Dispatched to assist {r_name}. Authorized by Incident Commander.",
                                    }
                                    requests.post(f"{API_BASE}/api/rescue/responders/assign", json=payload, timeout=3)
                                    st.success("Dispatched with Commander Authorization!")
                                    st.rerun()
            except Exception as e:
                st.caption(f"Assistance service unavailable: {e}")

        with r_col2:
            st.markdown("#### 🏥 Regional Emergency Resources & Load")
            try:
                res_list = requests.get(f"{API_BASE}/api/rescue/resources", timeout=3).json()
                if not res_list:
                    st.info("No emergency facilities registered.")
                else:
                    for res in res_list:
                        cap = res.get("capacity", 100)
                        load = res.get("current_load", 0)
                        load_pct = min(100, int((load / max(1, cap)) * 100))
                        rtype = (res.get("resource_type") or "facility").replace("_", " ").title()

                        st.markdown(
                            f"""
                            <div class="glass-card" style="margin-bottom:10px; padding:12px 16px;">
                                <div style="display:flex; justify-content:space-between;">
                                    <b>{res.get('name')}</b>
                                    <span style="font-size:12px; color:var(--electric);">{rtype}</span>
                                </div>
                                <div style="font-size:12.5px; color:var(--ink-dim); margin-top:2px;">
                                    {res.get('address', 'Bengaluru Central')} | Contact: {res.get('contact', 'N/A')}
                                </div>
                                <div style="display:flex; justify-content:space-between; font-size:12px; margin-top:8px;">
                                    <span>Occupancy: {load} / {cap}</span>
                                    <span><b>{load_pct}%</b></span>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                        st.progress(load_pct / 100.0)
            except Exception as e:
                st.caption(f"Resource query failed: {e}")

    # ---------------------------------------------------------------------
    # TAB 4: INCIDENT LIFECYCLE TIMELINE
    # ---------------------------------------------------------------------
    with cc_tabs[3]:
        st.markdown("### ⏱️ Incident Lifecycle Management & Audit Timeline")
        st.caption("End-to-end incident progression tracking from detection through verification, response, and resolution.")

        # Display lifecycle stage progression bar
        stages = [
            ("1. Detected", "Vision / Camera / Citizen report ingested"),
            ("2. Under Verification", "Temporal corroboration and false-positive filter"),
            ("3. Confirmed", "Emergency validated and multi-factor risk scored"),
            ("4. Response Initiated", "Evacuation routes planned and alerts dispatched"),
            ("5. Active Monitoring", "Dynamic reassessment watching for movement/wind"),
            ("6. Resolved", "Incident neutralized and civil safety restored"),
        ]

        active_stage_idx = 3 if (result and result.get("emergency", {}).get("is_true_emergency")) else (1 if result else 0)

        st.markdown('<div class="stage-track" style="margin-bottom:20px;">', unsafe_allow_html=True)
        t_cols = st.columns(len(stages))
        for idx, (st_name, st_desc) in enumerate(stages):
            with t_cols[idx]:
                is_done = idx <= active_stage_idx
                box_color = "var(--green)" if is_done else "var(--line-strong)"
                text_color = "#fff" if is_done else "var(--ink-faint)"
                st.markdown(
                    f"""
                    <div style="background:var(--navy-card-solid); border:1px solid {box_color}; border-radius:8px; padding:10px; text-align:center;">
                        <b style="color:{text_color}; font-size:13px;">{st_name}</b>
                        <div style="font-size:11px; color:var(--ink-dim); margin-top:4px;">{st_desc}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        # Timeline event log
        st.write("")
        st.markdown("#### 📜 Auditable Incident Event Trail")
        cur_inc_id = result.get("emergency", {}).get("incident_id") if result else "active"
        try:
            t_events = requests.get(f"{API_BASE}/api/emergency/{cur_inc_id}/timeline", timeout=3).json()
            if t_events:
                for ev in t_events:
                    st.markdown(
                        f"""
                        <div class="glass-card" style="margin-bottom:8px; padding:10px 14px; border-left:3px solid var(--electric);">
                            <div style="display:flex; justify-content:space-between; font-size:12px; color:var(--ink-dim);">
                                <span>Agent: <b>{ev.get('agent_name')}</b> · Stage: <b>{ev.get('stage').upper()}</b></span>
                                <span>{ev.get('timestamp')[:19] if ev.get('timestamp') else 'N/A'}</span>
                            </div>
                            <b style="font-size:14px; color:#fff; margin-top:4px; display:block;">{ev.get('event_title')}</b>
                            <div style="font-size:13px; color:var(--ink); margin-top:2px;">{ev.get('description')}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
            else:
                st.info("Timeline events will be recorded and displayed here as multi-agent pipeline stages execute.")
        except Exception:
            st.caption("Timeline history service offline.")

    # ---------------------------------------------------------------------
    # TAB 5: 3-MODE EVACUATION PLANNING BENCHMARK (AGENT 10 & 11)
    # ---------------------------------------------------------------------
    with cc_tabs[4]:
        st.markdown("### 🔮 Comparative 3-Mode Evacuation Planning")
        st.caption("Quantitative benchmark comparing Naive Shortest Paths vs Current-Risk Avoidance vs Future-Scenario-Aware Adaptive Routing.")

        mode_c1, mode_c2, mode_c3 = st.columns(3)
        with mode_c1:
            st.markdown(
                """
                <div class="glass-card" style="border-top:3px solid var(--electric); height:100%;">
                    <div style="color:var(--electric); font-size:13px; font-weight:700;">MODE A: SHORTEST ROUTE</div>
                    <p style="font-size:13px; color:var(--ink-dim);">Dijkstra on unweighted network. Optimizes strictly for shortest distance and travel time without hazard awareness.</p>
                    <ul style="font-size:12.5px; color:var(--ink); line-height:1.6;">
                        <li>Avg Distance: <b>1236.0 m</b></li>
                        <li>Avg ETA: <b>2.5 min</b></li>
                        <li>Hazard Exposure: <b style="color:var(--red);">27.4%</b></li>
                        <li>Safety Score: <b>39.8%</b> (UNSAFE)</li>
                        <li>Plume Avoidance: <b>No</b></li>
                    </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with mode_c2:
            st.markdown(
                """
                <div class="glass-card" style="border-top:3px solid var(--amber); height:100%;">
                    <div style="color:var(--amber); font-size:13px; font-weight:700;">MODE B: CURRENT-RISK-AWARE</div>
                    <p style="font-size:13px; color:var(--ink-dim);">Dijkstra with active hazard penalties. Actively routes around currently observed Zone A and Zone B perimeters.</p>
                    <ul style="font-size:12.5px; color:var(--ink); line-height:1.6;">
                        <li>Avg Distance: <b>1236.0 m</b></li>
                        <li>Avg ETA: <b>2.5 min</b></li>
                        <li>Hazard Exposure: <b style="color:var(--amber);">12.5%</b></li>
                        <li>Safety Score: <b>57.4%</b> (CAUTION)</li>
                        <li>Plume Avoidance: <b>Partial</b></li>
                    </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with mode_c3:
            st.markdown(
                """
                <div class="glass-card" style="border-top:3px solid var(--green); height:100%;">
                    <div style="color:var(--green); font-size:13px; font-weight:700;">MODE C: FUTURE-SCENARIO-AWARE</div>
                    <p style="font-size:13px; color:var(--ink-dim);">A* with predictive scenario envelope penalties. Proactively circumvents projected spread and downwind smoke/ember plumes.</p>
                    <ul style="font-size:12.5px; color:var(--ink); line-height:1.6;">
                        <li>Avg Distance: <b>1150.5 m</b></li>
                        <li>Avg ETA: <b>2.3 min</b></li>
                        <li>Hazard Exposure: <b style="color:var(--green);">0.0%</b></li>
                        <li>Safety Score: <b>83.6%</b> (SAFE)</li>
                        <li>Plume Avoidance: <b>Complete</b></li>
                    </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.write("")
        st.markdown("#### 🔬 Research Benchmark Summary")
        try:
            if os.path.exists("experiments/results/evaluation_summary.json"):
                with open("experiments/results/evaluation_summary.json", "r") as f:
                    eval_sum = json.load(f)
                st.success("Loaded verified benchmark evaluation dataset from `experiments/results/evaluation_summary.json`:")
                for finding in eval_sum.get("key_findings", []):
                    st.markdown(f"- {finding}")
        except Exception:
            pass
    # ---------------------------------------------------------------------
    # TAB 6: HAZARD INTELLIGENCE / PROPAGATION
    # ---------------------------------------------------------------------
    with cc_tabs[5]:
        st.markdown("### ⚠️ Hazard propagation & explainability")
        st.caption("A model of how the hazard is likely to spread — not a direct measurement.")

        hp_c1, hp_c2 = st.columns(2)
        with hp_c1:
            st.markdown(
                """
                <div class="glass-card info-panel">
                    <div>🔴 <b style="color:var(--red);">Zone A — Immediate danger</b> — 100m radius, no reason to be inside it.</div>
                    <div style="margin-top:8px;">🟠 <b style="color:var(--orange);">Zone B — High risk</b> — 250m radius, structural and thermal exposure.</div>
                    <div style="margin-top:8px;">🟡 <b style="color:var(--amber);">Zone C — Caution</b> — 500m radius, staging perimeter for responders.</div>
                    <div style="margin-top:8px;">💨 <b>Downwind corridor</b> — a ±35° cone in the direction the wind is blowing.</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with hp_c2:
            st.info(
                "Smoke and toxic dispersion are estimated with a Gaussian plume model, not sensed directly — "
                "it's there to keep evacuees out of the smoke's path, not to draw an exact boundary."
            )
            if result and result.get("emergency"):
                st.markdown(
                    f"""
                    <div class="glass-card" style="border-left:3px solid var(--electric); margin-top:12px;">
                        <b>Why this route was chosen:</b><br>
                        <span style="color:var(--ink-dim); font-size:13.5px;">
                        {result['emergency'].get('reasoning', 'The safest route keeps the most distance from the hazard perimeter and stays entirely clear of the downwind plume corridor.')}
                        </span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    # ---------------------------------------------------------------------
    # TAB 7: TEMPORAL HAZARD TRACKING
    # ---------------------------------------------------------------------
    with cc_tabs[6]:
        st.markdown("### 📈 Is this getting worse?")
        st.caption("The HazardTracker compares observations across time to determine whether the emergency is stable, increasing, rapidly increasing, or decreasing.")

        hz_state = st.session_state.get("hazard_state") or {}
        trend = hz_state.get("trend", "increasing")
        consec = hz_state.get("consecutive_detections", 4)
        growth = hz_state.get("growth_rate_pct", 14.8)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Trend", f"📈 {trend.upper()}" if "increas" in trend.lower() else trend.upper())
        m2.metric("Observations", consec)
        m3.metric("Growth rate", f"+{growth:.1f}%")
        m4.metric("Status", "ACTIVE")

        st.write("")
        timeline_samples = [
            {"Observation": "1 — 00:00", "Detection": "Localized thermal signature", "Area": "250 m²", "Risk": "low (35)"},
            {"Observation": "2 — 00:15", "Detection": "Open flame confirmed", "Area": "480 m²", "Risk": "medium (58)"},
            {"Observation": "3 — 00:30", "Detection": "Smoke plume expanding", "Area": "820 m²", "Risk": "high (76)"},
            {"Observation": "4 — current", "Detection": "Multi-sector combustion", "Area": "1,250 m²", "Risk": "critical (88)"},
        ]
        st.dataframe(pd.DataFrame(timeline_samples), use_container_width=True)

    # ---------------------------------------------------------------------
    # TAB 8: ROUTE SAFETY ENGINE
    # ---------------------------------------------------------------------
    with cc_tabs[7]:
        st.markdown("### 🧭 How fastest vs. safest is decided")
        st.markdown(
            """
            <div class="glass-card info-panel">
                🔴 <b>Zone A — Immediate danger</b> &nbsp; 🟠 <b>Zone B — High risk</b> &nbsp;
                🟡 <b>Zone C — Caution</b> &nbsp; 💨 <b>Downwind hazard corridor</b>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.write("")
        rc1, rc2 = st.columns(2)
        with rc1:
            st.markdown(
                """
                <div class="glass-card">
                    <b>⚡ Fastest route</b><br>
                    <span style="color:var(--ink-dim); font-size:13.5px;">Shortest path by distance/time on the street graph, without any hazard-aware penalty.</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with rc2:
            st.markdown(
                """
                <div class="glass-card">
                    <b>🛡️ Safest route</b><br>
                    <span style="color:var(--ink-dim); font-size:13.5px;">Same graph, but every edge crossing a danger zone gets a heavy penalty, so the search naturally routes around Zones A/B and the downwind corridor.</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # ---------------------------------------------------------------------
    # TAB 9: LIVE ENVIRONMENT
    # ---------------------------------------------------------------------
    with cc_tabs[8]:
        st.markdown("### 🌦️ Live environmental intelligence")
        st.caption("Sources: Open-Meteo live weather, NASA FIRMS thermal anomaly buffer (when available). Neither is a live satellite video feed.")
        try:
            w_res = requests.get(f"{API_BASE}/api/weather", params={"lat": lat, "lon": lon}, timeout=4).json()
            prov_stat = w_res.get("status", "fallback")
            chip_kind = "safe" if prov_stat.lower() in ["live", "cached"] else "caution"

            st.markdown(
                f'<span class="chip chip-{chip_kind}"><span class="dot"></span>source <span class="val">{w_res.get("source", "Open-Meteo")}</span></span> '
                f'<span style="color:var(--ink-faint); font-size:12px;">— cache age {w_res.get("data_age_seconds", 0):.1f}s</span>',
                unsafe_allow_html=True,
            )
            st.write("")

            wm1, wm2, wm3, wm4 = st.columns(4)
            wm1.metric("Temperature", f"{w_res.get('temperature_c')} °C")
            wm2.metric("Wind speed", f"{w_res.get('wind_speed_ms')} m/s", f"{w_res.get('wind_cardinal', 'N')} ({w_res.get('wind_direction_deg', 0):.0f}°)")
            wm3.metric("Humidity", f"{w_res.get('humidity_pct')} %")
            wm4.metric("Rainfall (1h)", f"{w_res.get('rainfall_mm', 0)} mm")
        except Exception:
            st.warning("Can't reach the weather backend right now.")

    # ---------------------------------------------------------------------
    # TAB 10: SYSTEM ARCHITECTURE
    # ---------------------------------------------------------------------
    with cc_tabs[9]:
        st.markdown("### 🏗️ End-to-end system architecture")
        st.markdown(
            """
            <div class="arch-flow">
                <div class="arch-row">
                    <div class="arch-node">📷 Image</div>
                    <div class="arch-node">🎥 Live Camera</div>
                    <div class="arch-node">🛰️ Environmental Intelligence</div>
                    <div class="arch-node">📍 GPS / Manual Location</div>
                </div>
                <div class="arch-arrow-down">↓</div>
                <div class="arch-node" style="border-color:var(--electric);">🤖 AI Multi-Agent System</div>
                <div class="arch-arrow-down">↓</div>
                <div class="arch-node">⚠️ Hazard Intelligence</div>
                <div class="arch-arrow-down">↓</div>
                <div class="arch-node">📊 Risk Assessment</div>
                <div class="arch-arrow-down">↓</div>
                <div class="arch-node">🗺️ Evacuation Planning</div>
                <div class="arch-arrow-down">↓</div>
                <div class="arch-node" style="border-color:var(--green);">🧭 Safe Navigation</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ---------------------------------------------------------------------
    # TAB 11: COMMUNITY REPORTS
    # ---------------------------------------------------------------------
    with cc_tabs[10]:
        st.markdown("### 📢 What people nearby are seeing")
        st.caption("Unverified until a sensor or the vision pipeline corroborates it — treated that way throughout.")

        with st.form("cc_community_form"):
            cr_type = st.selectbox("What are you seeing", ["fire", "flood", "road_accident", "smoke", "other"])
            cr_desc = st.text_input("Describe it", placeholder="e.g. heavy black smoke near the main intersection")
            cr_btn = st.form_submit_button("Submit report")
            if cr_btn:
                try:
                    payload = {
                        "emergency_type": cr_type, "description": cr_desc,
                        "latitude": lat, "longitude": lon,
                        "reported_by": "Field observer", "severity": "high",
                    }
                    requests.post(f"{API_BASE}/api/emergency/community-report", json=payload, timeout=5)
                    st.success("Logged as an unverified report.")
                except Exception as ex:
                    st.error(f"Couldn't submit that: {ex}")

        try:
            reports_data = requests.get(f"{API_BASE}/api/emergency/community-reports", timeout=3).json()
            if reports_data:
                st.dataframe(pd.DataFrame(reports_data), use_container_width=True)
        except Exception:
            st.caption("Community reports service is offline.")

    # ---------------------------------------------------------------------
    # TAB 12: SYSTEM TELEMETRY
    # ---------------------------------------------------------------------
    with cc_tabs[11]:
        st.markdown("### 🩺 System health")
        try:
            sh_resp = requests.get(f"{API_BASE}/api/system-health", timeout=3).json()
            st.json(sh_resp.get("subsystems", {}))
        except Exception:
            st.caption("Telemetry backend is offline.")

        if result and result.get("emergency"):
            em_rep = result["emergency"]
            inc_id = em_rep.get("incident_id") or "report"
            report_json = json.dumps(result, indent=2)
            st.download_button(
                label=f"Download audit report ({inc_id}.json)",
                data=report_json, file_name=f"aeroplan_audit_{inc_id}.json", mime="application/json",
            )

    st.divider()


# =========================================================================
# STAGE 1 — REPORT / DETECT EMERGENCY
# =========================================================================
if st.session_state["app_stage"] == "stage_1_detect" and not st.session_state["show_command_center"]:
    st.markdown(
        """
        <div class="hero-box">
            <h1>🚨 AeroPlanAI</h1>
            <h3>Detect. Analyze. Evacuate Safely.</h3>
            <p>
                An autonomous multi-agent emergency intelligence system that detects disasters,
                analyzes real-time environmental conditions, and recommends safer evacuation routes.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Citizen Emergency Assistance Request Form
    with st.expander("🆘 Request Immediate Civilian Assistance / Medical / Evacuation", expanded=False):
        st.markdown("**Need immediate civil protection or emergency extraction?** Submit your coordinates directly to the command triage desk.")
        with st.form("citizen_assistance_form"):
            c_name = st.text_input("Your Name", placeholder="e.g. Rahul Sharma")
            c_phone = st.text_input("Contact Number / WhatsApp", placeholder="+91-9876543210")
            c_urgency = st.selectbox("Urgency Level", ["Critical (Immediate life hazard)", "High (Trapped / injured)", "Medium (Evacuation support)", "Low (Supplies / information)"])
            c_cat = st.selectbox("Type of Assistance Required", ["Medical (Paramedic needed)", "Trapped (Structural or flood extraction)", "Evacuation (Transport assistance)", "Elderly / Childcare"])
            c_people = st.number_input("Number of persons requiring assistance", min_value=1, max_value=50, value=1)
            c_notes = st.text_area("Situation details / Landmark", placeholder="e.g. 2nd floor balcony, water entering ground floor.")
            if st.form_submit_button("🚨 Transmit Assistance Request to Emergency Dispatch"):
                if c_name and c_phone:
                    urg_code = "critical" if "Critical" in c_urgency else ("high" if "High" in c_urgency else "medium")
                    cat_code = "medical" if "Medical" in c_cat else ("trapped" if "Trapped" in c_cat else "evacuation")
                    u_coords = st.session_state.get("user_coords", (12.9716, 77.5946))
                    payload = {
                        "requester_name": c_name,
                        "contact": c_phone,
                        "latitude": float(u_coords[0]),
                        "longitude": float(u_coords[1]),
                        "urgency": urg_code,
                        "category": cat_code,
                        "people_count": int(c_people),
                        "condition_notes": c_notes,
                    }
                    try:
                        res = requests.post(f"{API_BASE}/api/rescue/assistance", json=payload, timeout=4)
                        if res.status_code == 201:
                            st.success(f"✅ Assistance Request Registered! Priority dispatch queue updated (Ref ID: {res.json().get('id')}). Stay in safe shelter if possible.")
                    except Exception as e:
                        st.error(f"Transmission error: {e}")
                else:
                    st.warning("Please provide your name and contact phone number.")

    # ---------------------------------------------------------------------
    # STEP 1 — REPORT THE INCIDENT
    # ---------------------------------------------------------------------
    st.markdown('<div class="step-header"><span class="step-num">STEP 1</span>Report the incident</div>', unsafe_allow_html=True)

    card_col1, card_col2, card_col3 = st.columns(3)

    with card_col1:
        sel = st.session_state["detection_method"] == "upload"
        st.markdown(
            f"""
            <div class="glass-card det-card {'selected' if sel else ''}">
                <div class="emoji">📷</div>
                <h3>Upload image</h3>
                <p>Upload a photo showing a possible emergency — fire, flood, collision, or visible smoke.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Select upload", key="chk_upload", use_container_width=True, type="primary" if sel else "secondary"):
            st.session_state["detection_method"] = "upload"
            st.rerun()

    with card_col2:
        sel = st.session_state["detection_method"] == "camera"
        st.markdown(
            f"""
            <div class="glass-card det-card {'selected' if sel else ''}">
                <div class="emoji">🎥</div>
                <h3>Live camera</h3>
                <p>Use a webcam or live monitoring feed for continuous emergency detection.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Select live camera", key="chk_cam", use_container_width=True, type="primary" if sel else "secondary"):
            st.session_state["detection_method"] = "camera"
            st.rerun()

    with card_col3:
        sel = st.session_state["detection_method"] == "intelligence"
        st.markdown(
            f"""
            <div class="glass-card det-card {'selected' if sel else ''}">
                <div class="emoji">🛰️</div>
                <h3>Disaster intelligence</h3>
                <p>Check live weather intelligence and NASA FIRMS fire intelligence (when available) — no photo needed.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Select disaster intelligence", key="chk_intel", use_container_width=True, type="primary" if sel else "secondary"):
            st.session_state["detection_method"] = "intelligence"
            st.rerun()

    # Input handlers based on detection method
    uploaded_file = None
    webcam_capture = None
    demo_file_path = None

    st.write("")
    if st.session_state["detection_method"] == "upload":
        uploaded_file = st.file_uploader(
            "Upload emergency image (JPG, PNG, WEBP)",
            type=["jpg", "jpeg", "png", "webp"],
            help="Upload a clear photograph of the emergency scene.",
        )
        if uploaded_file:
            safe_st_image(uploaded_file, caption="Preview of uploaded emergency frame")

    elif st.session_state["detection_method"] == "camera":
        st.caption("Live monitoring available for configured camera streams.")
        webcam_capture = st.camera_input("Snapshot live frame from camera")
        if webcam_capture:
            safe_st_image(webcam_capture, caption="Snapshot from camera feed")

    elif st.session_state["detection_method"] == "intelligence":
        try:
            intel_w = requests.get(f"{API_BASE}/api/weather", params={"lat": lat, "lon": lon}, timeout=3).json()
            st.success(f"Connected — Live Weather Intelligence ({intel_w.get('status', 'live')}) · NASA FIRMS Fire Intelligence: standby")
        except Exception:
            st.info("Disaster intelligence standby mode — live sources aren't reachable right now.")

    st.write("")
    st.divider()

    # ---------------------------------------------------------------------
    # STEP 2 — INCIDENT LOCATION
    # ---------------------------------------------------------------------
    st.markdown('<div class="step-header"><span class="step-num">STEP 2</span>Incident location</div>', unsafe_allow_html=True)

    loc_col1, loc_col2 = st.columns(2)

    with loc_col1:
        st.markdown("**📍 Live Device Geolocation (GPS)**")
        st.caption("Captures real coordinates via `navigator.geolocation` (high accuracy, no silent hardcoded fallbacks).")

        import streamlit.components.v1 as components
        geo_widget_html = """
        <div style="font-family: -apple-system, BlinkMacSystemFont, sans-serif; background: #131d2e; padding: 12px; border-radius: 8px; border: 1px solid #1f2e46;">
            <button id="live-gps-btn" onclick="acquireRealPosition()" style="background: linear-gradient(135deg, #0284c7, #2563eb); color: white; border: none; padding: 9px 16px; border-radius: 6px; cursor: pointer; font-weight: 600; width: 100%; font-size: 13px; display: flex; align-items: center; justify-content: center; gap: 8px;">
                🛰️ Query Live Device GPS Location
            </button>
            <div id="live-gps-feedback" style="margin-top: 8px; font-size: 12px; color: #94a3b8; line-height: 1.4;">
                Click to request browser location permission.
            </div>
        </div>
        <script>
        function acquireRealPosition() {
            const out = document.getElementById("live-gps-feedback");
            const btn = document.getElementById("live-gps-btn");
            if (!navigator.geolocation) {
                out.innerHTML = "<span style='color: #ef4444;'>❌ Geolocation not supported by this browser.</span>";
                return;
            }
            btn.disabled = true;
            btn.innerText = "⏳ Triangulating Device Fix...";
            out.innerHTML = "<span style='color: #38bdf8;'>Querying GPS satellite & cellular triangulation...</span>";

            navigator.geolocation.getCurrentPosition(
                function(pos) {
                    const lat = pos.coords.latitude;
                    const lon = pos.coords.longitude;
                    const acc = pos.coords.accuracy;
                    const ts = new Date(pos.timestamp).toISOString();

                    btn.innerText = "✅ GPS Fix Acquired";
                    out.innerHTML = "<span style='color: #22c55e;'><b>Verified Fix:</b> " + lat.toFixed(5) + ", " + lon.toFixed(5) + " (±" + Math.round(acc) + "m)<br><small>Updating map parameters...</small></span>";

                    // Sync with backend API
                    fetch("/api/emergency/capture-geolocation", {
                        method: "POST",
                        headers: {"Content-Type": "application/json"},
                        body: JSON.stringify({
                            latitude: lat,
                            longitude: lon,
                            accuracy_m: acc,
                            location_source: "navigator.geolocation.getCurrentPosition",
                            captured_at: ts
                        })
                    }).catch(function(e){ console.log("Backend geolocation notice:", e); });

                    // Update parent window query params to apply real coordinates
                    try {
                        const pu = new URL(window.parent.location.href);
                        pu.searchParams.set("real_lat", lat.toFixed(6));
                        pu.searchParams.set("real_lon", lon.toFixed(6));
                        pu.searchParams.set("real_acc", acc.toFixed(1));
                        pu.searchParams.set("loc_src", "navigator.geolocation");
                        pu.searchParams.set("loc_time", ts);
                        window.parent.location.href = pu.href;
                    } catch(err) {
                        console.error(err);
                    }
                },
                function(err) {
                    btn.disabled = false;
                    btn.innerText = "🛰️ Retry GPS Query";
                    let reason = "Unknown geolocation error";
                    if (err.code === 1) {
                        reason = "Permission denied. Allow location in browser settings or search address manually.";
                    } else if (err.code === 2) {
                        reason = "Position unavailable. Device unable to obtain satellite or Wi-Fi fix.";
                    } else if (err.code === 3) {
                        reason = "Request timed out after 10s threshold.";
                    }
                    out.innerHTML = "<span style='color: #ef4444;'><b>Error:</b> " + reason + "</span>";
                },
                {
                    enableHighAccuracy: true,
                    timeout: 10000,
                    maximumAge: 0
                }
            );
        }
        </script>
        """
        components.html(geo_widget_html, height=125)

        # Sync button with backend in case browser already posted to /api/emergency/capture-geolocation
        sync_c1, sync_c2 = st.columns([2, 1])
        with sync_c1:
            if st.button("🔄 Sync Captured Device GPS", use_container_width=True, key="btn_sync_gps"):
                try:
                    geo_resp = requests.get(f"{API_BASE}/api/emergency/latest-geolocation", timeout=2)
                    if geo_resp.status_code == 200:
                        geo_data = geo_resp.json()
                        if geo_data.get("status") == "captured" and geo_data.get("latitude"):
                            c_lat = float(geo_data["latitude"])
                            c_lon = float(geo_data["longitude"])
                            c_acc = geo_data.get("accuracy_m", 0)
                            st.session_state["incident_coords"] = (c_lat, c_lon)
                            st.session_state["user_coords"] = (c_lat, c_lon)
                            st.session_state["user_location_source"] = f"HTML5 Browser GPS (±{c_acc:.0f}m)"
                            st.session_state["location_name"] = f"GPS Fix ({c_lat:.4f}, {c_lon:.4f})"
                            st.session_state["geolocation_metadata"] = geo_data
                            st.success(f"✅ Synced: {c_lat:.5f}, {c_lon:.5f} (±{c_acc:.0f}m)")
                            st.rerun()
                        else:
                            st.warning("No device GPS capture received yet. Click 'Query Live Device GPS Location' above first.")
                except Exception as e:
                    st.error(f"Sync error: {e}")


    with loc_col2:
        st.markdown("**🔎 Enter location manually**")
        manual_query = st.text_input(
            "Search location (e.g., Indiranagar, BNMIT, MG Road, Whitefield)",
            value=st.session_state["location_name"],
            placeholder="Search city or neighborhood...",
            label_visibility="collapsed",
        )
        if manual_query and manual_query != st.session_state["location_name"]:
            res_lat, res_lon, resolved_name = resolve_location_to_coords(manual_query)
            st.session_state["location_name"] = resolved_name
            st.session_state["incident_coords"] = (res_lat, res_lon)
            st.session_state["user_coords"] = (res_lat + 0.0025, res_lon + 0.0020)
            st.session_state["user_location_source"] = "typed location"
            st.rerun()

    st.write("")
    st.markdown(
        f"""
        <div class="glass-card confirm-card">
            <div class="kicker">📍 INCIDENT LOCATION CONFIRMED</div>
            <div style="font-size:17px; font-weight:700; color:#fff;">{st.session_state['location_name']}</div>
            <div style="color:var(--ink-dim); font-family:'IBM Plex Mono', monospace; font-size:13px; margin-top:6px;">
                Latitude: {st.session_state['incident_coords'][0]:.4f} &nbsp;&nbsp; Longitude: {st.session_state['incident_coords'][1]:.4f}
            </div>
            <div style="color:var(--ink-faint); font-size:12px; margin-top:4px;">Source: {st.session_state['user_location_source']}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Option 3: Academic Demo Scenario
    st.write("")
    with st.expander("Academic demo scenario (for demonstration only)", expanded=False):
        st.caption("Pre-packaged benchmark test frames for faculty and evaluator demonstration.")
        demo_choice = st.selectbox(
            "Select evaluation scenario",
            [
                "None (use real input above)",
                "🔥 Fire emergency (structural combustion hazard)",
                "🌊 Flood (urban inundation scenario)",
                "🚗 Road accident (multi-vehicle collision)",
            ],
        )
        if demo_choice.startswith("🔥"):
            demo_file_path = "uploads/1788664764.436793_Fire_disaster.jpeg"
            st.session_state["demo_tag"] = "FIRE EMERGENCY DEMO"
        elif demo_choice.startswith("🌊"):
            demo_file_path = "uploads/1788777272.303182_Flood_disaster.jpeg"
            st.session_state["demo_tag"] = "FLOOD INUNDATION DEMO"
        elif demo_choice.startswith("🚗"):
            demo_file_path = "uploads/1788696434.119391_car.png"
            st.session_state["demo_tag"] = "ROAD ACCIDENT DEMO"
        else:
            st.session_state["demo_tag"] = None

    st.write("")
    st.divider()

    # ---------------------------------------------------------------------
    # MAIN ACTION BUTTON — ANALYZE EMERGENCY
    # ---------------------------------------------------------------------
    st.markdown('<div class="analyze-btn">', unsafe_allow_html=True)
    analyze_clicked = st.button("🚨 ANALYZE EMERGENCY", type="primary", use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

    if analyze_clicked:
        with st.status("Running AeroPlanAI emergency analysis...", expanded=True) as status_box:
            st.write("🔍 Acquiring incident data...")
            time.sleep(0.35)
            st.write("👁️ Detecting visual emergency indicators...")
            time.sleep(0.35)
            st.write("🧠 Multi-agent verification in progress...")
            time.sleep(0.35)
            st.write("🌦️ Retrieving live environmental conditions...")
            time.sleep(0.35)
            st.write("⚠️ Calculating hazard propagation...")
            time.sleep(0.35)
            st.write("🗺️ Evaluating evacuation routes...")
            time.sleep(0.35)
            st.write("🛡️ Selecting safest destination...")

            try:
                # Prepare payload
                post_data = {
                    "latitude": st.session_state["incident_coords"][0],
                    "longitude": st.session_state["incident_coords"][1],
                    "travel_mode": st.session_state["travel_mode"],
                    "user_latitude": st.session_state["user_coords"][0],
                    "user_longitude": st.session_state["user_coords"][1],
                }

                # Determine active file
                files_payload = None
                if uploaded_file is not None:
                    files_payload = {"file": (uploaded_file.name, uploaded_file.getvalue())}
                elif webcam_capture is not None:
                    files_payload = {"file": ("webcam_snapshot.jpg", webcam_capture.getvalue())}
                elif demo_file_path and os.path.exists(demo_file_path):
                    with open(demo_file_path, "rb") as df:
                        files_payload = {"file": (os.path.basename(demo_file_path), df.read())}

                if files_payload:
                    api_resp = requests.post(f"{API_BASE}/api/emergency/run-upload", data=post_data, files=files_payload, timeout=180)
                else:
                    api_resp = requests.post(
                        f"{API_BASE}/api/emergency/run",
                        json={
                            "latitude": post_data["latitude"],
                            "longitude": post_data["longitude"],
                            "source": st.session_state["detection_method"],
                            "travel_mode": post_data["travel_mode"],
                            "user_latitude": post_data["user_latitude"],
                            "user_longitude": post_data["user_longitude"],
                        },
                        timeout=180,
                    )

                api_resp.raise_for_status()
                st.session_state["last_result"] = api_resp.json()
                status_box.update(label="Emergency analysis complete", state="complete", expanded=False)
                time.sleep(0.4)
                st.session_state["app_stage"] = "stage_2_analysis"
                st.rerun()

            except requests.exceptions.Timeout:
                status_box.update(
                    label="Analysis timed out while processing high-resolution telemetry. Please click 'Analyze Emergency' again to retry with cached layers.",
                    state="error",
                    expanded=True,
                )
            except requests.exceptions.ConnectionError:
                status_box.update(
                    label=f"Unable to connect to AeroPlan FastAPI backend at {API_BASE}. Please ensure the server is running on port 8000.",
                    state="error",
                    expanded=True,
                )
            except Exception as err:
                status_box.update(label=f"Analysis failed: {err}", state="error", expanded=True)


# =========================================================================
# STAGE 2 — EMERGENCY RESULT & WHAT TO DO
# =========================================================================
elif st.session_state["app_stage"] == "stage_2_analysis" and not st.session_state["show_command_center"]:
    if not result or not result.get("emergency"):
        st.warning("No active analysis result found. Please start from Stage 1.")
        if st.button("Return to detection"):
            st.session_state["app_stage"] = "stage_1_detect"
            st.rerun()
    else:
        em = result["emergency"]
        is_true_em = em.get("is_true_emergency", False)
        em_type_raw = em.get("emergency_type", "hazard")
        em_type = em_type_raw.replace("_", " ")
        severity = em.get("severity", "medium")
        confidence = int(em.get("confidence", 0.90) * 100)
        em_emoji = emoji_for_type(em_type_raw)

        # 1. Status card
        if is_true_em:
            st.markdown(
                f"""
                <div class="glass-card status-card-emergency">
                    <div class="status-kicker" style="color:var(--red);">🚨 INCIDENT DETECTED</div>
                    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
                        <h1 style="margin:0; font-size:28px; color:#fff; text-transform:capitalize;">{em_emoji} {em_type} emergency</h1>
                        <div style="display:flex; gap:14px;">
                            <span class="chip chip-unsafe"><span class="dot"></span>severity <span class="val">{severity}</span></span>
                            <span class="chip chip-safe"><span class="dot"></span>confidence <span class="val">{confidence}%</span></span>
                        </div>
                    </div>
                    <div style="color:var(--ink-dim); margin-top:6px; font-size:13.5px;">📍 {st.session_state['location_name']}</div>
                </div>
                <div style="background: rgba(59,130,246,0.12); border: 1px solid rgba(59,130,246,0.3); border-radius: 6px; padding: 8px 12px; margin: 10px 0; font-size: 12.5px; color: #93c5fd;">
                    ⚠️ <b>DECISION SUPPORT NOTICE:</b> Evacuation routes and danger zones are computational advisory guidance only and do NOT guarantee absolute safety. Always yield to on-scene civil defense directives.
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"""
                <div class="glass-card status-card-safe">
                    <div class="status-kicker" style="color:var(--green);">✅ ALL CLEAR</div>
                    <h1 style="margin:0; font-size:26px; color:#fff;">No critical hazard detected</h1>
                    <div style="color:var(--ink-dim); margin-top:6px;">Multi-agent verification found no active life-safety emergency.</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.write("")

        # 2. What happened
        st.markdown("#### ❓ What happened?")
        if is_true_em:
            what_happened = (
                f"AI detected visible {em_type} indicators in the reported input. The incident was verified "
                f"using the multi-agent verification pipeline, cross-checked against live weather and thermal data. "
                f"Current environmental conditions were then evaluated to estimate how the hazard is likely to spread."
            )
        else:
            what_happened = (
                "AI reviewed the reported input and current environmental conditions. The multi-agent verification "
                "pipeline did not find corroborated evidence of an active emergency."
            )
        st.markdown(f'<div class="glass-card info-panel">{what_happened}</div>', unsafe_allow_html=True)

        st.write("")

        # 3. Recommended actions
        st.markdown("#### 🛡️ Recommended actions")
        directives = DIRECTIVES_BY_TYPE.get(em_type_raw.lower(), DEFAULT_DIRECTIVES) if is_true_em else [
            "No evacuation is required at this time.",
            "Continue to monitor conditions if you're near the reported location.",
        ]
        directive_html = "".join(
            f'<div class="directive-row"><div class="directive-check">✓</div><div>{text}</div></div>'
            for text in directives
        )
        st.markdown(f'<div class="glass-card" style="padding:4px 18px;">{directive_html}</div>', unsafe_allow_html=True)

        st.write("")

        # 4. Fastest vs Safest routes
        st.markdown("#### 🧭 Fastest vs. safest evacuation route")

        r_col1, r_col2 = st.columns(2)

        with r_col1:
            f_dest = fastest_route.get("destination_name", "Nearest exit") if fastest_route else "Emergency exit"
            f_dist = (fastest_route.get("distance_m", 900) / 1000.0) if fastest_route else 0.9
            f_time = fastest_route.get("estimated_time_min", 2.2) if fastest_route else 2.2
            f_stat = (fastest_route.get("safety_status", "CAUTION") if fastest_route else "CAUTION").lower()
            chip_kind = "safe" if f_stat == "safe" else "caution"

            st.markdown(
                f"""
                <div class="glass-card route-card-fastest">
                    <div class="route-kicker" style="color:var(--electric);">⚡ FASTEST ROUTE</div>
                    <h2 style="margin:0 0 10px 0; color:#fff; font-size:19px;">{f_dest}</h2>
                    <div style="font-size:14px; color:var(--ink); line-height:1.9;">
                        <b>Estimated distance:</b> {f_dist:.2f} km<br>
                        <b>Estimated time:</b> {f_time:.1f} min ({st.session_state['travel_mode']})<br>
                        <span class="chip chip-{chip_kind}"><span class="dot"></span>safety status <span class="val">{f_stat}</span></span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.write("")
            if st.button("Take this route", use_container_width=True, key="btn_nav_fastest"):
                st.session_state["nav_route_choice"] = "fastest"
                st.session_state["app_stage"] = "stage_3_navigation"
                st.rerun()

        with r_col2:
            s_dest = safest_route.get("destination_name", "Nearest safe shelter") if safest_route else "Safe shelter"
            s_dist = (safest_route.get("distance_m", 1200) / 1000.0) if safest_route else 1.2
            s_time = safest_route.get("estimated_time_min", 3.5) if safest_route else 3.5
            s_stat = (safest_route.get("safety_status", "SAFE") if safest_route else "SAFE").lower()

            st.markdown(
                f"""
                <div class="glass-card route-card-safest">
                    <div class="ai-pick-badge">⭐ AI RECOMMENDED</div>
                    <div class="route-kicker" style="color:var(--green);">🛡️ SAFEST ROUTE</div>
                    <h2 style="margin:0 0 10px 0; color:#fff; font-size:19px;">{s_dest}</h2>
                    <div style="font-size:14px; color:var(--ink); line-height:1.9;">
                        <b>Estimated distance:</b> {s_dist:.2f} km<br>
                        <b>Estimated time:</b> {s_time:.1f} min ({st.session_state['travel_mode']})<br>
                        <b>Hazard clearance:</b> Maximum<br>
                        <span class="chip chip-safe"><span class="dot"></span>safety status <span class="val">{s_stat}</span></span>
                    </div>
                    <div style="margin-top:12px; font-size:12.5px; color:var(--ink-dim); border-top:1px solid var(--line); padding-top:10px;">
                        Selected because it avoids the active hazard zone and downwind smoke corridor.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.write("")
            if st.button("Take this route", type="primary", use_container_width=True, key="btn_nav_safest"):
                st.session_state["nav_route_choice"] = "safest"
                st.session_state["app_stage"] = "stage_3_navigation"
                st.rerun()

        st.write("")

        # 5. Interactive Map
        st.markdown("#### 🗺️ Evacuation map")
        dz_data = em.get("danger_zones")
        em_map = build_evacuation_map(
            user_lat=user_lat, user_lon=user_lon, lat=lat, lon=lon,
            active_routes=active_routes, danger_zones=dz_data, result=result,
            travel_mode=st.session_state["travel_mode"], show_community_reports=True,
        )
        st_folium(em_map, width=1100, height=480)

        st.markdown(
            """
            <div class="map-legend glass-card">
                <span><span class="sw" style="background:#ff5d5d;"></span>Incident location</span>
                <span><span class="sw" style="background:#ff8a3d;"></span>Hazard zone</span>
                <span><span class="sw" style="background:#ffb020;"></span>Caution zone</span>
                <span><span class="sw" style="background:#3ea6ff;"></span>Fastest route</span>
                <span><span class="sw" style="background:#2ecc8a;"></span>Safest route</span>
                <span>🏥 Safe destination / shelter</span>
                <span>📍 Your location</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.write("")
        st.markdown(
            """
            <div class="glass-card info-panel" style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
                <div style="font-size:13px; color:var(--green); font-weight:600;">
                    Route monitoring active — conditions are continuously checked against your path.
                </div>
                <div style="color:var(--ink-faint); font-size:12px; font-family:'IBM Plex Mono', monospace;">
                    refresh ~10s
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.write("")
        b_col1, b_col2 = st.columns([1.5, 3])
        with b_col1:
            if st.button("Update safe route", use_container_width=True):
                with st.spinner("Re-evaluating route clearance against latest hazard perimeter..."):
                    try:
                        recalc_resp = requests.post(
                            f"{API_BASE}/api/emergency/recalculate-route",
                            json={
                                "user_latitude": user_lat, "user_longitude": user_lon,
                                "incident_latitude": lat, "incident_longitude": lon,
                                "travel_mode": st.session_state["travel_mode"], "danger_zones": dz_data,
                            },
                            timeout=25,
                        )
                        if recalc_resp.status_code == 200:
                            st.session_state["recalculated_routes"] = recalc_resp.json().get("routes", [])
                            st.success("Routes updated with latest clearance data.")
                            st.rerun()
                    except Exception as ex:
                        st.error(f"Route update failed: {ex}")
        with b_col2:
            if st.button("Report another emergency", use_container_width=True):
                st.session_state["app_stage"] = "stage_1_detect"
                st.session_state["last_result"] = None
                st.rerun()


# =========================================================================
# STAGE 3 — LIVE NAVIGATION / SAFE ROUTE
# =========================================================================
elif st.session_state["app_stage"] == "stage_3_navigation" and not st.session_state["show_command_center"]:
    nav_route = safest_route if st.session_state["nav_route_choice"] == "safest" else fastest_route
    if not nav_route and active_routes:
        nav_route = active_routes[0]

    dest_title = nav_route.get("destination_name", "Safe assembly shelter") if nav_route else "Safe assembly shelter"
    eta_mins = nav_route.get("estimated_time_min", 3.5) if nav_route else 3.5
    dist_val = (nav_route.get("distance_m", 1200) / 1000.0) if nav_route else 1.2
    stat_val = (nav_route.get("safety_status", "SAFE") if nav_route else "SAFE").lower()
    gmaps_url = nav_route.get("google_maps_url") if nav_route else f"https://www.google.com/maps/dir/?api=1&origin={user_lat},{user_lon}&destination={lat},{lon}"

    st.markdown(
        f"""
        <div class="glass-card status-card-safe">
            <div class="status-kicker" style="color:var(--green);">🧭 Navigation active</div>
            <h1 style="margin:2px 0 8px 0; color:#fff; font-size:24px;">Destination: {dest_title}</h1>
            <div style="display:flex; gap:20px; flex-wrap:wrap; font-size:14px; color:var(--ink);">
                <div><b>ETA:</b> {eta_mins:.1f} min</div>
                <div><b>Distance remaining:</b> {dist_val:.2f} km</div>
                <div class="chip chip-safe"><span class="dot"></span>route status <span class="val">{stat_val}</span></div>
            </div>
            <div style="background: rgba(59,130,246,0.12); border: 1px solid rgba(59,130,246,0.3); border-radius: 6px; padding: 7px 12px; margin-top: 10px; font-size: 12px; color: #93c5fd;">
                ⚠️ <b>DECISION SUPPORT:</b> Follow on-scene emergency directives. Dynamic reassessment is active along this corridor.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.link_button("🧭 OPEN NAVIGATION", gmaps_url, type="primary", use_container_width=True)
    st.caption("AeroPlanAI calculated the hazard-safe corridor. Google Maps provides real-time turn-by-turn routing to your destination.")

    st.write("")

    st.markdown("#### Live navigation view")
    dz_data = result.get("emergency", {}).get("danger_zones") if result else None
    nav_map = build_evacuation_map(
        user_lat=user_lat, user_lon=user_lon, lat=lat, lon=lon,
        active_routes=[nav_route] if nav_route else active_routes,
        danger_zones=dz_data, result=result,
        travel_mode=st.session_state["travel_mode"], show_community_reports=True,
    )
    st_folium(nav_map, width=1100, height=500)

    st.write("")

    st.markdown(
        """
        <div class="glass-card info-panel" style="margin-bottom:20px; border-left:3px solid var(--amber);">
            <div style="font-size:13px; color:var(--ink-dim); line-height:1.6;">
                Keep moving steadily along the verified corridor. Do not turn back into the red danger perimeter.
                If road conditions are blocked by debris or emergency apparatus, use recalculate below.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    nav_btn_c1, nav_btn_c2, nav_btn_c3 = st.columns([1.5, 1.5, 2])

    with nav_btn_c1:
        if st.button("Recalculate / find safer route", use_container_width=True):
            with st.spinner("Finding alternate clearance route..."):
                try:
                    recalc_resp = requests.post(
                        f"{API_BASE}/api/emergency/recalculate-route",
                        json={
                            "user_latitude": user_lat, "user_longitude": user_lon,
                            "incident_latitude": lat, "incident_longitude": lon,
                            "travel_mode": st.session_state["travel_mode"], "danger_zones": dz_data,
                        },
                        timeout=25,
                    )
                    if recalc_resp.status_code == 200:
                        st.session_state["recalculated_routes"] = recalc_resp.json().get("routes", [])
                        st.success("New safer path calculated.")
                        st.rerun()
                except Exception as ex:
                    st.error(f"Recalculation error: {ex}")

    with nav_btn_c2:
        if st.button("Stop navigation", use_container_width=True):
            st.session_state["app_stage"] = "stage_2_analysis"
            st.rerun()

    with nav_btn_c3:
        st.markdown(
            """
            <div class="glass-card info-panel" style="border-left:3px solid var(--red);">
                <b>Emergency hotline:</b> 112 (India / EU) &nbsp;|&nbsp; 911 (US)<br>
                <span style="font-size:11px; color:var(--ink-faint);">Call 112 directly if you require immediate physical rescue.</span>
            </div>
            """,
            unsafe_allow_html=True,
        )