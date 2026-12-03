"""
AeroPlan-Agent :: Autonomous Incident Report Generator
Generates a standalone, professional HTML incident dossier for academic
evaluation, first-responder handover, and audit compliance.
"""
import datetime
from typing import Dict, Any


def generate_html_incident_report(result: Dict[str, Any]) -> str:
    """
    Transforms the complete multi-agent pipeline result into a self-contained,
    printable HTML Emergency Incident Dossier with explicit data provenance.
    """
    em = result.get("emergency") or {}
    inc_id = em.get("incident_id") or em.get("id") or "INC-STANDBY"
    now_str = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")

    lat = em.get("latitude", 0.0)
    lon = em.get("longitude", 0.0)
    is_true = em.get("is_true_emergency", False)
    em_type = em.get("emergency_type", "none").replace("_", " ").upper()
    status = "VERIFIED EMERGENCY" if is_true else "BENIGN / NON-HAZARD"
    conf = int(em.get("confidence", 0.0) * 100)
    severity = em.get("severity", "none").upper()
    risk_score = em.get("risk_score", 0.0)

    # Weather
    weather = result.get("weather") or {}
    w_source = weather.get("source", "synthetic_fallback")
    w_live = "LIVE" if weather.get("is_live") else "FALLBACK"
    w_temp = weather.get("temperature_c", "-")
    w_hum = weather.get("humidity_pct", "-")
    w_wind = weather.get("wind_speed_ms", "-")
    w_rain = weather.get("rainfall_mm", 0.0)
    w_cond = weather.get("condition", "clear").upper()

    # Satellite
    sat = result.get("satellite") or {}
    firms = sat.get("firms") or {}
    sat_available = firms.get("available", False)
    sat_hotspots = firms.get("hotspot_count", 0)
    sat_prov = "LIVE" if sat_available else "UNAVAILABLE"

    # Image
    img_b64 = result.get("annotated_image_base64", "")
    img_html = f'<img src="data:image/jpeg;base64,{img_b64}" style="max-width:100%; border-radius:4px; border:1px solid #ddd;" />' if img_b64 else '<p><i>No annotated visual frame available.</i></p>'

    # Detections
    dets = em.get("detections", [])
    dets_rows = "".join(
        f"<tr><td>{d.get('label','').upper()}</td><td>{int(d.get('confidence',0)*100)}%</td><td>{d.get('bbox',[])}</td></tr>"
        for d in dets
    ) or "<tr><td colspan='3'><i>No objects detected</i></td></tr>"

    # Scene Analysis
    scene = result.get("scene_analysis") or {}
    coll_tier = scene.get("collision_tier", "NORMAL TRAFFIC")
    coll_conf = scene.get("collision_confidence", 0)
    flood_st = scene.get("flood_status", "NO FLOOD EVIDENCE")
    v_count = scene.get("vehicle_count", 0)
    p_count = scene.get("person_count", 0)

    # Routes
    routes = em.get("routes", [])
    routes_rows = "".join(
        f"<tr><td>{r.get('route_type','').upper()}</td><td>{r.get('algorithm','').upper()}</td><td>{r.get('destination_name','')}</td><td>{r.get('distance_m','-')} m</td><td>~{r.get('estimated_time_min','-')} min</td></tr>"
        for r in routes
    ) or "<tr><td colspan='5'><i>No evacuation route dispatched (Non-hazard)</i></td></tr>"

    # Agent Logs
    logs = result.get("agent_logs", [])
    logs_rows = "".join(
        f"<tr><td><b>{l.get('agent_name','')}</b></td><td>{l.get('action','')}</td><td>{l.get('input_summary','')}</td><td>{l.get('output_summary','')}</td><td>{l.get('duration_ms','-')} ms</td></tr>"
        for l in logs
    ) or "<tr><td colspan='5'><i>No execution logs recorded</i></td></tr>"

    # Reasoning Chain
    chain = result.get("reasoning_chain", [])
    chain_html = "".join(
        f"<div style='margin-bottom:8px;'><b>{c.get('step')}:</b> <span style='color:#444;'>{c.get('detail')}</span></div>"
        for c in chain
    )

    # Narrative
    narrative = em.get("reasoning", "").replace("\n", "<br>")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>AeroPlan-Agent Incident Report - {inc_id}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; margin: 30px; color: #222; background: #fafafa; }}
  .container {{ max-width: 960px; margin: 0 auto; background: #fff; padding: 36px; border: 1px solid #e1e4e8; border-radius: 6px; box-shadow: 0 2px 10px rgba(0,0,0,0.05); }}
  .header {{ border-bottom: 2px solid #111; padding-bottom: 16px; margin-bottom: 24px; display: flex; justify-content: space-between; align-items: flex-end; }}
  .badge {{ display: inline-block; padding: 4px 10px; border-radius: 4px; font-weight: bold; font-size: 13px; letter-spacing: 0.5px; }}
  .badge-danger {{ background: #ffe3e6; color: #d73a49; border: 1px solid #d73a49; }}
  .badge-success {{ background: #dcffe4; color: #28a745; border: 1px solid #28a745; }}
  .badge-prov {{ background: #e8f4fd; color: #0366d6; border: 1px solid #0366d6; font-size: 11px; padding: 2px 6px; }}
  .badge-fallback {{ background: #fffbdd; color: #b08800; border: 1px solid #b08800; font-size: 11px; padding: 2px 6px; }}
  .badge-sim {{ background: #f1f8ff; color: #6f42c1; border: 1px solid #6f42c1; font-size: 11px; padding: 2px 6px; }}
  h2 {{ border-left: 4px solid #0366d6; padding-left: 10px; margin-top: 30px; margin-bottom: 14px; font-size: 18px; color: #111; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 10px; margin-bottom: 20px; font-size: 13px; }}
  th, td {{ border: 1px solid #e1e4e8; padding: 8px 12px; text-align: left; }}
  th {{ background: #f6f8fa; font-weight: 600; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .card {{ border: 1px solid #e1e4e8; border-radius: 4px; padding: 14px; background: #fcfcfc; }}
  .card b {{ color: #333; }}
  .metric {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
  .narrative-box {{ background: #f6f8fa; border: 1px solid #e1e4e8; padding: 16px; border-radius: 4px; font-size: 13px; line-height: 1.6; }}
  @media print {{ body {{ margin: 0; background: #fff; }} .container {{ border: none; box-shadow: none; padding: 0; }} }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <div>
      <span style="font-size:12px; font-weight:700; color:#586069; letter-spacing:1px;">AUTONOMOUS INCIDENT DOSSIER</span>
      <h1 style="margin:4px 0 0 0; font-size:26px;">AeroPlan-Agent Emergency Operations</h1>
      <span style="font-size:13px; color:#586069;">Incident ID: <b>{inc_id}</b> &nbsp;|&nbsp; Generated: {now_str}</span>
    </div>
    <div style="text-align:right;">
      <span class="badge {'badge-danger' if is_true else 'badge-success'}">{status}</span>
    </div>
  </div>

  <h2>1. Executive Incident Summary</h2>
  <div class="grid">
    <div class="card">
      <div><b>Incident Classification:</b> {em_type}</div>
      <div><b>Coordinates:</b> ({lat:.4f}, {lon:.4f})</div>
      <div><b>Verification Confidence:</b> {conf}%</div>
      <div><b>Severity Tier:</b> {severity}</div>
      <div><b>Calculated Risk Score:</b> <span class="metric">{risk_score}/100</span></div>
    </div>
    <div class="card">
      <div><b>Affected Area Estimate:</b> {em.get('affected_area_m2', 0):.0f} m²</div>
      <div><b>Affected Population Est.:</b> {em.get('affected_population_estimate', 0)} persons</div>
      <div><b>Traffic Interaction Tier:</b> {coll_tier} ({coll_conf}/100)</div>
      <div><b>Flood Inundation Tier:</b> {flood_st}</div>
      <div><b>System Status:</b> {'🚨 ACTIVE RESPONSE' if is_true else '🟢 SURVEILLANCE STANDBY'}</div>
    </div>
  </div>

  <h2>2. Computer Vision & Scene Intelligence</h2>
  <div style="margin-bottom:14px;">{img_html}</div>
  <table>
    <thead><tr><th>Detected Class</th><th>Confidence</th><th>Bounding Box (x1, y1, x2, y2)</th></tr></thead>
    <tbody>{dets_rows}</tbody>
  </table>
  <div class="card">
    <b>Scene Understanding Synthesis:</b> {scene.get('scene_summary', 'Normal transit conditions.')}
  </div>

  <h2>3. Environmental & Satellite Context (Data Provenance)</h2>
  <div class="grid">
    <div class="card">
      <div style="display:flex; justify-content:space-between;">
        <b>Meteorological Telemetry</b>
        <span class="badge {'badge-prov' if weather.get('is_live') else 'badge-fallback'}">{w_source.upper()} ({w_live})</span>
      </div>
      <div style="margin-top:8px;"><b>Condition:</b> {w_cond}</div>
      <div><b>Temperature:</b> {w_temp} °C</div>
      <div><b>Humidity:</b> {w_hum} %</div>
      <div><b>Wind Speed:</b> {w_wind} m/s</div>
      <div><b>Rainfall (1h):</b> {w_rain} mm</div>
    </div>
    <div class="card">
      <div style="display:flex; justify-content:space-between;">
        <b>NASA FIRMS Thermal Satellite</b>
        <span class="badge {'badge-prov' if sat_available else 'badge-fallback'}">FIRMS ({sat_prov})</span>
      </div>
      <div style="margin-top:8px;"><b>Hotspots Detected:</b> {sat_hotspots}</div>
      <div><b>Buffer Radius:</b> 0.15°</div>
      <div><b>Status:</b> {'Corroborated thermal hotspot' if sat_hotspots > 0 else 'Zero thermal anomalies recorded in buffer'}</div>
    </div>
  </div>

  <h2>4. Evacuation Planning & Critical Infrastructure</h2>
  <table>
    <thead><tr><th>Route Type</th><th>Algorithm</th><th>Safe Assembly Shelter</th><th>Distance</th><th>Est. Travel Time</th></tr></thead>
    <tbody>{routes_rows}</tbody>
  </table>

  <h2>5. Explainable AI Audit Narrative</h2>
  <div class="narrative-box">
    {narrative}
  </div>

  <h2>6. Multi-Agent Reasoning Chain</h2>
  <div class="card">
    {chain_html}
  </div>

  <h2>7. Multi-Agent Execution Telemetry</h2>
  <table>
    <thead><tr><th>Agent Node</th><th>Action</th><th>Input Summary</th><th>Output Summary</th><th>Duration</th></tr></thead>
    <tbody>{logs_rows}</tbody>
  </table>

  <h2>8. System Limitations & Academic Compliance</h2>
  <div style="font-size:12px; color:#666; line-height:1.5;">
    <p><b>Model Architecture:</b> Ultralytics YOLOv11 (COCO baseline) supplemented with computer vision color/texture disaster cues and spatial scene reasoning. Real-time inference executed locally.</p>
    <p><b>Alert Protocol:</b> All emergency notifications (Police, Fire, Ambulance, SMS, Voice) are <span class="badge badge-sim">SIMULATED ONLY</span>. No real emergency dispatch occurs.</p>
    <p><b>Data Provenance:</b> Weather data is fetched in real-time from Open-Meteo / OpenWeatherMap (or synthetic fallback if air-gapped). Satellite context is provided by NASA FIRMS.</p>
  </div>
</div>
</body>
</html>"""
    return html
