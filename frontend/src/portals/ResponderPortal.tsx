import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  Camera,
  Activity,
  Clock,
  AlertTriangle,
  CheckCircle2,
  Play,
  Square,
  RotateCw,
  Plus,
  Lock,
  LifeBuoy,
  FileText,
  Cpu,
  MapPin,
  Wind,
  Satellite,
  Send,
  Eye,
  Sliders,
  History,
  Phone,
  Bell,
  BellRing,
  Volume2,
  VolumeX,
  Shield,
  ArrowRight,
  Unlock,
  Navigation,
  ExternalLink,
  EyeOff,
  Radio,
} from 'lucide-react';
import {
  fetchCameras,
  startCamera,
  stopCamera,
  restartCamera,
  createCamera,
  fetchAssistanceRequests,
  assignResponder,
  fetchEmergencyResources,
  fetchSystemHealth,
  fetchHistory,
  fetchLatestActiveEmergency,
  fetchAlerts,
  dispatchExternalAlert,
  fetchRescueAlertConfig,
  setAlertCommunicationMode,
  fetchIncidentTrackingStatus,
  acknowledgeIncident,
  updateIncidentResponseStatus,
  escalateIncident,
} from '../services/api';
import { wsClient } from '../services/websocket';
import {
  Camera as CameraType,
  AssistanceRequest,
  AlertLogItem,
  SystemHealth,
  AgentGraphResult,
  IncidentTrackingStatus,
} from '../types';
import { IncidentMap } from '../components/map/IncidentMap';
import { DecisionNotice } from '../components/common/DecisionNotice';
import { ResponderTab } from '../components/Navbar';

interface ResponderPortalProps {
  isAuthenticated: boolean;
  onLogin: () => void;
  activeResult: AgentGraphResult | null;
  onSyncActiveResult?: (res: AgentGraphResult | null) => void;
  activeTab: ResponderTab;
  onChangeTab: (tab: ResponderTab) => void;
  onPendingRescueCountChange?: (count: number) => void;
}

export const ResponderPortal: React.FC<ResponderPortalProps> = ({
  isAuthenticated,
  onLogin,
  activeResult,
  onSyncActiveResult,
  activeTab,
  onChangeTab,
  onPendingRescueCountChange,
}) => {
  const [tokenInput, setTokenInput] = useState('');
  const [showAuthKey, setShowAuthKey] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);

  // Cameras state
  const [cameras, setCameras] = useState<CameraType[]>([]);
  const [loadingCameras, setLoadingCameras] = useState(false);
  const [cameraActionId, setCameraActionId] = useState<string | null>(null);
  const [frameTick, setFrameTick] = useState<number>(() => Date.now());
  const [showAddCam, setShowAddCam] = useState(false);
  const [camName, setCamName] = useState('');
  const [camType, setCamType] = useState<'webcam' | 'rtsp' | 'file' | 'synthetic'>('synthetic');
  const [camUrl, setCamUrl] = useState('synth://surveillance-sim');
  const [camLat, setCamLat] = useState('12.9716');
  const [camLon, setCamLon] = useState('77.5946');

  // Triage & notification log state
  const [requests, setRequests] = useState<AssistanceRequest[]>([]);
  const [resources, setResources] = useState<any[]>([]);
  const [alerts, setAlerts] = useState<AlertLogItem[]>([]);
  const [commanderSignoffs, setCommanderSignoffs] = useState<Record<string, boolean>>({});
  const [selectedUnits, setSelectedUnits] = useState<Record<string, string>>({});
  const [sendExternalOnAssign, setSendExternalOnAssign] = useState<Record<string, boolean>>({});
  const [externalTargetPhone, setExternalTargetPhone] = useState('+919110816100');
  const [externalDispatchApproved, setExternalDispatchApproved] = useState(false);
  const [externalDispatching, setExternalDispatching] = useState(false);
  const [dispatchingRequestId, setDispatchingRequestId] = useState<string | null>(null);
  const [dispatchBanner, setDispatchBanner] = useState<{
    tone: 'success' | 'warning' | 'error';
    title: string;
    detail?: string;
  } | null>(null);

  // Health, incident lifecycle & multi-channel communication state
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [incidents, setIncidents] = useState<any[]>([]);
  const [selectedAgentStep, setSelectedAgentStep] = useState<number>(1);
  const [commConfig, setCommConfig] = useState<Awaited<ReturnType<typeof fetchRescueAlertConfig>> | null>(null);
  const [commModeBusy, setCommModeBusy] = useState(false);
  const [incidentTracking, setIncidentTracking] = useState<IncidentTrackingStatus | null>(null);
  const [incidentActionBusy, setIncidentActionBusy] = useState<string | null>(null);
  const [responseNote, setResponseNote] = useState('');

  // Command Desk Alert Audio & Unattended Hazard Banner state
  const [soundEnabled, setSoundEnabled] = useState(true);
  const [audioBlocked, setAudioBlocked] = useState(false);
  const [unackAlert, setUnackAlert] = useState<{
    id: string;
    kind: 'hazard' | 'sos';
    title: string;
    detail: string;
    targetPhone?: string;
    deliveryStatus?: string;
    receivedAt: string;
  } | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const seenAlertKeysRef = useRef<Set<string>>(new Set());

  const playAlertChime = useCallback(
    async (forcePlay = false) => {
      if (!soundEnabled && !forcePlay) return;
      try {
        const AudioCtx =
          window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
        if (!AudioCtx) return;
        if (!audioCtxRef.current || audioCtxRef.current.state === 'closed') {
          audioCtxRef.current = new AudioCtx();
        }
        const ctx = audioCtxRef.current;
        if (ctx.state === 'suspended') {
          await ctx.resume();
        }
        if (ctx.state !== 'running') {
          setAudioBlocked(true);
          return;
        }
        setAudioBlocked(false);

        const now = ctx.currentTime;
        const freqs = [880, 1174.66, 880];
        freqs.forEach((freq, idx) => {
          const osc = ctx.createOscillator();
          const gain = ctx.createGain();
          osc.type = 'triangle';
          osc.frequency.setValueAtTime(freq, now + idx * 0.14);
          gain.gain.setValueAtTime(0.001, now + idx * 0.14);
          gain.gain.exponentialRampToValueAtTime(0.18, now + idx * 0.14 + 0.02);
          gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.14 + 0.13);
          osc.connect(gain);
          gain.connect(ctx.destination);
          osc.start(now + idx * 0.14);
          osc.stop(now + idx * 0.14 + 0.14);
        });
      } catch {
        setAudioBlocked(true);
      }
    },
    [soundEnabled]
  );

  // Unlock browser AudioContext smoothly on first responder pointer interaction inside dashboard
  useEffect(() => {
    if (!isAuthenticated || !audioBlocked || !soundEnabled) return;
    const unlock = () => {
      void playAlertChime(true);
    };
    window.addEventListener('pointerdown', unlock, { once: true });
    return () => window.removeEventListener('pointerdown', unlock);
  }, [isAuthenticated, audioBlocked, soundEnabled, playAlertChime]);

  // RBAC Login handler
  const handleAuthSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (tokenInput.trim() === 'RESPONDER-77' || tokenInput.trim().toUpperCase() === 'COMMANDER') {
      onLogin();
      setAuthError(null);
    } else {
      setAuthError('Access Denied: Invalid responder access token / credentials.');
    }
  };

  // Deduplicate list items by id
  const upsertById = <T extends { id: string }>(items: T[], incoming: T): T[] => {
    const idx = items.findIndex((item) => item.id === incoming.id);
    if (idx >= 0) {
      const next = [...items];
      next[idx] = { ...next[idx], ...incoming };
      return next;
    }
    return [incoming, ...items];
  };

  // Deduplicate SOS requests by id AND fallback signature (reporter_name + contact + condition_notes)
  const sosFallbackKey = (r: AssistanceRequest) =>
    `${(r.requester_name || '').trim().toLowerCase()}|${(r.contact || '').trim()}|${(
      r.condition_notes || ''
    )
      .trim()
      .toLowerCase()}`;

  const upsertSosRequest = (items: AssistanceRequest[], incoming: AssistanceRequest): AssistanceRequest[] => {
    const incomingKey = sosFallbackKey(incoming);
    const idx = items.findIndex((item) => item.id === incoming.id || sosFallbackKey(item) === incomingKey);
    if (idx >= 0) {
      const next = [...items];
      next[idx] = { ...next[idx], ...incoming };
      return next;
    }
    return [incoming, ...items];
  };

  const isSosDispatched = (status?: string) =>
    ['assigned', 'dispatched', 'en_route', 'in_progress'].includes((status || '').toLowerCase());

  // Unified camera UI status mapper (keeps header counter and card badges strictly aligned)
  const getCameraUiState = (cam: CameraType) => {
    const raw = (cam.status || 'idle').toLowerCase();
    if (raw === 'running' || raw === 'active') {
      return {
        label: 'LIVE' as const,
        isRunning: true,
        dotClass: 'bg-emerald-500 animate-pulse',
        badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      };
    }
    if (raw === 'starting' || raw === 'reconnecting') {
      return {
        label: 'CONNECTING' as const,
        isRunning: true,
        dotClass: 'bg-amber-500 animate-pulse',
        badgeClass: 'bg-amber-50 text-amber-700 border-amber-200',
      };
    }
    if (raw === 'error' || raw === 'failed') {
      return {
        label: 'ERROR' as const,
        isRunning: false,
        dotClass: 'bg-rose-500',
        badgeClass: 'bg-rose-50 text-rose-700 border-rose-200',
      };
    }
    return {
      label: 'STOPPED' as const,
      isRunning: false,
      dotClass: 'bg-slate-400',
      badgeClass: 'bg-slate-100 text-slate-600 border-slate-200',
    };
  };

  // Load cameras
  const loadCameras = useCallback(async () => {
    setLoadingCameras(true);
    try {
      const data = await fetchCameras();
      setCameras(data);
    } catch (e) {
      console.error(e);
    } finally {
      setLoadingCameras(false);
    }
  }, []);

  // Load triage & notification logs
  const loadTriage = useCallback(async () => {
    try {
      const [reqs, res, alertRows] = await Promise.all([
        fetchAssistanceRequests(),
        fetchEmergencyResources(),
        fetchAlerts(30),
      ]);
      const dedupedReqs = reqs.reduce<AssistanceRequest[]>((acc, r) => upsertSosRequest(acc, r), []);
      const dedupedAlerts = alertRows.reduce<AlertLogItem[]>((acc, a) => upsertById(acc, a), []);
      setRequests(dedupedReqs);
      setResources(res);
      setAlerts(dedupedAlerts);
      const pendingList = dedupedReqs.filter((r) => !isSosDispatched(r.status) && r.status !== 'resolved');
      onPendingRescueCountChange?.(pendingList.length);
      const latestPending = pendingList[0];
      if (latestPending && !seenAlertKeysRef.current.has(`sos:${latestPending.id}`)) {
        seenAlertKeysRef.current.add(`sos:${latestPending.id}`);
        setUnackAlert((prev) =>
          prev || {
            id: latestPending.id,
            kind: 'sos',
            title: `Pending ${latestPending.urgency.toUpperCase()} SOS · ${latestPending.requester_name}`,
            detail:
              latestPending.condition_notes ||
              `${latestPending.category} request (${latestPending.people_count} person(s)) awaiting responder dispatch.`,
            targetPhone: latestPending.contact,
            receivedAt: latestPending.created_at,
          }
        );
        void playAlertChime();
      }
    } catch (e) {
      console.error(e);
    }
  }, [onPendingRescueCountChange, playAlertChime]);

  // Load health, communication config & history
  const loadHealthAndHistory = useCallback(async () => {
    try {
      const [h, hist, cfg] = await Promise.all([
        fetchSystemHealth(),
        fetchHistory(15),
        fetchRescueAlertConfig(),
      ]);
      setHealth(h);
      setIncidents(hist);
      setCommConfig(cfg);
    } catch (e) {
      console.error(e);
    }
  }, []);

  const refreshActiveTracking = useCallback(async () => {
    const incId = activeResult?.emergency?.incident_id || activeResult?.emergency?.emergency_id;
    if (!incId) {
      setIncidentTracking(null);
      return;
    }
    const statusData = await fetchIncidentTrackingStatus(incId).catch(() => null);
    if (statusData) {
      setIncidentTracking(statusData);
    }
  }, [activeResult?.emergency?.incident_id, activeResult?.emergency?.emergency_id]);

  const syncLatestIncident = useCallback(async () => {
    try {
      const latest = await fetchLatestActiveEmergency();
      if (latest?.emergency) {
        onSyncActiveResult?.(latest);
        const em = latest.emergency;
        const incId = em.incident_id || em.emergency_id || 'INC-LIVE';
        const seenKey = `inc:${incId}`;
        if (em.is_true_emergency && !seenAlertKeysRef.current.has(seenKey)) {
          seenAlertKeysRef.current.add(seenKey);
          setUnackAlert((prev) =>
            prev || {
              id: incId,
              kind: 'hazard',
              title: `Live Emergency Alert · ${String(em.emergency_type || 'hazard').toUpperCase()} (${String(em.severity || 'HIGH').toUpperCase()})`,
              detail:
                em.reasoning ||
                `Confirmed hazard near GPS (${Number(em.latitude || 12.9716).toFixed(4)}, ${Number(em.longitude || 77.5946).toFixed(4)}). Risk ${Math.round(Number(em.risk_score || 0))}/100.`,
              receivedAt: new Date().toISOString(),
            }
          );
          void playAlertChime();
        }
      }
    } catch {
      // silent retry on next interval
    }
  }, [onSyncActiveResult, playAlertChime]);

  useEffect(() => {
    if (isAuthenticated) {
      void loadCameras();
      void loadTriage();
      void loadHealthAndHistory();
      void syncLatestIncident();
      void refreshActiveTracking();
    }
  }, [isAuthenticated, loadCameras, loadTriage, loadHealthAndHistory, syncLatestIncident, refreshActiveTracking]);

  // Keep Command Desk synchronized every 5s with emergencies detected on the Citizen first page
  useEffect(() => {
    if (!isAuthenticated) return;
    const poll = setInterval(() => {
      void loadTriage();
      void loadHealthAndHistory();
      void syncLatestIncident();
      void refreshActiveTracking();
    }, 5000);
    return () => clearInterval(poll);
  }, [isAuthenticated, loadTriage, loadHealthAndHistory, syncLatestIncident, refreshActiveTracking]);

  // Subscribe to real-time SOS, incident hazard & alert WebSocket updates with unattended command chime
  useEffect(() => {
    if (!isAuthenticated) return;
    const unsubSos = wsClient.on('assistance_request', (incoming: AssistanceRequest) => {
      if (!incoming?.id) return;
      const seenKey = `sos:${incoming.id}`;
      const isNewUnattended = !seenAlertKeysRef.current.has(seenKey) && !isSosDispatched(incoming.status);
      if (isNewUnattended) {
        seenAlertKeysRef.current.add(seenKey);
        const smsStatus = incoming.notification_delivery?.sms?.status;
        setUnackAlert({
          id: incoming.id,
          kind: 'sos',
          title: `Incoming ${incoming.urgency.toUpperCase()} SOS · ${incoming.requester_name}`,
          detail:
            incoming.condition_notes ||
            `${incoming.category} request for ${incoming.people_count} person(s) at (${incoming.latitude.toFixed(4)}, ${incoming.longitude.toFixed(4)}).`,
          targetPhone: incoming.emergency_dial_number || incoming.contact,
          deliveryStatus: smsStatus,
          receivedAt: incoming.created_at || new Date().toISOString(),
        });
        void playAlertChime();
      }
      setRequests((prev) => {
        const next = upsertSosRequest(prev, incoming);
        const pending = next.filter((r) => !isSosDispatched(r.status)).length;
        onPendingRescueCountChange?.(pending);
        return next;
      });
    });

    const unsubIncident = wsClient.on('incident_update', (data: any) => {
      const em = data?.emergency;
      if (!em) return;
      const incId = em.incident_id || em.id || data?.incident_id || 'INC-LIVE';
      const seenKey = `inc:${incId}`;
      if (em.is_true_emergency && !seenAlertKeysRef.current.has(seenKey)) {
        seenAlertKeysRef.current.add(seenKey);
        setUnackAlert({
          id: incId,
          kind: 'hazard',
          title: `Live Emergency Alert · ${String(em.emergency_type || 'hazard').toUpperCase()} (${String(em.severity || 'HIGH').toUpperCase()})`,
          detail:
            em.reasoning ||
            `Confirmed hazard near GPS (${Number(em.latitude || 12.9716).toFixed(4)}, ${Number(em.longitude || 77.5946).toFixed(4)}). Risk ${Math.round(Number(em.risk_score || 0))}/100.`,
          receivedAt: em.created_at || new Date().toISOString(),
        });
        void playAlertChime();
      }
      void loadHealthAndHistory();
      void syncLatestIncident();
    });

    const unsubAssigned = wsClient.on('responder_assigned', () => {
      void loadTriage();
    });

    const unsubAlert = wsClient.on('alert_dispatched', (incoming: AlertLogItem) => {
      if (!incoming?.id) return;
      setAlerts((prev) => upsertById(prev, incoming).slice(0, 30));
    });

    const unsubProgress = wsClient.on('incident_progress', () => {
      void refreshActiveTracking();
      void loadTriage();
      void loadHealthAndHistory();
    });

    const unsubEsc = wsClient.on('escalation_triggered', (evt: any) => {
      if (evt?.incident_id) {
        setUnackAlert({
          id: `esc:${evt.incident_id}:${evt.escalation_level || 1}`,
          kind: 'hazard',
          title: `Auto-Escalation L${evt.escalation_level || 1} · ${String(evt.emergency_type || 'Incident').toUpperCase()}`,
          detail: 'Unacknowledged alert escalated to Command Desk & fallback contact.',
          receivedAt: new Date().toISOString(),
        });
        void playAlertChime();
      }
      void refreshActiveTracking();
      void loadTriage();
    });

    return () => {
      unsubSos();
      unsubIncident();
      unsubAssigned();
      unsubAlert();
      unsubProgress();
      unsubEsc();
    };
  }, [isAuthenticated, onPendingRescueCountChange, playAlertChime, loadHealthAndHistory, loadTriage, syncLatestIncident, refreshActiveTracking]);

  // Refresh live frames & camera status while viewing CCTV tab with active workers
  useEffect(() => {
    if (!isAuthenticated || activeTab !== 'cctv') return;
    const hasRunning = cameras.some((c) => getCameraUiState(c).isRunning);
    if (!hasRunning) return;

    const timer = setInterval(() => {
      setFrameTick(Date.now());
      void loadCameras();
    }, 2500);
    return () => clearInterval(timer);
  }, [isAuthenticated, activeTab, cameras, loadCameras]);

  // Dispatch responder unit
  const handleDispatch = async (reqId: string, citizenName: string) => {
    if (!commanderSignoffs[reqId]) {
      alert('Human commander authorization checkbox required prior to emergency dispatch.');
      return;
    }
    const unit = selectedUnits[reqId] || 'ALS Trauma Ambulance Unit 01';
    const sendExt = Boolean(sendExternalOnAssign[reqId]);
    setDispatchingRequestId(reqId);
    try {
      const resp = await assignResponder({
        responder_id: `UNIT-${reqId.slice(0, 4).toUpperCase()}`,
        responder_name: unit,
        role: unit.includes('Ambulance') ? 'paramedic' : 'firefighter',
        assistance_request_id: reqId,
        notes: `Dispatched to assist ${citizenName}. Human Commander Authorized.`,
        commander_approved: true,
        send_external_alert: sendExt,
        alert_phone: externalTargetPhone.trim() || undefined,
      });

      const deliv = resp?.notification_delivery;
      if (deliv) {
        const smsStat = deliv.sms?.twilio_status || deliv.sms?.status || 'UNKNOWN';
        const voiceStat = deliv.voice_call?.twilio_status || deliv.voice_call?.status || 'UNKNOWN';
        const anyFailed = smsStat === 'FAILED' || voiceStat === 'FAILED';
        const notConf = smsStat.includes('NOT_CONFIGURED') || voiceStat.includes('NOT_CONFIGURED');
        const sidInfo = [
          deliv.sms?.sid ? `SMS SID: ${deliv.sms.sid}` : null,
          deliv.voice_call?.sid ? `Call SID: ${deliv.voice_call.sid}` : null,
        ]
          .filter(Boolean)
          .join(' · ');
        const errInfo = deliv.sms?.error_reason || deliv.voice_call?.error_reason || '';

        setDispatchBanner({
          tone: anyFailed ? 'error' : notConf ? 'warning' : 'success',
          title: `Dispatched ${unit} to ${citizenName} · SMS: ${smsStat} · Voice Call: ${voiceStat}`,
          detail: sidInfo || errInfo || undefined,
        });
      } else {
        setDispatchBanner({
          tone: 'success',
          title: `Successfully dispatched ${unit} to assist ${citizenName}.`,
        });
      }
      await loadTriage();
    } catch (err: any) {
      setDispatchBanner({
        tone: 'error',
        title: `Dispatch failed for ${citizenName}`,
        detail: err.message || String(err),
      });
    } finally {
      setDispatchingRequestId(null);
    }
  };

  // Commander-approved standalone external SMS & Voice alert dispatch
  const handleExternalAlertDispatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!externalDispatchApproved) {
      alert('Human commander authorization checkbox is required before sending external SMS/Voice alerts.');
      return;
    }
    setExternalDispatching(true);
    try {
      const incident = activeResult?.emergency;
      const summary = incident?.is_true_emergency
        ? `Confirmed ${incident.emergency_type.toUpperCase()} (${incident.severity.toUpperCase()}, risk ${Math.round(
            incident.risk_score
          )}/100)`
        : 'Commander-authorized tactical emergency alert';
      const res = await dispatchExternalAlert({
        commander_approved: true,
        target_phone: externalTargetPhone.trim() || undefined,
        summary,
        latitude: incident?.latitude,
        longitude: incident?.longitude,
        incident_id: incident?.incident_id,
      });
      const deliv = res?.delivery;
      const smsStat = deliv?.sms?.twilio_status || deliv?.sms?.status || 'UNKNOWN';
      const voiceStat = deliv?.voice_call?.twilio_status || deliv?.voice_call?.status || 'UNKNOWN';
      const anyFailed = smsStat === 'FAILED' || voiceStat === 'FAILED';
      const notConf = smsStat.includes('NOT_CONFIGURED') || voiceStat.includes('NOT_CONFIGURED');
      const sidInfo = [
        deliv?.sms?.sid ? `SMS SID: ${deliv.sms.sid}` : null,
        deliv?.voice_call?.sid ? `Call SID: ${deliv.voice_call.sid}` : null,
      ]
        .filter(Boolean)
        .join(' · ');
      const errInfo = deliv?.sms?.error_reason || deliv?.voice_call?.error_reason || '';

      setDispatchBanner({
        tone: anyFailed ? 'error' : notConf ? 'warning' : 'success',
        title: `External Alert Processed — SMS: ${smsStat} · Voice Call: ${voiceStat}`,
        detail: sidInfo || errInfo || undefined,
      });
      await loadTriage();
    } catch (err: any) {
      setDispatchBanner({
        tone: 'error',
        title: 'External alert dispatch failed',
        detail: err.message || String(err),
      });
    } finally {
      setExternalDispatching(false);
    }
  };

  // Register camera
  const handleAddCamera = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await createCamera({
        name: camName,
        stream_type: camType,
        stream_url: camUrl,
        latitude: parseFloat(camLat),
        longitude: parseFloat(camLon),
        fps: 5.0,
        frame_interval_sec: 2.0,
      });
      setShowAddCam(false);
      setCamName('');
      void loadCameras();
    } catch (err: any) {
      alert(`Camera creation failed: ${err.message}`);
    }
  };

  // 14 LangGraph Agents Canonical Definitions + log matching keys
  const agentRoster = [
    { id: 1, code: 'MONITOR', match: 'MonitoringAgent', name: 'Monitoring Agent', domain: 'Observation & Ingestion', file: 'monitoring_agent.py', desc: 'Ingests live CCTV, webcam, RTSP, and synthetic frame deques with heartbeat tracking.' },
    { id: 2, code: 'VISION', match: 'VisionAgent', name: 'Vision Detection Agent', domain: 'Computer Vision', file: 'vision_agent.py', desc: 'Ultralytics YOLOv11 + localized colorimetric flame/smoke segmentation & collision heuristics.' },
    { id: 3, code: 'VERIFY', match: 'VerificationAgent', name: 'Verification Agent', domain: 'Multi-Factor Corroboration', file: 'verification_agent.py', desc: 'Cross-corroborates candidates against environmental physics and temporal continuity to reject false alarms.' },
    { id: 4, code: 'SCENE', match: 'SceneUnderstandingAgent', name: 'Scene Understanding Agent', domain: 'Spatial Intelligence', file: 'scene_understanding_agent.py', desc: 'Computes spatial IoU vehicle overlaps, flood pooling, and counts visible pedestrians without speculating on injuries.' },
    { id: 5, code: 'SATELLITE', match: 'SatelliteAgent', name: 'Satellite Intelligence Agent', domain: 'Orbital Earth Observation', file: 'satellite_agent.py', desc: 'NASA FIRMS thermal anomalies, overpass delta tracking, centroid shift, and spread rate estimation.' },
    { id: 6, code: 'WEATHER', match: 'WeatherAgent', name: 'Weather Intelligence Agent', domain: 'Atmospheric Physics', file: 'weather_agent.py', desc: 'Queries live OpenWeatherMap / Open-Meteo meteorology and models downwind atmospheric plume dispersion cones.' },
    { id: 7, code: 'RISK', match: 'RiskAssessmentAgent', name: 'Risk Assessment Agent', domain: 'Risk Quantification', file: 'risk_agent.py', desc: 'Normalizes composite multi-factor 0–100 risk score and severity tiering (Low / Medium / High / Critical).' },
    { id: 8, code: 'PREDICT', match: 'HazardPredictionAgent', name: 'Hazard Prediction Agent', domain: 'Predictive What-If Modeling', file: 'hazard_prediction_agent.py', desc: 'Synthesizes Stable (1.05x), Moderate (1.55x, 70°), and Severe (2.45x, 90°) expansion scenarios.' },
    { id: 9, code: 'GEO', match: 'GeospatialIntelligenceAgent', name: 'Geospatial Intelligence Agent', domain: 'Network Topology', file: 'geospatial_agent.py', desc: 'Constructs concentric danger zones (Zone A/B/C) and resolves OSMnx topological street graph.' },
    { id: 10, code: 'PLAN', match: 'EmergencyPlanningAgent', name: 'Evacuation Planning Agent', domain: 'Dynamic Routing Engine', file: 'planning_agent.py', desc: 'Computes Mode A (Shortest), Mode B (Current-Risk), and Mode C (Future-Scenario-Aware) routes.' },
    { id: 11, code: 'REASSESS', match: 'DynamicReassessmentAgent', name: 'Dynamic Reassessment Agent', domain: 'Continuous Surveillance', file: 'reassessment_agent.py', desc: 'Monitors 6 operational triggers, prevents jitter with hysteresis suppression, archives route history.' },
    { id: 12, code: 'RESCUE', match: 'RescueCoordinationAgent', name: 'Rescue Coordination Agent', domain: 'Triage & Allocation', file: 'rescue_coordination_agent.py', desc: 'Prioritizes assistance requests and matches emergency resources with human commander authorization.' },
    { id: 14, code: 'EXPLAIN', match: 'ExplainableAIAgent', name: 'Explainability Agent', domain: 'Auditable Decision Trail', file: 'explainable_agent.py', desc: 'Synthesizes end-to-end transparent reasoning chains and plain-English operational narratives.' },
    { id: 13, code: 'NOTIFY', match: 'NotificationAgent', name: 'Notification Agent', domain: 'Alert Dispatch', file: 'notification_agent.py', desc: 'Deduplicated multi-channel simulated alerts plus optional Twilio SMS & Voice call dispatch.' },
  ];

  // Unauthenticated RBAC Barrier (Full-Bleed Command Desk Login Stage)
  if (!isAuthenticated) {
    const hasQueuedHazard =
      Boolean(activeResult?.emergency?.is_true_emergency) ||
      Boolean(activeResult?.emergency?.emergency_type && activeResult.emergency.emergency_type !== 'none') ||
      requests.length > 0;

    return (
      <div className="relative min-h-[calc(100vh-4rem)] flex items-center justify-center px-4 py-10 sm:py-14 overflow-hidden bg-[#040812]">
        {/* Background Aerial Operations Image + Dark Atmospheric Scrim */}
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-cover bg-center scale-[1.02]"
          style={{ backgroundImage: "url('/images/command-center-bg.jpg')" }}
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-br from-[#030712]/88 via-[#071124]/80 to-[#0B1933]/90 backdrop-blur-[2px]"
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-[radial-gradient(circle_at_top_right,rgba(56,189,248,0.16),transparent_45%),radial-gradient(circle_at_bottom_left,rgba(37,99,235,0.18),transparent_45%)] pointer-events-none"
        />

        <div className="relative z-10 max-w-4xl w-full rounded-3xl border border-white/15 shadow-[0_28px_80px_rgba(2,6,23,0.8)] overflow-hidden grid grid-cols-1 lg:grid-cols-12 bg-slate-950/60 backdrop-blur-xl">
          {/* Left Operations Briefing Panel */}
          <div className="lg:col-span-5 p-7 sm:p-9 bg-gradient-to-br from-[#070E1D]/90 via-[#0C1830]/88 to-[#112447]/92 text-white border-b lg:border-b-0 lg:border-r border-white/10 flex flex-col justify-between gap-6">
            <div className="space-y-4">
              <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-sky-500/15 border border-sky-400/30 text-[10px] font-mono font-semibold text-sky-300">
                <Radio className="w-3 h-3 animate-pulse" />
                <span>OPERATIONS COMMAND · RBAC</span>
              </div>

              <div className="space-y-1.5">
                <h2 className="text-2xl font-bold tracking-tight text-white">
                  Emergency Team Command Desk
                </h2>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Secure responder console receiving live optical hazard detections, citizen SOS triggers, responder unit assignments, and turn-by-turn scene routing.
                </p>
              </div>

              {hasQueuedHazard && (
                <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-400/40 text-rose-100 text-xs flex items-start gap-2.5">
                  <AlertTriangle className="w-4 h-4 text-rose-300 shrink-0 mt-0.5 animate-pulse" />
                  <div>
                    <p className="font-bold text-white">Active Emergency Signal Queued</p>
                    <p className="text-[11px] text-rose-200">
                      Sign in immediately to inspect the alert and dispatch rescue units.
                    </p>
                  </div>
                </div>
              )}

              <div className="space-y-2.5 pt-1 text-xs">
                <div className="flex items-start gap-2.5 p-2.5 rounded-xl bg-white/5 border border-white/10">
                  <Activity className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                  <div>
                    <p className="font-semibold text-white">Real-Time Citizen Feed Sync</p>
                    <p className="text-[11px] text-slate-300">Automatically surfaces camera fire, smoke &amp; flood events.</p>
                  </div>
                </div>
                <div className="flex items-start gap-2.5 p-2.5 rounded-xl bg-white/5 border border-white/10">
                  <Navigation className="w-4 h-4 text-sky-400 shrink-0 mt-0.5" />
                  <div>
                    <p className="font-semibold text-white">Dispatch &amp; Scene Directions</p>
                    <p className="text-[11px] text-slate-300">One-click nearest unit assignment and GPS route launch.</p>
                  </div>
                </div>
              </div>
            </div>

            <div className="pt-2 border-t border-white/10 flex items-center justify-between text-[11px] font-mono text-slate-300">
              <span>PORTAL: /command-desk</span>
              <span className="text-emerald-300 font-semibold">READY</span>
            </div>
          </div>

          {/* Right Authentication Card */}
          <div className="lg:col-span-7 p-7 sm:p-9 bg-white/95 backdrop-blur-md text-slate-900 space-y-5 flex flex-col justify-center">
            <div className="flex items-center gap-3.5">
              <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-[#0F172A] to-[#1E3A8A] border border-slate-800 flex items-center justify-center text-sky-400 shadow-md shrink-0">
                <Lock className="w-5 h-5" />
              </div>
              <div>
                <span className="text-[10px] font-mono font-bold uppercase tracking-wider text-blue-700 block">
                  Station Authorization Required
                </span>
                <h3 className="text-xl font-bold tracking-tight text-slate-900">
                  Responder Authentication
                </h3>
              </div>
            </div>

            <DecisionNotice variant="compact" isLightMode={true} />

            <form onSubmit={handleAuthSubmit} className="space-y-4">
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Station Access Key
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setTokenInput('RESPONDER-77');
                      setAuthError(null);
                    }}
                    className="text-[10px] font-mono font-semibold text-blue-700 hover:text-blue-800 bg-blue-50 hover:bg-blue-100 border border-blue-200 px-2 py-0.5 rounded-md transition-colors"
                  >
                    Fill Demo Key
                  </button>
                </div>
                <div className="relative">
                  <input
                    type={showAuthKey ? 'text' : 'password'}
                    placeholder="Enter access token (RESPONDER-77)"
                    value={tokenInput}
                    onChange={(e) => setTokenInput(e.target.value)}
                    className="w-full p-3.5 pr-11 rounded-xl bg-slate-50 border border-slate-200 text-slate-900 font-mono text-xs focus:bg-white focus:border-[#1D4ED8] focus:ring-2 focus:ring-blue-500/15 outline-none transition-all"
                    autoFocus
                  />
                  <button
                    type="button"
                    onClick={() => setShowAuthKey((prev) => !prev)}
                    aria-label={showAuthKey ? 'Hide access token' : 'Show access token'}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 p-1 rounded-md transition-colors"
                  >
                    {showAuthKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              {authError && (
                <div className="p-3 rounded-xl bg-rose-50/80 border border-rose-200 border-l-[3px] border-l-rose-600 text-rose-700 text-xs font-medium">
                  {authError}
                </div>
              )}

              <button
                type="submit"
                className="w-full py-3.5 px-4 rounded-xl bg-gradient-to-r from-[#0F172A] via-slate-800 to-[#1E3A8A] hover:from-slate-800 hover:to-[#1D4ED8] text-white font-semibold text-xs uppercase tracking-wider shadow-md transition-all duration-150 flex items-center justify-center gap-2"
              >
                <Unlock className="w-3.5 h-3.5" />
                <span>Authenticate Command Desk</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>

              <div className="flex items-center justify-between pt-1 text-[11px] text-slate-500 font-mono">
                <span>
                  Demo token: <code className="text-slate-700 bg-slate-100 px-2 py-0.5 rounded-md border border-slate-200">RESPONDER-77</code>
                </span>
                <span className="text-emerald-700 font-sans font-semibold flex items-center gap-1">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  RBAC Secured
                </span>
              </div>
            </form>
          </div>
        </div>
      </div>
    );
  }

  // Derived KPI & map overlay helpers
  const liveStreamsCount = cameras.filter((c) => getCameraUiState(c).isRunning).length;
  const pendingSosCount = requests.filter((r) => !isSosDispatched(r.status)).length;
  const activeIncidentsCount = incidents.filter((i) => i.status === 'verified').length + (activeResult?.emergency?.is_true_emergency ? 0 : 0);
  const systemHealthLabel =
    health?.status === 'healthy' ? 'Operational' : health?.status === 'degraded' ? 'Degraded' : 'Checking...';

  const sheltersList =
    activeResult?.emergency?.nearby_shelters?.length
      ? activeResult.emergency.nearby_shelters
      : resources.filter((r) => r.resource_type === 'shelter');
  const hospitalsList =
    activeResult?.emergency?.nearby_hospitals?.length
      ? activeResult.emergency.nearby_hospitals
      : resources.filter((r) => r.resource_type === 'hospital');
  const fireList =
    activeResult?.emergency?.nearby_fire_stations?.length
      ? activeResult.emergency.nearby_fire_stations
      : resources.filter((r) => r.resource_type === 'fire_station');
  const policeList =
    activeResult?.emergency?.nearby_police_stations?.length
      ? activeResult.emergency.nearby_police_stations
      : resources.filter((r) => r.resource_type === 'police_station');

  const centerLat = activeResult?.emergency?.latitude || 12.9716;
  const centerLon = activeResult?.emergency?.longitude || 77.5946;

  return (
    <div className="min-h-[calc(100vh-3.5rem)] px-4 sm:px-6 lg:px-8 py-6 max-w-[1440px] mx-auto space-y-6">
      {/* Compact Executive Command KPI Strip */}
      <div className="bg-gradient-to-r from-[#090F1D] via-[#0F172A] to-[#13203D] text-white px-5 py-3.5 rounded-2xl border border-slate-800 shadow-md flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="text-sm font-bold tracking-tight text-white">Operations Command</span>
          <span className="inline-flex items-center gap-1.5 text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-400/30 font-semibold">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
            RBAC Authorized
          </span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs font-mono tabular-nums">
          <div className="px-3 py-1.5 rounded-xl bg-white/5 border border-white/10 flex items-center justify-between gap-2">
            <span className="text-[10px] font-sans font-semibold uppercase tracking-wider text-slate-300">Incidents</span>
            <span className={`font-bold ${activeIncidentsCount > 0 ? 'text-rose-400' : 'text-white'}`}>
              {activeIncidentsCount}
            </span>
          </div>

          <button
            type="button"
            onClick={() => onChangeTab('cctv')}
            className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 flex items-center justify-between gap-2 transition-colors duration-150"
          >
            <span className="text-[10px] font-sans font-semibold uppercase tracking-wider text-slate-300">Streams</span>
            <span className={`font-bold ${liveStreamsCount > 0 ? 'text-emerald-400' : 'text-white'}`}>
              {liveStreamsCount}/{cameras.length}
            </span>
          </button>

          <button
            type="button"
            onClick={() => onChangeTab('dispatch')}
            className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 flex items-center justify-between gap-2 transition-colors duration-150"
          >
            <span className="text-[10px] font-sans font-semibold uppercase tracking-wider text-slate-300">SOS Queue</span>
            <span className={`font-bold ${pendingSosCount > 0 ? 'text-rose-400' : 'text-white'}`}>
              {pendingSosCount}
            </span>
          </button>

          <div className="px-3 py-1.5 rounded-xl bg-white/5 border border-white/10 flex items-center justify-between gap-2">
            <span className="text-[10px] font-sans font-semibold uppercase tracking-wider text-slate-300">Health</span>
            <span
              className={`font-bold ${
                health?.status === 'healthy'
                  ? 'text-emerald-400'
                  : health?.status === 'degraded'
                  ? 'text-amber-400'
                  : 'text-slate-200'
              }`}
            >
              {systemHealthLabel}
            </span>
          </div>
        </div>

        {/* Alert Audio Controls */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              const next = !soundEnabled;
              setSoundEnabled(next);
              if (next) void playAlertChime(true);
            }}
            className={`px-3 py-1.5 rounded-xl border text-xs font-semibold inline-flex items-center gap-1.5 transition-colors duration-150 ${
              soundEnabled
                ? audioBlocked
                  ? 'bg-amber-500/20 border-amber-400/40 text-amber-200'
                  : 'bg-white/10 border-white/15 text-white hover:bg-white/15'
                : 'bg-white/5 border-white/10 text-slate-400 hover:bg-white/10'
            }`}
            title={audioBlocked ? 'Click to enable browser alert chime' : 'Toggle Command Desk alert audio'}
          >
            {soundEnabled ? <Volume2 className="w-3.5 h-3.5 text-sky-400" /> : <VolumeX className="w-3.5 h-3.5 text-slate-400" />}
            <span>{!soundEnabled ? 'Sound Muted' : audioBlocked ? 'Enable Sound' : 'Alert Sound On'}</span>
          </button>

          <button
            type="button"
            onClick={() => void playAlertChime(true)}
            className="px-3 py-1.5 rounded-xl bg-white/10 hover:bg-white/15 border border-white/15 text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors duration-150"
            title="Play Command Desk alert chime test tone"
          >
            <BellRing className="w-3.5 h-3.5 text-amber-400" />
            <span>Test Sound</span>
          </button>
        </div>
      </div>

      {/* Unattended / New Hazard Alert Banner */}
      {unackAlert && (
        <div className="bg-rose-50/90 px-5 py-3.5 rounded-xl border border-rose-200 border-l-[4px] border-l-rose-600 shadow-xs flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-8 h-8 rounded-lg bg-rose-600 text-white flex items-center justify-center shrink-0 mt-0.5">
              <BellRing className="w-4 h-4 animate-pulse" />
            </div>
            <div className="space-y-0.5 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-bold text-rose-900">{unackAlert.title}</span>
                {unackAlert.deliveryStatus && (
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-white border border-rose-200 text-rose-800 font-semibold">
                    SMS {unackAlert.targetPhone ? `→ ${unackAlert.targetPhone}` : ''}: {unackAlert.deliveryStatus}
                  </span>
                )}
              </div>
              <p className="text-rose-800 leading-relaxed">{unackAlert.detail}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => onChangeTab(unackAlert.kind === 'sos' ? 'dispatch' : 'overview')}
              className="py-1.5 px-3 rounded-lg bg-white hover:bg-slate-50 text-slate-800 border border-rose-200 text-xs font-semibold transition-colors duration-150"
            >
              {unackAlert.kind === 'sos' ? 'Open Distress Triage' : 'Inspect Situation'}
            </button>
            <button
              type="button"
              onClick={() => setUnackAlert(null)}
              className="py-1.5 px-3 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold transition-colors duration-150"
            >
              Acknowledge Alert
            </button>
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* MODULE 0: OVERVIEW (Split 2-Column Layout + Auto-Zoomed Map)         */}
      {/* ==================================================================== */}
      {activeTab === 'overview' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 animate-in fade-in duration-200">
          {/* Left Column: Incident Summary, Subsystems Telemetry & Audit Trail */}
          <div className="lg:col-span-5 space-y-6">
            {/* Active Incident Briefing */}
            <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h3 className="font-bold text-slate-900 text-sm">Active Sector Situation</h3>
                  <p className="text-xs text-slate-500">Latest multi-agent threat assessment &amp; weather context</p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  {activeResult?.verification_status && (
                    <span
                      className={`text-[10px] font-mono px-2 py-0.5 rounded font-semibold uppercase border ${
                        activeResult.verification_status === 'CONFIRMED'
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                          : activeResult.verification_status === 'UNCONFIRMED'
                          ? 'bg-amber-50 text-amber-800 border-amber-200'
                          : 'bg-slate-100 text-slate-600 border-slate-200'
                      }`}
                    >
                      Verify: {activeResult.verification_status}
                    </span>
                  )}
                  <span
                    className={`text-[10px] font-mono px-2.5 py-1 rounded-full font-bold uppercase border ${
                      activeResult?.emergency?.is_true_emergency
                        ? 'bg-rose-50 text-rose-700 border-rose-200'
                        : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    }`}
                  >
                    {activeResult?.emergency?.is_true_emergency
                      ? `${activeResult.emergency.severity} Hazard`
                      : 'Sector Normal'}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3 bg-slate-50 p-3.5 rounded-xl border border-slate-200/80 font-mono text-xs tabular-nums">
                <div>
                  <span className="text-[10px] text-slate-400 block uppercase">Risk Score</span>
                  <span className="font-bold text-slate-900 text-sm">
                    {Math.round(activeResult?.emergency?.risk_score || 0)}/100
                  </span>
                </div>
                <div>
                  <span className="text-[10px] text-slate-400 block uppercase">Wind Vector</span>
                  <span className="font-bold text-blue-700 text-sm">
                    {activeResult?.weather?.wind_speed_ms?.toFixed(1) || '3.2'} m/s ·{' '}
                    {Math.round(activeResult?.weather?.wind_direction_deg || 45)}°
                  </span>
                </div>
                <div>
                  <span className="text-[10px] text-slate-400 block uppercase">FIRMS Hotspots</span>
                  <span className="font-bold text-amber-700 text-sm">
                    {activeResult?.satellite?.hotspot_count || 0}
                  </span>
                </div>
              </div>

              <p className="text-xs text-slate-600 leading-relaxed">
                {activeResult?.emergency?.reasoning ||
                  'No active threat pipeline triggered in this session yet. Use Citizen Portal to submit media/snapshot or monitor CCTV feeds.'}
              </p>

              {/* Evidence Preview & Department / Response Lifecycle Controls */}
              {activeResult?.emergency?.incident_id && (
                <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono font-bold text-slate-900 uppercase">
                        Stage: {String(incidentTracking?.response_status || activeResult.emergency.response_status || 'notified').replace(/_/g, ' ')}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200 font-semibold text-[11px]">
                        {incidentTracking?.assigned_department || activeResult.emergency.assigned_department || 'Central Command'}
                      </span>
                      {(incidentTracking?.escalation_level || 0) > 0 && (
                        <span className="px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 font-mono font-bold text-[10px]">
                          ESCALATED L{incidentTracking?.escalation_level}
                        </span>
                      )}
                    </div>
                    {incidentTracking?.acknowledged_by ? (
                      <span className="text-[11px] font-semibold text-emerald-700">
                        ✓ Ack by {incidentTracking.acknowledged_by}
                      </span>
                    ) : (
                      <span className="text-[11px] font-semibold text-amber-700">
                        Pending Acknowledgement
                      </span>
                    )}
                  </div>

                  {(incidentTracking?.evidence_url || activeResult.emergency.evidence_url) && (
                    <div className="flex items-center gap-3 bg-white p-2 rounded-lg border border-slate-200">
                      <img
                        src={incidentTracking?.evidence_url || activeResult.emergency.evidence_url || ''}
                        alt="Incident Visual Evidence"
                        className="w-20 h-14 object-cover rounded border border-slate-200 shrink-0"
                      />
                      <div className="text-[11px] text-slate-600 min-w-0">
                        <div className="font-semibold text-slate-900">Captured Visual Evidence</div>
                        <div className="font-mono truncate">
                          {incidentTracking?.created_at
                            ? new Date(incidentTracking.created_at).toLocaleString()
                            : 'Live Timestamp'}
                        </div>
                      </div>
                    </div>
                  )}

                  {incidentTracking?.channel_summary && Object.keys(incidentTracking.channel_summary).length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
                      {(['sms', 'whatsapp', 'voice_call'] as const).map((ch) => {
                        const val = incidentTracking.channel_summary[ch] || 'NOT_CONFIGURED';
                        return (
                          <span
                            key={ch}
                            className={`px-2 py-0.5 rounded border font-semibold ${
                              val === 'SENT'
                                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                : val === 'SIMULATED'
                                ? 'bg-blue-50 text-blue-700 border-blue-200'
                                : val === 'FAILED'
                                ? 'bg-rose-50 text-rose-700 border-rose-200'
                                : 'bg-amber-50 text-amber-800 border-amber-200'
                            }`}
                          >
                            {ch.toUpperCase()}: {val}
                          </span>
                        );
                      })}
                    </div>
                  )}

                  <div className="flex flex-wrap items-center gap-1.5">
                    <input
                      type="text"
                      placeholder="Progress note (optional, e.g. Engine 04 departing)..."
                      value={responseNote}
                      onChange={(e) => setResponseNote(e.target.value)}
                      className="flex-1 min-w-[180px] p-2 rounded-lg bg-white border border-slate-200 text-xs text-slate-900 outline-none focus:border-blue-500"
                    />
                    <button
                      type="button"
                      disabled={!!incidentActionBusy}
                      onClick={async () => {
                        const incId = activeResult.emergency.incident_id;
                        setIncidentActionBusy('ack');
                        try {
                          await acknowledgeIncident(incId, {
                            responder_name: 'Command Desk Duty Officer',
                            notes: responseNote || undefined,
                          });
                          setResponseNote('');
                          await refreshActiveTracking();
                          await loadHealthAndHistory();
                        } finally {
                          setIncidentActionBusy(null);
                        }
                      }}
                      className="py-1.5 px-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-[11px] disabled:opacity-50"
                    >
                      Acknowledge
                    </button>
                    {(['en_route', 'on_scene', 'resolved'] as const).map((st) => (
                      <button
                        key={st}
                        type="button"
                        disabled={!!incidentActionBusy}
                        onClick={async () => {
                          const incId = activeResult.emergency.incident_id;
                          setIncidentActionBusy(st);
                          try {
                            await updateIncidentResponseStatus(incId, {
                              response_status: st,
                              notes: responseNote || undefined,
                              updated_by: 'Command Desk',
                            });
                            setResponseNote('');
                            await refreshActiveTracking();
                            await loadHealthAndHistory();
                            await loadTriage();
                          } finally {
                            setIncidentActionBusy(null);
                          }
                        }}
                        className={`py-1.5 px-2.5 rounded-lg font-semibold text-[11px] border disabled:opacity-50 ${
                          st === 'resolved'
                            ? 'bg-slate-900 hover:bg-slate-800 text-white border-slate-900'
                            : 'bg-white hover:bg-slate-100 text-slate-800 border-slate-300'
                        }`}
                      >
                        {st === 'en_route' ? 'En Route' : st === 'on_scene' ? 'On Scene' : 'Resolve'}
                      </button>
                    ))}
                    <button
                      type="button"
                      disabled={!!incidentActionBusy}
                      onClick={async () => {
                        const incId = activeResult.emergency.incident_id;
                        setIncidentActionBusy('escalate');
                        try {
                          await escalateIncident(incId, {
                            reason: responseNote || 'Manual command escalation triggered.',
                            escalated_by: 'Command Desk',
                          });
                          await refreshActiveTracking();
                          await loadTriage();
                        } finally {
                          setIncidentActionBusy(null);
                        }
                      }}
                      className="py-1.5 px-2.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 font-semibold text-[11px] disabled:opacity-50"
                    >
                      Escalate
                    </button>
                  </div>
                </div>
              )}

              {/* Communication Mode & Channel Readiness Bar */}
              {commConfig && (
                <div className="p-3 rounded-xl bg-white border border-slate-200/90 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <div className="flex flex-wrap items-center gap-2 font-mono">
                    <span className="font-bold text-slate-700">COMMS:</span>
                    <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-800">
                      SMS/Voice: {commConfig.sms_configured ? 'LIVE READY' : 'CREDS NEEDED'}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-800">
                      WhatsApp: {commConfig.whatsapp_configured ? commConfig.whatsapp_provider : 'CREDS NEEDED'}
                    </span>
                  </div>
                  <button
                    type="button"
                    disabled={commModeBusy}
                    onClick={async () => {
                      setCommModeBusy(true);
                      try {
                        const nextMode = commConfig.communication_mode === 'simulation' ? 'auto' : 'simulation';
                        await setAlertCommunicationMode(nextMode);
                        await loadHealthAndHistory();
                      } finally {
                        setCommModeBusy(false);
                      }
                    }}
                    className={`px-2.5 py-1 rounded-lg font-mono font-semibold border transition-colors ${
                      commConfig.communication_mode === 'simulation'
                        ? 'bg-amber-50 text-amber-800 border-amber-300'
                        : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    }`}
                  >
                    {commConfig.communication_mode === 'simulation' ? 'Mode: SIMULATION (Safe Test)' : 'Mode: LIVE AUTO'}
                  </button>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2 pt-1">
                {activeResult?.emergency?.is_true_emergency && (
                  <a
                    href={`https://www.google.com/maps/dir/?api=1&destination=${activeResult.emergency.latitude},${activeResult.emergency.longitude}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="py-2 px-3 rounded-xl bg-[#1D4ED8] hover:bg-blue-800 text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm"
                  >
                    <Navigation className="w-3.5 h-3.5" />
                    <span>Navigate to Scene (Go Help)</span>
                    <ExternalLink className="w-3 h-3 opacity-80" />
                  </a>
                )}
                <button
                  type="button"
                  onClick={() => onChangeTab('dispatch')}
                  className="py-2 px-3 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm"
                >
                  <LifeBuoy className="w-3.5 h-3.5" />
                  <span>Open Distress Triage ({pendingSosCount})</span>
                </button>
                <button
                  type="button"
                  onClick={() => onChangeTab('agents')}
                  className="py-2 px-3 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold border border-slate-200 flex items-center gap-1.5"
                >
                  <Cpu className="w-3.5 h-3.5" />
                  <span>Inspect 14 Agents</span>
                </button>
              </div>
            </div>

            {/* Subsystem Health Cards */}
            <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="font-bold text-slate-900 text-sm flex items-center gap-2">
                    <Activity className="w-4 h-4 text-blue-600" />
                    <span>Subsystem Health Telemetry</span>
                  </h3>
                  <p className="text-xs text-slate-500">Live status probes across backend services</p>
                </div>
                <button
                  type="button"
                  onClick={() => void loadHealthAndHistory()}
                  className="py-1.5 px-3 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium text-xs border border-slate-200"
                >
                  Refresh
                </button>
              </div>

              {health?.subsystems ? (
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
                  {Object.entries(health.subsystems).map(([key, item]: [string, any]) => (
                    <div
                      key={key}
                      className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-1"
                      title={item.detail || item.label}
                    >
                      <span className="text-slate-500 text-[11px] capitalize block truncate">
                        {key.replace(/_/g, ' ')}
                      </span>
                      <span className="font-semibold text-slate-900 text-[11px] font-mono block truncate">
                        {item.label || item.status}
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-4 text-center text-xs text-slate-500">
                  Connecting to backend subsystem telemetry...
                </div>
              )}
            </div>

            {/* Recent Incidents Audit Trail */}
            <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm space-y-3">
              <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Clock className="w-4 h-4 text-slate-500" />
                <span>Recent Incidents Audit Trail</span>
              </h4>

              {incidents.length > 0 ? (
                <div className="space-y-2">
                  {incidents.slice(0, 5).map((inc: any, idx: number) => (
                    <div
                      key={inc.id || idx}
                      className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 flex items-center justify-between gap-3 text-xs font-mono"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <span
                          className={`w-2 h-2 rounded-full shrink-0 ${
                            inc.status === 'verified' ? 'bg-rose-500' : 'bg-slate-400'
                          }`}
                        />
                        <span className="font-bold text-slate-900 uppercase truncate">{inc.emergency_type}</span>
                        <span className="text-slate-400">·</span>
                        <span className="text-slate-500 text-[11px] tabular-nums truncate">
                          {Number(inc.latitude).toFixed(4)}, {Number(inc.longitude).toFixed(4)}
                        </span>
                      </div>
                      <div className="flex items-center gap-2.5 shrink-0">
                        <span className="text-amber-700 font-bold">Risk {Math.round(inc.risk_score || 0)}</span>
                        {inc.status === 'verified' && (
                          <a
                            href={`https://www.google.com/maps/dir/?api=1&destination=${inc.latitude},${inc.longitude}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="px-2 py-0.5 rounded bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 text-[10px] font-semibold inline-flex items-center gap-1"
                          >
                            <Navigation className="w-2.5 h-2.5" />
                            <span>Go Help</span>
                          </a>
                        )}
                        <span className="text-[10px] text-slate-500">
                          {inc.created_at ? new Date(inc.created_at).toLocaleTimeString() : 'Recent'}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-5 text-center text-xs text-slate-500">
                  Zero archived incidents in recent timeline.
                </div>
              )}
            </div>
          </div>

          {/* Right Column: Auto-Zoomed Interactive Tactical Map */}
          <div className="lg:col-span-7">
            <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-bold text-slate-900 text-sm">Sector Tactical Map &amp; Civil Facilities</h3>
                  <p className="text-xs text-slate-500">
                    Incident zones, downwind plume, 3-mode routes, shelters, hospitals, fire &amp; police units
                  </p>
                </div>
                <span className="text-[11px] font-mono px-2.5 py-1 rounded-full bg-blue-50 text-blue-700 border border-blue-200 font-semibold">
                  Auto-Fit Active
                </span>
              </div>

              <IncidentMap
                userLocation={{
                  latitude: centerLat,
                  longitude: centerLon,
                  source: 'Command Sector Origin',
                }}
                incidentLocation={
                  activeResult?.emergency?.is_true_emergency &&
                  activeResult.emergency.emergency_type &&
                  activeResult.emergency.emergency_type !== 'none'
                    ? {
                        latitude: activeResult.emergency.latitude,
                        longitude: activeResult.emergency.longitude,
                        type: activeResult.emergency.emergency_type,
                        severity: activeResult.emergency.severity,
                        risk_score: activeResult.emergency.risk_score,
                        incident_id: activeResult.emergency.incident_id,
                        is_true_emergency: activeResult.emergency.is_true_emergency,
                        verification_status:
                          activeResult.verification_status || activeResult.emergency.verification_status,
                      }
                    : undefined
                }
                dangerZones={activeResult?.emergency?.is_true_emergency ? activeResult?.danger_zones : undefined}
                routes={activeResult?.routes}
                activeRouteId={activeResult?.primary_route?.id}
                shelters={sheltersList}
                hospitals={hospitalsList}
                fireStations={fireList}
                policeStations={policeList}
                scenarios={activeResult?.scenarios}
                satelliteContext={activeResult?.satellite}
                autoFitRoute={true}
                fitTrigger={`overview-${activeResult?.emergency?.incident_id || 'sector'}-${resources.length}`}
                height="620px"
                isLightMode={true}
              />
            </div>
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* MODULE 1: LIVE CCTV & VERIFICATION DECK                              */}
      {/* ==================================================================== */}
      {activeTab === 'cctv' && (
        <div className="space-y-6 animate-in fade-in duration-200">
          <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm flex flex-wrap items-center justify-between gap-4">
            <div>
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Camera className="w-4 h-4 text-blue-600" />
                <span>Surveillance Streams ({cameras.length})</span>
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Bounded ring buffer (maxlen=2) frame ingestion with automatic reconnect · {liveStreamsCount} active
              </p>
            </div>

            <button
              type="button"
              onClick={() => setShowAddCam(!showAddCam)}
              className="py-2 px-3.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm transition-colors"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Register Camera Stream</span>
            </button>
          </div>

          {/* Camera Registration Drawer */}
          {showAddCam && (
            <form
              onSubmit={handleAddCamera}
              className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm space-y-4"
            >
              <div className="text-xs font-bold text-slate-900 uppercase tracking-wider">Register Ingestion Stream</div>
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
                <div>
                  <label className="block text-slate-600 mb-1 font-medium">Stream Name</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. CCTV MG Road 04"
                    value={camName}
                    onChange={(e) => setCamName(e.target.value)}
                    className="w-full p-2.5 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 font-mono text-xs focus:bg-white focus:border-blue-500 outline-none"
                  />
                </div>
                <div>
                  <label className="block text-slate-600 mb-1 font-medium">Source Type</label>
                  <select
                    value={camType}
                    onChange={(e: any) => setCamType(e.target.value)}
                    className="w-full p-2.5 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 font-mono text-xs focus:bg-white focus:border-blue-500 outline-none"
                  >
                    <option value="synthetic">Synthetic / Simulated</option>
                    <option value="webcam">Hardware Webcam (0)</option>
                    <option value="rtsp">RTSP IP Stream</option>
                    <option value="file">Video File (.mp4)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-600 mb-1 font-medium">Stream URI</label>
                  <input
                    type="text"
                    value={camUrl}
                    onChange={(e) => setCamUrl(e.target.value)}
                    className="w-full p-2.5 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 font-mono text-xs focus:bg-white focus:border-blue-500 outline-none"
                  />
                </div>
                <div>
                  <label className="block text-slate-600 mb-1 font-medium">Location (Lat, Lon)</label>
                  <div className="flex gap-1.5">
                    <input
                      type="text"
                      value={camLat}
                      onChange={(e) => setCamLat(e.target.value)}
                      className="w-1/2 p-2.5 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 font-mono text-xs focus:bg-white focus:border-blue-500 outline-none"
                    />
                    <input
                      type="text"
                      value={camLon}
                      onChange={(e) => setCamLon(e.target.value)}
                      className="w-1/2 p-2.5 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 font-mono text-xs focus:bg-white focus:border-blue-500 outline-none"
                    />
                  </div>
                </div>
              </div>
              <button
                type="submit"
                className="py-2.5 px-4 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
              >
                Register &amp; Initialize Camera Worker
              </button>
            </form>
          )}

          {/* Cameras Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5 items-start">
            {cameras.map((cam) => {
              const ui = getCameraUiState(cam);
              const busy = cameraActionId === cam.id;
              return (
                <div key={cam.id} className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm space-y-3.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-start gap-2 min-w-0">
                      <span className={`w-2.5 h-2.5 rounded-full shrink-0 mt-1 ${ui.dotClass}`} />
                      <span className="font-bold text-slate-900 text-xs font-mono leading-snug break-words">
                        {cam.name}
                      </span>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200 uppercase font-semibold">
                        {cam.stream_type}
                      </span>
                      <span className={`text-[10px] font-mono px-2 py-0.5 rounded border font-bold uppercase ${ui.badgeClass}`}>
                        {ui.label}
                      </span>
                    </div>
                  </div>

                  {/* Structured Stream Metadata */}
                  <div className="grid grid-cols-3 gap-2 p-3 rounded-xl bg-slate-50 border border-slate-200/80 font-mono text-[11px] tabular-nums">
                    <div>
                      <span className="text-[10px] text-slate-400 block">Coordinates</span>
                      <span className="text-slate-800 font-semibold">
                        {Number(cam.latitude).toFixed(4)}, {Number(cam.longitude).toFixed(4)}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-400 block">Sampling</span>
                      <span className="text-slate-800 font-semibold">
                        {cam.fps} FPS · {cam.frame_interval_sec}s
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-400 block">Last Frame</span>
                      <span className="text-slate-800 font-semibold">
                        {cam.last_heartbeat ? new Date(cam.last_heartbeat).toLocaleTimeString() : 'Standby'}
                      </span>
                    </div>
                  </div>

                  {cam.error_message && ui.label === 'ERROR' && (
                    <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-[11px] font-mono text-rose-800">
                      {cam.error_message}
                    </div>
                  )}

                  {/* Viewport only expands when worker is running; clean standby otherwise */}
                  {ui.isRunning ? (
                    <div className="relative rounded-xl overflow-hidden border border-slate-200 bg-slate-900 aspect-video flex items-center justify-center">
                      <img
                        src={`/api/cameras/${cam.id}/frame?t=${frameTick}`}
                        alt={cam.name}
                        className="w-full h-full object-cover"
                        onError={(e) => {
                          e.currentTarget.style.display = 'none';
                        }}
                      />
                      <span className="absolute bottom-2 left-2 px-2.5 py-0.5 rounded bg-black/75 font-mono text-[10px] text-white">
                        {ui.label === 'CONNECTING'
                          ? 'Initializing worker...'
                          : `Live · ${cam.fps} FPS · People: ${cam.person_count ?? 0}`}
                      </span>
                      {cam.hazard_cues && cam.hazard_cues.length > 0 && (
                        <span className="absolute top-2 right-2 px-2 py-0.5 rounded bg-rose-600 text-white font-mono text-[10px] font-bold uppercase animate-pulse">
                          {cam.hazard_cues.join(', ')}
                        </span>
                      )}
                    </div>
                  ) : (
                    <div className="py-3 px-3.5 rounded-xl bg-slate-50 border border-dashed border-slate-300 flex items-center justify-between text-xs text-slate-500">
                      <span className="flex items-center gap-2">
                        <Camera className="w-4 h-4 text-slate-400" />
                        <span>Standby — press Start to open live stream</span>
                      </span>
                    </div>
                  )}

                  {/* Clear Stream Controls */}
                  <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100 text-xs">
                    {ui.isRunning ? (
                      <button
                        type="button"
                        disabled={busy || loadingCameras}
                        onClick={async () => {
                          setCameraActionId(cam.id);
                          try {
                            await stopCamera(cam.id);
                            await loadCameras();
                          } finally {
                            setCameraActionId(null);
                          }
                        }}
                        className="py-1.5 px-3 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 font-semibold flex items-center gap-1.5 disabled:opacity-50"
                      >
                        <Square className="w-3 h-3" />
                        <span>Stop</span>
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={busy || loadingCameras}
                        onClick={async () => {
                          setCameraActionId(cam.id);
                          try {
                            await startCamera(cam.id);
                            setFrameTick(Date.now());
                            await loadCameras();
                          } finally {
                            setCameraActionId(null);
                          }
                        }}
                        className="py-1.5 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-semibold flex items-center gap-1.5 disabled:opacity-50 shadow-sm"
                      >
                        <Play className="w-3 h-3" />
                        <span>Start</span>
                      </button>
                    )}

                    <button
                      type="button"
                      disabled={busy || loadingCameras}
                      onClick={async () => {
                        setCameraActionId(cam.id);
                        try {
                          await restartCamera(cam.id);
                          setFrameTick(Date.now());
                          await loadCameras();
                        } finally {
                          setCameraActionId(null);
                        }
                      }}
                      className="py-1.5 px-3 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-200 font-semibold flex items-center gap-1.5 disabled:opacity-50"
                    >
                      <RotateCw className={`w-3 h-3 ${busy ? 'animate-spin' : ''}`} />
                      <span>Restart</span>
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Multi-Factor Verification Audit Cards (Agent 3) */}
          <div className="bg-white p-6 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                <span>Automated Multi-Factor Verification Audit (Agent 3)</span>
              </h4>
              {activeResult?.emergency && (
                <span className="text-xs font-mono px-2.5 py-1 rounded-full bg-slate-100 border border-slate-200 text-slate-700">
                  Latest Confidence: {Math.round((activeResult.emergency.confidence || 0) * 100)}%
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs items-stretch">
              <div className="h-full p-4 rounded-xl bg-white border border-slate-200/90 border-l-[3px] border-l-emerald-600 space-y-2">
                <div className="flex justify-between items-center">
                  <span className="font-mono font-semibold text-slate-900">CONFIRMED</span>
                  <span className="text-[10px] font-mono bg-emerald-50 text-emerald-700 border border-emerald-200 px-2 py-0.5 rounded font-semibold">
                    Active Trigger
                  </span>
                </div>
                <p className="text-slate-600 leading-relaxed">
                  Flame and smoke visual detections confirmed directly or corroborated with weather dispersion vectors and FIRMS hotspots.
                </p>
              </div>

              <div className="h-full p-4 rounded-xl bg-white border border-slate-200/90 border-l-[3px] border-l-amber-500 space-y-2">
                <div className="flex justify-between items-center">
                  <span className="font-mono font-semibold text-slate-900">UNCONFIRMED</span>
                  <span className="text-[10px] font-mono bg-amber-50 text-amber-800 border border-amber-200 px-2 py-0.5 rounded font-semibold">
                    Corroborating
                  </span>
                </div>
                <p className="text-slate-600 leading-relaxed">
                  Vehicle collision candidates require spatial IoU overlap above 0.35 or secondary cue confirmation prior to escalation.
                </p>
              </div>

              <div className="h-full p-4 rounded-xl bg-white border border-slate-200/90 border-l-[3px] border-l-rose-600 space-y-2">
                <div className="flex justify-between items-center">
                  <span className="font-mono font-semibold text-slate-900">REJECTED</span>
                  <span className="text-[10px] font-mono bg-rose-50 text-rose-700 border border-rose-200 px-2 py-0.5 rounded font-semibold">
                    Suppressed
                  </span>
                </div>
                <p className="text-slate-600 leading-relaxed">
                  Benign indoor scenes, ordinary vehicles, and flat reflective surfaces rejected to prevent false-alarm alert storms.
                </p>
              </div>
            </div>

            {activeResult?.emergency?.reasoning && (
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700">
                <span className="font-bold text-slate-900">Latest Verification Decision: </span>
                {activeResult.emergency.reasoning}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* MODULE 2: SCENARIOS, WEATHER & SATELLITE MATRIX                      */}
      {/* ==================================================================== */}
      {activeTab === 'matrix' && (
        <div className="space-y-6 animate-in fade-in duration-200">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            {/* 1. Scene Understanding Metrics (Agent 4) */}
            <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wider flex items-center gap-2">
                  <Eye className="w-4 h-4 text-blue-600" />
                  <span>Scene Understanding (Agent 4)</span>
                </h4>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200 font-semibold">
                  Preliminary Cues
                </span>
              </div>

              <div className="space-y-2 text-xs font-mono">
                <div className="flex justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-slate-600">Visible Pedestrians:</span>
                  <span className="font-bold text-slate-900">
                    {activeResult?.scene_analysis?.people_detected_count ?? 0}
                  </span>
                </div>
                <div className="flex justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-slate-600">Vehicles Detected:</span>
                  <span className="font-bold text-slate-900">
                    {activeResult?.scene_analysis?.vehicles_detected_count ?? 0}
                  </span>
                </div>
                <div className="flex justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-slate-600">Collision Overlap:</span>
                  <span className="font-bold text-amber-700">
                    {activeResult?.scene_analysis?.multivehicle_collision_detected ? 'POSITIVE' : 'NEGATIVE'}
                  </span>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-[11px] text-slate-600 leading-relaxed">
                <span className="font-bold text-slate-800">Civilian Welfare Notice:</span> Detected people are logged strictly as preliminary welfare cues; no medical diagnoses are inferred.
              </div>
            </div>

            {/* 2. NASA FIRMS Satellite Orbital Intelligence (Agent 5) */}
            <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wider flex items-center gap-2">
                  <Satellite className="w-4 h-4 text-purple-600" />
                  <span>NASA FIRMS Satellite (Agent 5)</span>
                </h4>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-purple-50 text-purple-700 border border-purple-200 font-semibold">
                  {activeResult?.satellite?.available ? 'Connected' : 'Periodic Orbit'}
                </span>
              </div>

              <div className="space-y-2 text-xs font-mono">
                <div className="flex justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-slate-600">Data Source:</span>
                  <span className="font-bold text-slate-900">
                    {activeResult?.satellite?.data_source || 'NASA FIRMS VIIRS'}
                  </span>
                </div>
                <div className="flex justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-slate-600">Active Hotspots:</span>
                  <span className="font-bold text-rose-600">
                    {activeResult?.satellite?.hotspot_count ?? 0}
                  </span>
                </div>
                <div className="flex justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-slate-600">Spread Velocity:</span>
                  <span className="font-bold text-slate-900">
                    {activeResult?.satellite?.spread_analysis?.spread_rate_m_min?.toFixed(1) || '0.0'} m/min
                  </span>
                </div>
                <div className="flex justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-slate-600">Last Query:</span>
                  <span className="font-semibold text-slate-700">
                    {activeResult?.satellite?.query_timestamp
                      ? new Date(activeResult.satellite.query_timestamp).toLocaleTimeString()
                      : 'Standby (~12h pass)'}
                  </span>
                </div>
              </div>
            </div>

            {/* 3. OpenWeatherMap / Open-Meteo Wind & Plume (Agent 6) */}
            <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wider flex items-center gap-2">
                  <Wind className="w-4 h-4 text-sky-600" />
                  <span>Wind &amp; Plume Telemetry (Agent 6)</span>
                </h4>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-sky-50 text-sky-700 border border-sky-200 font-semibold">
                  {activeResult?.weather?.source || 'OpenWeather / Open-Meteo'}
                </span>
              </div>

              <div className="space-y-2 text-xs font-mono">
                <div className="flex justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-slate-600">Wind Velocity:</span>
                  <span className="font-bold text-slate-900">
                    {activeResult?.weather?.wind_speed_ms?.toFixed(1) || '3.2'} m/s
                  </span>
                </div>
                <div className="flex justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-slate-600">Wind Heading:</span>
                  <span className="font-bold text-slate-900">
                    {Math.round(activeResult?.weather?.wind_direction_deg || 45)}°
                  </span>
                </div>
                <div className="flex justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-slate-600">Ambient Temp:</span>
                  <span className="font-bold text-slate-900">
                    {activeResult?.weather?.temperature_c?.toFixed(1) || '24.5'}°C
                  </span>
                </div>
                <div className="flex justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-slate-600">Plume Bearing:</span>
                  <span className="font-bold text-blue-700">
                    {Math.round(activeResult?.danger_zones?.downwind_bearing_deg ?? (((activeResult?.weather?.wind_direction_deg || 45) + 180) % 360))}° Downwind
                  </span>
                </div>
              </div>
            </div>
          </div>

          {/* Side-by-Side What-If Scenario Matrix (Agent 8) */}
          <div className="bg-white p-6 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
            <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Sliders className="w-4 h-4 text-blue-600" />
              <span>What-If Predictive Scenario Projection Matrix (Agent 8)</span>
            </h4>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-5 items-stretch">
              {/* Stable */}
              <div className="h-full p-5 rounded-xl bg-white border border-slate-200/90 border-l-[3px] border-l-[#1D4ED8] flex flex-col justify-between gap-3">
                <div className="flex justify-between items-center">
                  <span className="font-mono text-[11px] font-semibold text-slate-900 uppercase tracking-wider">1. Stable</span>
                  <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-800 border border-slate-200 font-semibold tabular-nums">
                    {activeResult?.scenarios?.stable?.growth_multiplier ?? 1.05}x
                  </span>
                </div>
                <div className="space-y-1.5 font-mono text-xs text-slate-700 bg-slate-50/80 p-3 rounded-lg border border-slate-200/80 tabular-nums">
                  <div className="flex justify-between">
                    <span className="text-slate-500 font-sans">Projected Radius</span>
                    <b className="text-slate-900">
                      {Math.round(
                        activeResult?.scenarios?.stable?.projected_radius_m ??
                          (activeResult?.danger_zones?.immediate_danger_radius_m || 150) * 1.05
                      )}
                      m
                    </b>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500 font-sans">Spread Rate</span>
                    <b className="text-slate-900">{(activeResult?.scenarios?.stable?.estimated_spread_rate_m_min ?? 0.5).toFixed(1)} m/min</b>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500 font-sans">Confidence Margin</span>
                    <b className="text-slate-900">±{activeResult?.scenarios?.stable?.uncertainty_metrics?.radius_margin_m ?? 15}m</b>
                  </div>
                </div>
                <p className="text-xs text-slate-600">
                  Steady ambient wind and effective perimeter containment.
                </p>
              </div>

              {/* Moderate */}
              <div className="h-full p-5 rounded-xl bg-white border border-slate-200/90 border-l-[3px] border-l-amber-500 flex flex-col justify-between gap-3">
                <div className="flex justify-between items-center">
                  <span className="font-mono text-[11px] font-semibold text-slate-900 uppercase tracking-wider">2. Moderate</span>
                  <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 font-semibold tabular-nums">
                    {activeResult?.scenarios?.moderate?.growth_multiplier ?? 1.55}x
                  </span>
                </div>
                <div className="space-y-1.5 font-mono text-xs text-slate-700 bg-slate-50/80 p-3 rounded-lg border border-slate-200/80 tabular-nums">
                  <div className="flex justify-between">
                    <span className="text-slate-500 font-sans">Projected Radius</span>
                    <b className="text-slate-900">
                      {Math.round(
                        activeResult?.scenarios?.moderate?.projected_radius_m ??
                          (activeResult?.danger_zones?.immediate_danger_radius_m || 150) * 1.55
                      )}
                      m
                    </b>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500 font-sans">Spread Rate</span>
                    <b className="text-slate-900">{(activeResult?.scenarios?.moderate?.estimated_spread_rate_m_min ?? 2.5).toFixed(1)} m/min</b>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500 font-sans">Confidence Margin</span>
                    <b className="text-slate-900">±{activeResult?.scenarios?.moderate?.uncertainty_metrics?.radius_margin_m ?? 35}m</b>
                  </div>
                </div>
                <p className="text-xs text-slate-600">
                  Accounts for 70° downwind corridor driven by surface gusts.
                </p>
              </div>

              {/* Severe */}
              <div className="h-full p-5 rounded-xl bg-white border border-slate-200/90 border-l-[3px] border-l-rose-600 flex flex-col justify-between gap-3">
                <div className="flex justify-between items-center">
                  <span className="font-mono text-[11px] font-semibold text-slate-900 uppercase tracking-wider">3. Severe</span>
                  <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 font-semibold tabular-nums">
                    {activeResult?.scenarios?.severe?.growth_multiplier ?? 2.45}x
                  </span>
                </div>
                <div className="space-y-1.5 font-mono text-xs text-slate-700 bg-slate-50/80 p-3 rounded-lg border border-slate-200/80 tabular-nums">
                  <div className="flex justify-between">
                    <span className="text-slate-500 font-sans">Projected Radius</span>
                    <b className="text-slate-900">
                      {Math.round(
                        activeResult?.scenarios?.severe?.projected_radius_m ??
                          (activeResult?.danger_zones?.immediate_danger_radius_m || 150) * 2.45
                      )}
                      m
                    </b>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500 font-sans">Spread Rate</span>
                    <b className="text-slate-900">{(activeResult?.scenarios?.severe?.estimated_spread_rate_m_min ?? 6.0).toFixed(1)} m/min</b>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500 font-sans">Confidence Margin</span>
                    <b className="text-slate-900">±{activeResult?.scenarios?.severe?.uncertainty_metrics?.radius_margin_m ?? 60}m</b>
                  </div>
                </div>
                <p className="text-xs text-slate-600">
                  Worst-case wind surge escalation (90° cone) with spotting risk.
                </p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* MODULE 3: DYNAMIC REASSESSMENT & ROUTE AUDIT                         */}
      {/* ==================================================================== */}
      {activeTab === 'reassessment' && (
        <div className="space-y-6 animate-in fade-in duration-200">
          <div className="bg-white p-6 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <History className="w-4 h-4 text-amber-600" />
                  <span>Dynamic Reassessment Engine &amp; Operational Triggers (Agent 11)</span>
                </h4>
                <p className="text-xs text-slate-500 mt-0.5">
                  Continuous watch across 6 operational triggers with anti-jitter hysteresis suppression
                </p>
              </div>
              <span className="text-[11px] font-mono px-3 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                Guard: Hysteresis Active
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 font-mono text-xs">
              {[
                { idx: 1, title: 'Displacement ≥ 150m' },
                { idx: 2, title: 'Wind Shift ≥ 30°' },
                { idx: 3, title: 'Safety Score < 60%' },
                { idx: 4, title: 'Satellite Growth ≥ 20%' },
                { idx: 5, title: 'Road Blockage' },
                { idx: 6, title: 'Shelter Unsuitable' },
              ].map((t) => (
                <div key={t.idx} className="p-3 rounded-xl bg-slate-50 border border-slate-200/80">
                  <span className="text-[10px] text-slate-400 block">Trigger {t.idx}</span>
                  <span className="text-slate-900 font-bold">{t.title}</span>
                </div>
              ))}
            </div>

            {/* Active Reassessment Rationale & Hysteresis Summary */}
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-slate-900">
                  Why Current Corridor Was {activeResult?.needs_reassessment ? 'Re-Evaluated' : 'Retained'}
                </span>
                <span
                  className={`text-[10px] font-mono px-2.5 py-0.5 rounded-full font-semibold border ${
                    activeResult?.needs_reassessment
                      ? 'bg-amber-50 text-amber-800 border-amber-200'
                      : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  }`}
                >
                  {activeResult?.needs_reassessment ? 'REASSESSMENT ACTIVE' : 'CORRIDOR STABLE'}
                </span>
              </div>

              <p className="text-slate-700 leading-relaxed">
                {activeResult?.reassessment_summary ||
                  (activeResult?.primary_route
                    ? `Active route to ${activeResult.primary_route.destination_name || 'Safe Shelter'} (${(
                        (activeResult.primary_route.distance_m || 0) / 1000
                      ).toFixed(2)} km, safety ${Math.round(
                        activeResult.primary_route.safety_score ?? 100
                      )}%) passed all 6 operational threshold checks without needing mid-route diversion.`
                    : 'Awaiting an active incident or route calculation. Trigger thresholds: citizen movement >= 150m, wind vector shift >= 30°, route safety drop < 60%, or >= 20% satellite perimeter expansion.')}
              </p>

              {activeResult?.reassessment_triggers && activeResult.reassessment_triggers.length > 0 && (
                <ul className="space-y-1 pt-1 text-slate-700 list-disc list-inside">
                  {activeResult.reassessment_triggers.map((trig, i) => (
                    <li key={i} className="font-mono text-[11px]">
                      {trig}
                    </li>
                  ))}
                </ul>
              )}

              {activeResult?.suppressed_jitter && activeResult.suppressed_jitter.length > 0 && (
                <div className="pt-1 text-[11px] font-mono text-emerald-700">
                  Hysteresis notes: {activeResult.suppressed_jitter.join(' · ')}
                </div>
              )}
            </div>
          </div>

          {/* Chronological Route Recalculation Timeline */}
          <div className="bg-white p-6 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
            <h4 className="text-sm font-bold text-slate-900">
              Chronological Route Recalculation Timeline &amp; Before/After Diffs
            </h4>

            {activeResult?.route_history && activeResult.route_history.length > 0 ? (
              <div className="space-y-3">
                {activeResult.route_history.map((hist, idx) => {
                  const prevDistKm = (hist.route_summary?.distance_m || 0) / 1000;
                  const currDistKm = (activeResult.primary_route?.distance_m || 0) / 1000;
                  const distDelta = currDistKm && prevDistKm ? currDistKm - prevDistKm : null;
                  const prevEta = hist.route_summary?.estimated_time_min || 0;
                  const currEta = activeResult.primary_route?.estimated_time_min || 0;
                  const etaDelta = currEta && prevEta ? currEta - prevEta : null;
                  const prevDest =
                    hist.route_summary?.destination_name || hist.route_summary?.destination || 'Previous Shelter';
                  const currDest = activeResult.primary_route?.destination_name || 'Current Safe Destination';

                  return (
                    <div
                      key={idx}
                      className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2 font-mono">
                          <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 font-bold text-[10px]">
                            Recalculation #{idx + 1}
                          </span>
                          <span className="text-slate-500">
                            {new Date(hist.archived_at).toLocaleTimeString()}
                          </span>
                        </div>
                        <span className="font-semibold text-slate-800">
                          {prevDest} → {currDest}
                        </span>
                      </div>

                      <div className="text-slate-700">
                        <span className="font-semibold">Why Changed: </span>
                        {hist.trigger_reasons.join(', ') || 'Dynamic route update'}
                      </div>

                      {prevDistKm > 0 && (
                        <div className="flex flex-wrap items-center gap-4 pt-2 border-t border-slate-200 font-mono text-[11px] text-slate-700">
                          <span>
                            Distance: {prevDistKm.toFixed(2)} km →{' '}
                            {currDistKm > 0 ? `${currDistKm.toFixed(2)} km` : 'Archived'}
                            {distDelta !== null && ` (${distDelta >= 0 ? '+' : ''}${distDelta.toFixed(2)} km)`}
                          </span>
                          <span>
                            ETA: {prevEta.toFixed(1)} min → {currEta > 0 ? `${currEta.toFixed(1)} min` : 'Archived'}
                            {etaDelta !== null && ` (${etaDelta >= 0 ? '+' : ''}${etaDelta.toFixed(1)} min)`}
                          </span>
                          <span>
                            Safety: {hist.route_summary?.safety_status || 'SAFE'} →{' '}
                            {activeResult.primary_route?.safety_status || 'SAFE'}
                          </span>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="p-6 text-center rounded-xl bg-slate-50 border border-dashed border-slate-200 text-slate-500 text-xs">
                No mid-route recalculations recorded in the current session. Evacuation corridors remain stable without hysteresis jitter.
              </div>
            )}
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* MODULE 4: TRIAGE (DISTRESS QUEUE) & TWILIO DISPATCH                  */}
      {/* ==================================================================== */}
      {activeTab === 'dispatch' && (
        <div className="space-y-6 animate-in fade-in duration-200">
          {dispatchBanner && (
            <div
              className={`p-4 rounded-2xl border text-xs flex items-start justify-between gap-3 shadow-sm ${
                dispatchBanner.tone === 'success'
                  ? 'bg-emerald-50 border-emerald-300 text-emerald-900'
                  : dispatchBanner.tone === 'warning'
                  ? 'bg-amber-50 border-amber-300 text-amber-900'
                  : 'bg-rose-50 border-rose-300 text-rose-900'
              }`}
            >
              <div className="space-y-1">
                <div className="font-bold">{dispatchBanner.title}</div>
                {dispatchBanner.detail && <div className="text-[11px] opacity-90">{dispatchBanner.detail}</div>}
              </div>
              <button
                type="button"
                onClick={() => setDispatchBanner(null)}
                className="text-xs font-bold opacity-70 hover:opacity-100 px-1.5"
              >
                ✕
              </button>
            </div>
          )}

          <div className="bg-white p-6 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <LifeBuoy className="w-4 h-4 text-rose-600" />
                  <span>Prioritized Civilian Distress Queue (Agent 12)</span>
                </h4>
                <p className="text-xs text-slate-500 mt-0.5">
                  Deduplicated emergency requests requiring Commander Gate signoff prior to unit dispatch
                </p>
              </div>
              <button
                type="button"
                onClick={() => void loadTriage()}
                className="py-2 px-3.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 font-semibold text-xs border border-slate-200"
              >
                Refresh Queue
              </button>
            </div>

            {requests.length === 0 ? (
              <div className="p-8 text-center rounded-xl bg-slate-50 border border-dashed border-slate-200 text-slate-500 text-xs">
                Zero distress requests in the active queue.
              </div>
            ) : (
              <div className="space-y-3.5">
                {requests.map((req) => {
                  const isSigned = !!commanderSignoffs[req.id];
                  const isDispatched = isSosDispatched(req.status);
                  const isDispatching = dispatchingRequestId === req.id;

                  return (
                    <div
                      key={req.id}
                      className={`p-5 rounded-xl bg-white border border-slate-200/90 border-l-[3px] space-y-3 text-xs transition-colors duration-150 ${
                        isDispatched
                          ? 'border-l-emerald-600'
                          : req.urgency === 'critical'
                          ? 'border-l-rose-600'
                          : req.urgency === 'high'
                          ? 'border-l-amber-500'
                          : 'border-l-slate-400'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`px-2.5 py-0.5 rounded-full font-mono text-[10px] font-bold uppercase border ${
                              req.urgency === 'critical'
                                ? 'bg-rose-50 text-rose-700 border-rose-200'
                                : req.urgency === 'high'
                                ? 'bg-amber-50 text-amber-700 border-amber-200'
                                : 'bg-slate-100 text-slate-700 border-slate-200'
                            }`}
                          >
                            {req.urgency}
                          </span>
                          <span className="font-bold text-slate-900 text-sm">{req.requester_name}</span>
                          <span className="text-slate-500 font-mono">({req.category})</span>
                          {isDispatched ? (
                            <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-mono font-bold uppercase">
                              Unit En Route ✓
                            </span>
                          ) : (
                            <span className="px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 text-[10px] font-mono font-bold uppercase">
                              Awaiting Commander Approval
                            </span>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center gap-2 text-slate-600 font-mono text-[11px] tabular-nums">
                          <span>Phone: {req.contact}</span>
                          <span>·</span>
                          <span>Persons: {req.people_count}</span>
                          <span>·</span>
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="w-3 h-3 text-blue-600" />
                            {Number(req.latitude).toFixed(4)}, {Number(req.longitude).toFixed(4)}
                          </span>
                          <a
                            href={`https://www.google.com/maps/dir/?api=1&destination=${req.latitude},${req.longitude}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="ml-1 px-2.5 py-1 rounded-lg bg-[#1D4ED8] hover:bg-blue-800 text-white font-sans font-semibold text-[11px] inline-flex items-center gap-1 transition-colors"
                          >
                            <Navigation className="w-3 h-3" />
                            <span>Go Help · Directions</span>
                          </a>
                          {req.contact && (
                            <a
                              href={`tel:${req.contact.replace(/[^\d+]/g, '')}`}
                              className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800 border border-slate-200 font-sans font-semibold text-[11px] inline-flex items-center gap-1 transition-colors"
                            >
                              <Phone className="w-3 h-3 text-emerald-600" />
                              <span>Call</span>
                            </a>
                          )}
                        </div>
                      </div>

                      {req.condition_notes && (
                        <p className="text-slate-700 text-xs bg-white p-3 rounded-xl border border-slate-200/80">
                          {req.condition_notes}
                        </p>
                      )}

                      {/* Dispatch controls */}
                      <div className="flex flex-wrap items-center justify-between gap-3 pt-2.5 border-t border-slate-200/80">
                        {isDispatched ? (
                          <div className="flex flex-wrap items-center justify-between w-full gap-2">
                            <span className="text-xs text-emerald-700 font-semibold">
                              Commander Authorized · Dispatched
                              {req.responder_id ? ` (${req.responder_id})` : ''}
                            </span>
                            <span className="py-1.5 px-3 rounded-xl bg-emerald-50 text-emerald-700 border border-emerald-200 font-bold text-xs font-mono">
                              Unit En Route ✓
                            </span>
                          </div>
                        ) : (
                          <>
                            <div className="flex flex-wrap items-center gap-4">
                              <label className="flex items-center gap-2 cursor-pointer text-slate-800">
                                <input
                                  type="checkbox"
                                  checked={isSigned}
                                  disabled={isDispatching}
                                  onChange={(e) =>
                                    setCommanderSignoffs((prev) => ({ ...prev, [req.id]: e.target.checked }))
                                  }
                                  className="rounded border-slate-300 text-rose-600 focus:ring-blue-500"
                                />
                                <span className="text-xs font-semibold">
                                  Authorize Emergency Unit Dispatch (Commander Gate)
                                </span>
                              </label>

                              <label className="flex items-center gap-2 cursor-pointer text-slate-600">
                                <input
                                  type="checkbox"
                                  checked={!!sendExternalOnAssign[req.id]}
                                  disabled={isDispatching}
                                  onChange={(e) =>
                                    setSendExternalOnAssign((prev) => ({ ...prev, [req.id]: e.target.checked }))
                                  }
                                  className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                                />
                                <span className="text-xs">Also send Twilio SMS &amp; Voice Alert</span>
                              </label>
                            </div>

                            <div className="flex items-center gap-2">
                              <select
                                disabled={isDispatching}
                                value={selectedUnits[req.id] || 'ALS Trauma Ambulance Unit 01'}
                                onChange={(e) =>
                                  setSelectedUnits((prev) => ({ ...prev, [req.id]: e.target.value }))
                                }
                                className="p-2 rounded-xl bg-white border border-slate-300 text-slate-800 text-xs font-medium"
                              >
                                <option value="ALS Trauma Ambulance Unit 01">ALS Trauma Ambulance Unit 01</option>
                                <option value="Mayo Hall HazMat Engine 04">Mayo Hall HazMat Engine 04</option>
                                <option value="NDRF Water Extraction Team 02">NDRF Water Extraction Team 02</option>
                                <option value="Rapid Civil Evacuation Escort 03">Rapid Civil Evacuation Escort 03</option>
                              </select>

                              <button
                                type="button"
                                onClick={() => void handleDispatch(req.id, req.requester_name)}
                                disabled={!isSigned || isDispatching}
                                className="py-2 px-4 rounded-xl bg-rose-600 hover:bg-rose-700 disabled:opacity-40 text-white font-bold text-xs transition-all shadow-sm"
                              >
                                {isDispatching ? 'Dispatching...' : 'Authorize & Dispatch'}
                              </button>
                            </div>
                          </>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Commander-Approved External SMS & Voice Alert Dispatch + Delivery Log */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <form
              onSubmit={handleExternalAlertDispatch}
              className="lg:col-span-5 bg-white p-6 rounded-2xl border border-slate-200/90 shadow-sm space-y-4 text-xs"
            >
              <div>
                <h4 className="font-bold text-slate-900 text-sm flex items-center gap-2">
                  <Phone className="w-4 h-4 text-blue-600" />
                  <span>External Twilio Call &amp; SMS Dispatch</span>
                </h4>
                <p className="text-xs text-slate-500 mt-1">
                  Sends SMS (with GPS &amp; Google Maps link) and automated TwiML Voice Call when Twilio is configured. Requires Commander approval.
                </p>
              </div>

              <div>
                <label className="block text-slate-700 mb-1.5 font-semibold">
                  Target Phone Number (Default +919110816100 · Optional Override)
                </label>
                <input
                  type="tel"
                  placeholder="E.164 alert target (defaults to +919110816100)"
                  value={externalTargetPhone}
                  onChange={(e) => setExternalTargetPhone(e.target.value)}
                  className="w-full p-2.5 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 font-mono text-xs focus:bg-white focus:border-blue-500 outline-none"
                />
              </div>

              <label className="flex items-center gap-2 cursor-pointer text-slate-800">
                <input
                  type="checkbox"
                  checked={externalDispatchApproved}
                  onChange={(e) => setExternalDispatchApproved(e.target.checked)}
                  className="rounded border-slate-300 text-rose-600 focus:ring-blue-500"
                />
                <span className="font-semibold">
                  Commander Authorization for External Call &amp; SMS Dispatch
                </span>
              </label>

              <button
                type="submit"
                disabled={!externalDispatchApproved || externalDispatching}
                className="w-full py-2.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-40 text-white font-bold text-xs flex items-center justify-center gap-2 transition-all shadow-sm"
              >
                <Send className="w-3.5 h-3.5" />
                <span>{externalDispatching ? 'Dispatching Call & SMS...' : 'Dispatch SMS & Automated Voice Call'}</span>
              </button>
            </form>

            <div className="lg:col-span-7 bg-white p-6 rounded-2xl border border-slate-200/90 shadow-sm space-y-3 text-xs">
              <div className="flex items-center justify-between">
                <h4 className="font-bold text-slate-900 text-sm flex items-center gap-2">
                  <Bell className="w-4 h-4 text-amber-600" />
                  <span>Notification &amp; Alert Delivery Log ({alerts.length})</span>
                </h4>
                <button
                  type="button"
                  onClick={() => void loadTriage()}
                  className="py-1.5 px-3 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium text-xs border border-slate-200"
                >
                  Refresh Log
                </button>
              </div>

              {alerts.length === 0 ? (
                <div className="p-6 text-center rounded-xl bg-slate-50 border border-dashed border-slate-200 text-slate-500">
                  No alert delivery attempts recorded yet.
                </div>
              ) : (
                <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                  {alerts.map((al) => {
                    const st = (al.status || '').toUpperCase();
                    const badgeClass =
                      st === 'SENT'
                        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        : st === 'FAILED'
                        ? 'bg-rose-50 text-rose-700 border-rose-200'
                        : st === 'NOT_CONFIGURED'
                        ? 'bg-amber-50 text-amber-800 border-amber-200'
                        : 'bg-slate-100 text-slate-700 border-slate-200';
                    return (
                      <div key={al.id} className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-1">
                        <div className="flex items-center justify-between gap-2 font-mono">
                          <div className="flex items-center gap-2">
                            <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${badgeClass}`}>
                              {st === 'NOT_CONFIGURED'
                                ? 'TWILIO_NOT_CONFIGURED (Creds Missing)'
                                : st || (al.simulated ? 'SIMULATED' : 'UNKNOWN')}
                            </span>
                            <span className="text-blue-700 font-bold uppercase text-[11px]">{al.channel}</span>
                            <span className="text-slate-400">→</span>
                            <span className="text-slate-700 text-[11px]">{al.recipient_type}</span>
                          </div>
                          <span className="text-[10px] text-slate-500">
                            {al.created_at ? new Date(al.created_at).toLocaleTimeString() : ''}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-600 break-words">{al.message}</p>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* MODULE 5: 14-AGENT ORCHESTRATION & EXPLAINABLE AI DRAWER             */}
      {/* ==================================================================== */}
      {activeTab === 'agents' && (
        <div className="space-y-6 animate-in fade-in duration-200">
          <div className="bg-white p-6 rounded-2xl border border-slate-200/90 shadow-sm space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <Cpu className="w-4 h-4 text-blue-600" />
                  <span>LangGraph 14-Agent Orchestration Stepper &amp; Explainable AI</span>
                </h4>
                <p className="text-xs text-slate-500 mt-0.5">
                  Click any agent to inspect its live inputs, outputs, execution latency, and reasoning role
                </p>
              </div>
              <span className="text-[11px] font-mono px-3 py-1 rounded-full bg-blue-50 text-blue-700 border border-blue-200 font-semibold">
                StateGraph Validated
              </span>
            </div>

            {/* Interactive Pipeline Stepper */}
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5">
              {agentRoster.map((agent) => {
                const isSelected = selectedAgentStep === agent.id;
                const matchedLog = activeResult?.agent_logs?.find(
                  (l) => l.agent_name.toLowerCase().includes(agent.code.toLowerCase()) || l.agent_name === agent.match
                );
                return (
                  <button
                    key={agent.id}
                    type="button"
                    onClick={() => setSelectedAgentStep(agent.id)}
                    className={`p-3 rounded-lg border text-left transition-all duration-150 ease-out ${
                      isSelected
                        ? 'bg-white border-[#1D4ED8] ring-1 ring-[#1D4ED8]/20 shadow-xs text-slate-900'
                        : 'bg-slate-50/70 border-slate-200 text-slate-700 hover:bg-white hover:border-slate-300'
                    }`}
                  >
                    <div className="flex items-center justify-between text-[10px] font-mono text-slate-500 mb-0.5">
                      <span>Step {agent.id}</span>
                      {matchedLog && (
                        <span className="text-emerald-700 font-semibold">{matchedLog.duration_ms}ms</span>
                      )}
                    </div>
                    <div className="font-bold text-xs font-mono text-slate-900 truncate">{agent.code}</div>
                    <div className="text-[11px] text-slate-500 truncate">{agent.name}</div>
                  </button>
                );
              })}
            </div>

            {/* Selected Agent Detail Inspector */}
            {(() => {
              const current = agentRoster.find((a) => a.id === selectedAgentStep) || agentRoster[0];
              const matchedLog = activeResult?.agent_logs?.find(
                (l) => l.agent_name.toLowerCase().includes(current.code.toLowerCase()) || l.agent_name === current.match
              );
              return (
                <div className="p-5 rounded-2xl bg-slate-50 border border-slate-200 space-y-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-blue-700 text-sm">
                      Agent {current.id}: {current.name} ({current.domain})
                    </span>
                    <div className="flex items-center gap-2 font-mono text-[11px]">
                      <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-600">
                        backend/agents/{current.file}
                      </span>
                      {matchedLog && (
                        <span className="px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-700 font-bold">
                          Executed in {matchedLog.duration_ms} ms
                        </span>
                      )}
                    </div>
                  </div>
                  <p className="text-slate-700 leading-relaxed">{current.desc}</p>

                  {matchedLog ? (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 font-mono text-[11px]">
                      <div className="p-3 rounded-xl bg-white border border-slate-200">
                        <span className="text-[10px] text-slate-400 uppercase block mb-1">Input Summary</span>
                        <span className="text-slate-800">{matchedLog.input_summary || '—'}</span>
                      </div>
                      <div className="p-3 rounded-xl bg-white border border-slate-200">
                        <span className="text-[10px] text-slate-400 uppercase block mb-1">Output Summary</span>
                        <span className="text-slate-800">{matchedLog.output_summary || '—'}</span>
                      </div>
                    </div>
                  ) : (
                    <div className="p-3 rounded-xl bg-white border border-dashed border-slate-200 text-slate-500 text-[11px]">
                      Run threat detection in the Citizen Portal to inspect live inputs, outputs, and execution latency for this agent.
                    </div>
                  )}
                </div>
              );
            })()}
          </div>

          {/* Reasoning Chain Timeline */}
          <div className="bg-white p-6 rounded-2xl border border-slate-200/90 shadow-sm space-y-3 text-xs">
            <h4 className="font-bold text-slate-900 text-sm flex items-center gap-2">
              <FileText className="w-4 h-4 text-emerald-600" />
              <span>Auditable Decision Lineage (Agent 14 Explainability)</span>
            </h4>

            {activeResult?.reasoning_chain && activeResult.reasoning_chain.length > 0 ? (
              <div className="space-y-2.5">
                {activeResult.reasoning_chain.map((rc, idx) => (
                  <div
                    key={idx}
                    className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex items-start gap-3"
                  >
                    <span className="px-2.5 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200 text-[10px] font-mono font-bold shrink-0">
                      Step {rc.step}
                    </span>
                    <div>
                      <span className="font-bold text-slate-900 block">{rc.agent}</span>
                      <p className="text-slate-600 text-xs mt-0.5">{rc.finding}</p>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-6 text-center rounded-xl bg-slate-50 border border-dashed border-slate-200 text-slate-500">
                No active incident reasoning chain recorded yet.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
