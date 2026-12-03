import {
  AgentGraphResult,
  AlertLogItem,
  AssistanceRequest,
  Camera,
  CommunityReport,
  FrameDetectionResult,
  IncidentTrackingStatus,
  SystemHealth,
} from '../types';

const API_BASE = '/api';

export async function runEmergencyPipeline(payload: {
  latitude: number;
  longitude: number;
  source?: string;
  travel_mode?: string;
  user_latitude?: number;
  user_longitude?: number;
  alert_phone?: string;
  trapped_no_exit?: boolean;
}): Promise<AgentGraphResult> {
  const res = await fetch(`${API_BASE}/emergency/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Emergency pipeline run failed');
  }
  return res.json();
}

export async function runEmergencyUpload(formData: FormData): Promise<AgentGraphResult> {
  const res = await fetch(`${API_BASE}/emergency/run-upload`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Emergency image upload failed');
  }
  return res.json();
}

export async function detectCameraFrame(
  file: Blob | File,
  signal?: AbortSignal,
  options?: {
    latitude?: number;
    longitude?: number;
    auto_escalate?: boolean;
    alert_phone?: string;
    trapped_no_exit?: boolean;
  }
): Promise<FrameDetectionResult> {
  const fd = new FormData();
  fd.append('file', file, file instanceof File ? file.name : 'frame.jpg');
  if (typeof options?.latitude === 'number' && !Number.isNaN(options.latitude)) {
    fd.append('latitude', String(options.latitude));
  }
  if (typeof options?.longitude === 'number' && !Number.isNaN(options.longitude)) {
    fd.append('longitude', String(options.longitude));
  }
  fd.append('auto_escalate', options?.auto_escalate === false ? 'false' : 'true');
  if (options?.alert_phone && options.alert_phone.trim()) {
    fd.append('alert_phone', options.alert_phone.trim());
  }
  if (options?.trapped_no_exit) {
    fd.append('trapped_no_exit', 'true');
  }
  const res = await fetch(`${API_BASE}/emergency/detect-frame`, {
    method: 'POST',
    body: fd,
    signal,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Live frame detection failed');
  }
  return res.json();
}

export async function recalculateRoute(payload: {
  user_latitude: number;
  user_longitude: number;
  incident_latitude: number;
  incident_longitude: number;
  emergency_type?: string;
  wind_direction_deg?: number;
  wind_speed_ms?: number;
  danger_radius_m?: number;
  travel_mode?: string;
  danger_zones?: any;
}): Promise<any> {
  const res = await fetch(`${API_BASE}/emergency/recalculate-route`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error('Route recalculation failed');
  return res.json();
}

export async function captureGeolocation(data: {
  latitude: number;
  longitude: number;
  accuracy_m?: number;
  location_source?: string;
  captured_at?: string;
}) {
  const res = await fetch(`${API_BASE}/emergency/capture-geolocation`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  return res.json();
}

export async function fetchLatestGeolocation() {
  const res = await fetch(`${API_BASE}/emergency/latest-geolocation`);
  return res.json();
}

export async function fetchHistory(limit = 20): Promise<any[]> {
  const res = await fetch(`${API_BASE}/emergency/history?limit=${limit}`);
  if (!res.ok) return [];
  return res.json();
}

export async function fetchLatestActiveEmergency(): Promise<AgentGraphResult | null> {
  try {
    const res = await fetch(`${API_BASE}/emergency/latest-active`);
    if (!res.ok) return null;
    const data = await res.json();
    return data && data.emergency ? data : null;
  } catch {
    return null;
  }
}

export async function fetchIncidentTimeline(incidentId: string): Promise<any[]> {
  const res = await fetch(`${API_BASE}/emergency/timeline/${incidentId}`);
  if (!res.ok) return [];
  return res.json();
}

export async function fetchIncidentScenarios(incidentId: string): Promise<any[]> {
  const res = await fetch(`${API_BASE}/emergency/scenarios/${incidentId}`);
  if (!res.ok) return [];
  return res.json();
}

export async function fetchCameras(): Promise<Camera[]> {
  const res = await fetch(`${API_BASE}/cameras`);
  if (!res.ok) return [];
  return res.json();
}

export async function createCamera(data: Partial<Camera>): Promise<Camera> {
  const res = await fetch(`${API_BASE}/cameras`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error('Failed to register camera');
  return res.json();
}

export async function startCamera(id: string) {
  const res = await fetch(`${API_BASE}/cameras/${id}/start`, { method: 'POST' });
  return res.json();
}

export async function stopCamera(id: string) {
  const res = await fetch(`${API_BASE}/cameras/${id}/stop`, { method: 'POST' });
  return res.json();
}

export async function restartCamera(id: string) {
  const res = await fetch(`${API_BASE}/cameras/${id}/restart`, { method: 'POST' });
  return res.json();
}

export async function fetchAssistanceRequests(): Promise<AssistanceRequest[]> {
  const res = await fetch(`${API_BASE}/rescue/assistance`);
  if (!res.ok) return [];
  return res.json();
}

export async function submitAssistanceRequest(data: {
  requester_name: string;
  contact: string;
  alert_phone?: string;
  latitude: number;
  longitude: number;
  urgency: string;
  category: string;
  people_count: number;
  condition_notes?: string;
}): Promise<AssistanceRequest> {
  const res = await fetch(`${API_BASE}/rescue/assistance`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error('Failed to submit assistance request');
  return res.json();
}

export async function assignResponder(data: {
  responder_id: string;
  responder_name: string;
  role: string;
  assistance_request_id?: string;
  incident_id?: string;
  notes?: string;
  commander_approved?: boolean;
  send_external_alert?: boolean;
  alert_phone?: string;
}) {
  const res = await fetch(`${API_BASE}/rescue/responders/assign`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to assign responder' }));
    throw new Error(err.detail || 'Failed to assign responder');
  }
  return res.json();
}

export async function fetchRescueAlertConfig(): Promise<{
  communication_mode?: 'auto' | 'simulation' | string;
  twilio_configured: boolean;
  twilio_status?: string;
  sms_configured?: boolean;
  voice_configured?: boolean;
  whatsapp_configured?: boolean;
  whatsapp_provider?: string;
  default_alert_phone_configured: boolean;
  default_alert_phone?: string;
  emergency_dial_number: string;
  command_desk_phone?: string;
  escalation_fallback_phone?: string;
  escalation_timeout_seconds?: number;
}> {
  const res = await fetch(`${API_BASE}/rescue/alert-config`);
  if (!res.ok) {
    return {
      communication_mode: 'auto',
      twilio_configured: false,
      twilio_status: 'NOT_CONFIGURED',
      whatsapp_configured: false,
      default_alert_phone_configured: true,
      default_alert_phone: '+919110816100',
      emergency_dial_number: '+919110816100',
    };
  }
  return res.json();
}

export async function setAlertCommunicationMode(mode: 'simulation' | 'auto' | 'live') {
  const res = await fetch(`${API_BASE}/rescue/alert-config/mode`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode }),
  });
  if (!res.ok) throw new Error('Failed to update communication mode');
  return res.json();
}

export async function fetchIncidentTrackingStatus(incidentId: string): Promise<IncidentTrackingStatus | null> {
  const res = await fetch(`${API_BASE}/emergency/${encodeURIComponent(incidentId)}/status`);
  if (!res.ok) return null;
  return res.json();
}

export async function acknowledgeIncident(
  incidentId: string,
  payload: { responder_name: string; team_name?: string; department?: string; notes?: string }
) {
  const res = await fetch(`${API_BASE}/rescue/incidents/${encodeURIComponent(incidentId)}/acknowledge`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Acknowledge failed' }));
    throw new Error(err.detail || 'Failed to acknowledge incident');
  }
  return res.json();
}

export async function updateIncidentResponseStatus(
  incidentId: string,
  payload: {
    response_status: 'acknowledged' | 'assigned' | 'en_route' | 'on_scene' | 'resolved';
    assigned_team?: string;
    assigned_department?: string;
    updated_by?: string;
    notes?: string;
  }
) {
  const res = await fetch(`${API_BASE}/rescue/incidents/${encodeURIComponent(incidentId)}/status`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Status update failed' }));
    throw new Error(err.detail || 'Failed to update response status');
  }
  return res.json();
}

export async function escalateIncident(
  incidentId: string,
  payload?: { target_phone?: string; reason?: string; escalated_by?: string }
) {
  const res = await fetch(`${API_BASE}/rescue/incidents/${encodeURIComponent(incidentId)}/escalate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload || {}),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Escalation failed' }));
    throw new Error(err.detail || 'Failed to escalate incident');
  }
  return res.json();
}

export async function dispatchExternalAlert(data: {
  commander_approved: boolean;
  target_phone?: string;
  summary: string;
  latitude?: number;
  longitude?: number;
  incident_id?: string;
  assistance_request_id?: string;
}) {
  const res = await fetch(`${API_BASE}/rescue/alerts/dispatch`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to dispatch external alert' }));
    throw new Error(err.detail || 'Failed to dispatch external alert');
  }
  return res.json();
}

export async function fetchAlerts(limit = 30): Promise<AlertLogItem[]> {
  const res = await fetch(`${API_BASE}/alerts?limit=${limit}`);
  if (!res.ok) return [];
  return res.json();
}

export async function fetchEmergencyResources() {
  const res = await fetch(`${API_BASE}/rescue/resources`);
  if (!res.ok) return [];
  return res.json();
}

export async function fetchSystemHealth(): Promise<SystemHealth> {
  const res = await fetch(`${API_BASE}/system-health`);
  if (!res.ok) throw new Error('Health check unreachable');
  return res.json();
}

export async function fetchCommunityReports(): Promise<CommunityReport[]> {
  const res = await fetch(`${API_BASE}/emergency/community-reports`);
  if (!res.ok) return [];
  return res.json();
}

export async function submitCommunityReport(data: {
  emergency_type: string;
  description: string;
  latitude: number;
  longitude: number;
  reported_by?: string;
  severity?: string;
  alert_phone?: string;
  trapped_no_exit?: boolean;
}) {
  const res = await fetch(`${API_BASE}/emergency/community-report`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error('Failed to submit field report');
  return res.json();
}
