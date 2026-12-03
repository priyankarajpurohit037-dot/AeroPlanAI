import React, { useState, useRef, useEffect, useCallback } from 'react';
import {
  MapPin,
  Upload,
  Camera,
  Navigation,
  LifeBuoy,
  Phone,
  CheckCircle2,
  Clock,
  ExternalLink,
  RefreshCw,
  Info,
  Flame,
  Wind,
  Satellite,
  UserCheck,
  Send,
  Radio,
  FileCheck,
  AlertTriangle,
  Compass,
  ArrowRight,
  Shield,
  Edit3,
  RotateCcw,
  X,
  Play,
  Pause,
  Square,
  ChevronLeft,
  ChevronRight,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { useGeolocation } from '../hooks/useGeolocation';
import { IncidentMap } from '../components/map/IncidentMap';
import { DecisionNotice } from '../components/common/DecisionNotice';
import {
  runEmergencyPipeline,
  runEmergencyUpload,
  detectCameraFrame,
  recalculateRoute,
  submitAssistanceRequest,
  submitCommunityReport,
  fetchRescueAlertConfig,
  fetchIncidentTrackingStatus,
} from '../services/api';
import { wsClient } from '../services/websocket';
import {
  AgentGraphResult,
  FrameDetectionResult,
  IncidentTrackingStatus,
  LiveAutoEscalation,
  NotificationDeliveryResult,
  RouteItem,
} from '../types';
import { CitizenTab } from '../components/Navbar';

interface PublicPortalProps {
  onIncidentAnalyzed?: (res: AgentGraphResult) => void;
  activeTab: CitizenTab;
  onChangeTab: (tab: CitizenTab) => void;
  activeResult: AgentGraphResult | null;
  setActiveResult: React.Dispatch<React.SetStateAction<AgentGraphResult | null>>;
}

export const PublicPortal: React.FC<PublicPortalProps> = ({
  onIncidentAnalyzed,
  activeTab,
  onChangeTab,
  activeResult,
  setActiveResult,
}) => {
  const geo = useGeolocation();

  // Ingestion state (live optical camera defaults to always-on)
  const [detectionMethod, setDetectionMethod] = useState<'upload' | 'camera' | 'scenario'>('camera');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [filePreview, setFilePreview] = useState<string | null>(null);
  const [scenarioChoice, setScenarioChoice] = useState<'none' | 'fire' | 'flood' | 'collision'>('none');
  const [analyzing, setAnalyzing] = useState(false);

  // Live webcam capture & frame vision detection state
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const bgVideoRef = useRef<HTMLVideoElement | null>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const sampleCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const detectAbortRef = useRef<AbortController | null>(null);
  const detectInFlightRef = useRef(false);
  const streamRef = useRef<MediaStream | null>(null);
  const cameraRequestIdRef = useRef(0);
  const previewUrlRef = useRef<string | null>(null);
  const [cameraStream, setCameraStream] = useState<MediaStream | null>(null);
  const [cameraLoading, setCameraLoading] = useState(false);
  const [cameraPausedByUser, setCameraPausedByUser] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [cameraSnapshotPreview, setCameraSnapshotPreview] = useState<string | null>(null);
  const [liveFrameDetections, setLiveFrameDetections] = useState<FrameDetectionResult | null>(null);
  const [liveDetectStatus, setLiveDetectStatus] = useState<'idle' | 'scanning' | 'active' | 'error'>('idle');
  const [liveDetectError, setLiveDetectError] = useState<string | null>(null);
  const [liveEscalation, setLiveEscalation] = useState<LiveAutoEscalation | null>(null);

  // Manual coordinate input modal state
  const [showManualModal, setShowManualModal] = useState(false);
  const [manualLat, setManualLat] = useState('12.9716');
  const [manualLon, setManualLon] = useState('77.5946');
  const [manualLabel, setManualLabel] = useState('Central District, Bengaluru');

  // Evacuation routing & active navigation state
  const [selectedRouteStrategy, setSelectedRouteStrategy] = useState<'mode_c' | 'mode_b' | 'mode_a'>('mode_c');
  const [routeTravelMode, setRouteTravelMode] = useState<'driving' | 'walking'>('driving');
  const [recalculating, setRecalculating] = useState(false);
  const [isNavigating, setIsNavigating] = useState(false);
  const [navStrategy, setNavStrategy] = useState<'mode_c' | 'mode_b' | 'mode_a' | null>(null);
  const [navStepIndex, setNavStepIndex] = useState(0);
  const [demoProgressActive, setDemoProgressActive] = useState(false);
  const [liveNavCoords, setLiveNavCoords] = useState<[number, number] | null>(null);
  const [navStatusNote, setNavStatusNote] = useState<string | null>(null);
  const lastReassessedPosRef = useRef<[number, number] | null>(null);
  const gpsWatchIdRef = useRef<number | null>(null);

  // Civilian assistance request state
  const [sosName, setSosName] = useState('');
  const [sosContact, setSosContact] = useState('');
  const [sosAlertPhone, setSosAlertPhone] = useState('+919110816100');
  const [sosUrgency, setSosUrgency] = useState<'critical' | 'high' | 'medium' | 'low'>('critical');
  const [sosCategory, setSosCategory] = useState<'medical' | 'trapped' | 'evacuation' | 'supplies'>('medical');
  const [sosPeople, setSosPeople] = useState(1);
  const [sosNotes, setSosNotes] = useState('');
  const [sosSubmittedId, setSosSubmittedId] = useState<string | null>(null);
  const [sosSubmitting, setSosSubmitting] = useState(false);
  const [sosDelivery, setSosDelivery] = useState<NotificationDeliveryResult | null>(null);
  const [sosDialNumber, setSosDialNumber] = useState<string>('+919110816100');
  const [sosDeduplicated, setSosDeduplicated] = useState(false);
  const sosInFlightRef = useRef(false);
  const [userSituation, setUserSituation] = useState<'evacuate' | 'trapped_no_exit'>('evacuate');
  const [trappedSosSubmitting, setTrappedSosSubmitting] = useState(false);
  const [trappedSosStatus, setTrappedSosStatus] = useState<{
    sosId?: string;
    targetPhone?: string;
    smsStatus?: string;
    voiceStatus?: string;
  } | null>(null);
  const [incidentTracking, setIncidentTracking] = useState<IncidentTrackingStatus | null>(null);
  const trappedInFlightRef = useRef(false);

  const INDOOR_SURVIVAL_STEPS = [
    'Stay low to the floor below rising heat and toxic smoke.',
    'Seal door gaps, cracks, and air vents with wet towels or cloth.',
    'Check closed doors with the back of your hand before opening — never open a hot door.',
    'Move to a room with an exterior window and signal rescuers with light or bright cloth (do not jump).',
    'Breathe through a damp cloth and keep your phone line active for rescue dispatch.',
  ];

  const handleTriggerTrappedEmergency = useCallback(async () => {
    setUserSituation('trapped_no_exit');
    setSosCategory('trapped');
    setSosUrgency('critical');
    if (trappedInFlightRef.current) return;
    trappedInFlightRef.current = true;
    setTrappedSosSubmitting(true);
    try {
      const uLat = geo.latitude || 12.9716;
      const uLon = geo.longitude || 77.5946;
      const targetOverride = sosAlertPhone.trim() || '+919110816100';
      const res = await submitAssistanceRequest({
        requester_name: sosName.trim() || 'Trapped Occupant (Immediate Alert)',
        contact: sosContact.trim() || targetOverride,
        alert_phone: targetOverride,
        latitude: uLat,
        longitude: uLon,
        urgency: 'critical',
        category: 'trapped',
        people_count: Math.max(1, Number(sosPeople) || 1),
        condition_notes:
          'TRAPPED_NO_EXIT: User inside hazard room with no safe exit path. Immediate rescue & voice/SMS alert.',
      });
      setTrappedSosStatus({
        sosId: res.id,
        targetPhone: res.notification_delivery?.target_phone || res.emergency_dial_number || targetOverride,
        smsStatus: res.notification_delivery?.sms?.status || 'QUEUED',
        voiceStatus: res.notification_delivery?.voice_call?.status || 'QUEUED',
      });
      if (res.emergency_dial_number) setSosDialNumber(res.emergency_dial_number);
    } catch (e) {
      console.error(e);
    } finally {
      trappedInFlightRef.current = false;
      setTrappedSosSubmitting(false);
    }
  }, [geo.latitude, geo.longitude, sosAlertPhone, sosName, sosContact, sosPeople]);

  useEffect(() => {
    fetchRescueAlertConfig()
      .then((cfg) => {
        if (cfg.emergency_dial_number) {
          setSosDialNumber(cfg.emergency_dial_number);
        }
      })
      .catch(() => {});
  }, [activeTab]);

  // Community field report state
  const [showReportForm, setShowReportForm] = useState(false);
  const [repType, setRepType] = useState('smoke');
  const [repDesc, setRepDesc] = useState('');
  const [repSubmitted, setRepSubmitted] = useState(false);

  // Preset location quick picker
  const PRESET_LOCATIONS = [
    { name: 'MG Road, Bengaluru', lat: 12.9756, lon: 77.6066 },
    { name: 'Indiranagar Metro', lat: 12.9784, lon: 77.6408 },
    { name: 'Koramangala 5th Block', lat: 12.9352, lon: 77.6245 },
    { name: 'Whitefield Main Road', lat: 12.9698, lon: 77.7500 },
  ];

  // Stop webcam tracks cleanly
  const stopCamera = useCallback(() => {
    cameraRequestIdRef.current += 1;
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    if (bgVideoRef.current) {
      bgVideoRef.current.srcObject = null;
    }
    setCameraStream(null);
    setCameraLoading(false);
  }, []);

  // Start live webcam stream
  const openCamera = useCallback(async () => {
    setCameraPausedByUser(false);
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      setCameraError(
        'Camera capture is not supported in this browser or requires a secure (HTTPS / localhost) context.'
      );
      return;
    }

    stopCamera();
    const requestId = ++cameraRequestIdRef.current;
    setCameraError(null);
    setCameraLoading(true);

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
        audio: false,
      });

      if (requestId !== cameraRequestIdRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }

      streamRef.current = stream;
      setCameraStream(stream);
      stream.getTracks().forEach((track) => {
        track.onended = () => {
          if (streamRef.current === stream) {
            streamRef.current = null;
            setCameraStream(null);
            setLiveFrameDetections(null);
            setLiveDetectStatus('idle');
          }
        };
      });
    } catch (err: unknown) {
      if (requestId !== cameraRequestIdRef.current) return;

      const errName =
        err instanceof DOMException || (typeof err === 'object' && err !== null && 'name' in err)
          ? String((err as { name: unknown }).name)
          : '';
      const errMessage = err instanceof Error ? err.message : '';

      if (errName === 'NotAllowedError' || errName === 'PermissionDeniedError') {
        setCameraError(
          'Camera permission was denied. Allow camera access in your browser settings and try again, or use Upload Media.'
        );
      } else if (errName === 'NotFoundError' || errName === 'DevicesNotFoundError') {
        setCameraError(
          'No camera device was found. Connect a webcam or switch to Upload Media.'
        );
      } else if (errName === 'NotReadableError' || errName === 'TrackStartError') {
        setCameraError(
          'Camera is currently in use by another application or could not be started.'
        );
      } else if (errName === 'OverconstrainedError' || errName === 'ConstraintNotSatisfiedError') {
        setCameraError('Requested camera configuration is not supported by your device.');
      } else {
        setCameraError(
          errMessage
            ? `Unable to access camera: ${errMessage}`
            : 'Unable to access camera due to an unexpected error.'
        );
      }
    } finally {
      if (requestId === cameraRequestIdRef.current) {
        setCameraLoading(false);
      }
    }
  }, [stopCamera]);

  const drawCameraOverlay = useCallback((result: FrameDetectionResult | null) => {
    const canvas = overlayCanvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const cw = Math.max(1, Math.round(rect.width || canvas.clientWidth));
    const ch = Math.max(1, Math.round(rect.height || canvas.clientHeight));
    if (canvas.width !== cw) canvas.width = cw;
    if (canvas.height !== ch) canvas.height = ch;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, cw, ch);

    if (!result || !result.detections.length || !result.frame_width || !result.frame_height) {
      return;
    }

    // Mirror CSS object-contain mapping so full frame edges & side-by-side people align accurately
    const scale = Math.min(cw / result.frame_width, ch / result.frame_height);
    const offsetX = (cw - result.frame_width * scale) / 2;
    const offsetY = (ch - result.frame_height * scale) / 2;

    result.detections.forEach((det) => {
      if (!det.bbox || det.bbox.length < 4) return;
      const [bx1, by1, bx2, by2] = det.bbox;
      const x1 = Math.max(0, bx1 * scale + offsetX);
      const y1 = Math.max(0, by1 * scale + offsetY);
      const x2 = Math.min(cw, bx2 * scale + offsetX);
      const y2 = Math.min(ch, by2 * scale + offsetY);
      const boxW = x2 - x1;
      const boxH = y2 - y1;
      if (boxW < 4 || boxH < 4) return;

      const lbl = det.label.toLowerCase().replace(/\s+/g, '_');
      const isPerson = lbl === 'person' || lbl === 'pedestrian';
      const isFire = lbl === 'fire';
      const isSmoke = lbl === 'smoke';
      const isFlood = lbl === 'flood';
      const isHazard =
        isFire ||
        isSmoke ||
        isFlood ||
        lbl === 'road_accident' ||
        lbl === 'blocked_road' ||
        lbl === 'crowd_hazard' ||
        lbl === 'collapsed_building' ||
        lbl === 'fallen_tree' ||
        lbl === 'structural_collapse' ||
        lbl === 'obstruction';

      const strokeColor = isPerson
        ? '#10b981'
        : isFire
        ? '#ef4444'
        : isSmoke
        ? '#f97316'
        : isFlood
        ? '#06b6d4'
        : isHazard
        ? '#f59e0b'
        : '#38bdf8';

      ctx.strokeStyle = strokeColor;
      ctx.lineWidth = isHazard ? 2.5 : isPerson ? 2 : 1.75;
      ctx.strokeRect(x1, y1, boxW, boxH);

      // Keep person bounding boxes clean without confidence/score numbers;
      // place "Person" centered right above/on the person's head region
      if (isPerson) {
        const labelText = 'Person';
        ctx.font = '600 11px ui-sans-serif, system-ui, sans-serif';
        const padX = 6;
        const pillW = ctx.measureText(labelText).width + padX * 2;
        const pillH = 18;
        const labelX = Math.max(0, Math.min(cw - pillW, x1 + boxW / 2 - pillW / 2));
        const labelY = y1 >= pillH ? y1 - pillH : Math.min(ch - pillH, y1 + 2);
        ctx.fillStyle = 'rgba(16, 185, 129, 0.92)';
        ctx.fillRect(labelX, labelY, pillW, pillH);
        ctx.fillStyle = '#ffffff';
        ctx.fillText(labelText, labelX + padX, labelY + 13);
        return;
      }

      const prettyLabel =
        lbl === 'fire'
          ? 'Fire'
          : lbl === 'smoke'
          ? 'Smoke'
          : det.label
              .replace(/_/g, ' ')
              .replace(/\b\w/g, (ch) => ch.toUpperCase());
      const labelText = isHazard
        ? prettyLabel
        : `${prettyLabel}${det.confidence ? ` ${Math.round(det.confidence * 100)}%` : ''}`;
      ctx.font = isHazard ? '700 11px ui-sans-serif, system-ui, sans-serif' : '600 10px ui-sans-serif, system-ui, sans-serif';
      const padX = 6;
      const pillW = ctx.measureText(labelText).width + padX * 2;
      const pillH = 18;
      const pillX = Math.max(0, Math.min(cw - pillW, x1));
      const pillY = y1 >= pillH ? y1 - pillH : Math.min(ch - pillH, y1 + 2);
      ctx.fillStyle = isHazard ? strokeColor : 'rgba(14, 165, 233, 0.88)';
      ctx.fillRect(pillX, pillY, pillW, pillH);
      ctx.fillStyle = '#ffffff';
      ctx.fillText(labelText, pillX + padX, pillY + 13);
    });
  }, []);

  const resetLiveDetection = useCallback(() => {
    if (detectAbortRef.current) {
      detectAbortRef.current.abort();
      detectAbortRef.current = null;
    }
    detectInFlightRef.current = false;
    setLiveFrameDetections(null);
    setLiveDetectStatus('idle');
    setLiveDetectError(null);
    setLiveEscalation(null);
    drawCameraOverlay(null);
  }, [drawCameraOverlay]);

  const runFrameInference = useCallback(
    async (frameBlob: Blob | File, force = false) => {
      if (detectInFlightRef.current && !force) return;
      detectAbortRef.current?.abort();
      const controller = new AbortController();
      detectAbortRef.current = controller;
      detectInFlightRef.current = true;
      setLiveDetectStatus((prev) => (prev === 'active' ? 'active' : 'scanning'));

      try {
        const result = await detectCameraFrame(frameBlob, controller.signal, {
          latitude: geo.latitude ?? 12.9716,
          longitude: geo.longitude ?? 77.5946,
          auto_escalate: true,
          alert_phone: sosAlertPhone.trim() || '+919110816100',
          trapped_no_exit: userSituation === 'trapped_no_exit',
        });
        if (controller.signal.aborted) return;
        setLiveFrameDetections(result);
        setLiveDetectStatus('active');
        setLiveDetectError(null);

        if (result.auto_escalation) {
          const esc = result.auto_escalation;
          if (esc.triggered || esc.cooldown_active) {
            setLiveEscalation(esc);
          } else {
            setLiveEscalation(null);
          }
          if (esc.triggered && esc.emergency) {
            const nextEmergency = esc.emergency;
            setActiveResult((prev) => ({
              ...(prev || {}),
              emergency: nextEmergency,
              reasoning_chain:
                esc.reasoning_chain && esc.reasoning_chain.length > 0
                  ? esc.reasoning_chain
                  : prev?.reasoning_chain || [],
              agent_logs:
                esc.agent_logs && esc.agent_logs.length > 0
                  ? esc.agent_logs
                  : prev?.agent_logs || [],
              alerts_dispatched: prev?.alerts_dispatched || [],
              danger_zones: esc.danger_zones || prev?.danger_zones,
              routes: esc.routes && esc.routes.length > 0 ? esc.routes : prev?.routes || [],
              primary_route: esc.primary_route || prev?.primary_route,
              routing_modes: esc.routing_modes || prev?.routing_modes,
              scenarios: esc.scenarios || prev?.scenarios,
              weather: esc.weather || prev?.weather,
              verification_status: esc.verification_status || result.verification_status || 'CONFIRMED',
              trapped_no_exit: esc.trapped_no_exit ?? (userSituation === 'trapped_no_exit'),
              survival_guidance: esc.survival_guidance || prev?.survival_guidance,
              auto_sos: {
                triggered: esc.triggered,
                cooldown_active: esc.cooldown_active,
                assistance_request_id: esc.assistance_request_id,
                target_phone: esc.target_phone,
                verification_status: esc.verification_status,
                trapped_no_exit: esc.trapped_no_exit,
                notification_delivery: esc.notification_delivery,
              },
            }));
          }
        }
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        if (controller.signal.aborted) return;
        setLiveFrameDetections(null);
        setLiveDetectStatus('error');
        setLiveDetectError('Live frame detection unavailable right now.');
      } finally {
        if (detectAbortRef.current === controller) {
          detectInFlightRef.current = false;
        }
      }
    },
    [geo.latitude, geo.longitude, sosAlertPhone, userSituation, setActiveResult]
  );

  // Auto-acquire real browser GPS on load and keep live camera detection on actual coordinates
  useEffect(() => {
    if (geo.latitude === null && !geo.loading && !geo.error) {
      geo.acquirePosition();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Live Citizen Response Tracker (polls active incident + subscribes to WebSocket progress events)
  useEffect(() => {
    const incId = activeResult?.emergency?.incident_id || liveEscalation?.incident_id;
    if (!incId || (!activeResult?.emergency?.is_true_emergency && !liveEscalation?.triggered)) {
      setIncidentTracking(null);
      return;
    }

    let cancelled = false;
    const refreshStatus = async () => {
      const data = await fetchIncidentTrackingStatus(incId).catch(() => null);
      if (!cancelled && data) {
        setIncidentTracking(data);
      }
    };
    void refreshStatus();
    const timer = window.setInterval(refreshStatus, 5000);
    const unsubProg = wsClient.on('incident_progress', (evt) => {
      if (evt?.incident_id === incId) {
        void refreshStatus();
      }
    });
    const unsubEsc = wsClient.on('escalation_triggered', (evt) => {
      if (evt?.incident_id === incId) {
        void refreshStatus();
      }
    });
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      unsubProg();
      unsubEsc();
    };
  }, [activeResult?.emergency?.incident_id, activeResult?.emergency?.is_true_emergency, liveEscalation?.incident_id, liveEscalation?.triggered]);

  // Auto-start always-on live camera on portal load (unless paused by user)
  useEffect(() => {
    if (!cameraPausedByUser && !streamRef.current && !cameraSnapshotPreview) {
      void openCamera();
    }
  }, [cameraPausedByUser, cameraSnapshotPreview, openCamera]);

  // Attach active MediaStream to persistent background <video> and visible <video>
  useEffect(() => {
    if (bgVideoRef.current && cameraStream) {
      bgVideoRef.current.srcObject = cameraStream;
      bgVideoRef.current.play().catch(() => {
        // Autoplay may be interrupted when stream is replaced or cleaned up
      });
    }
    const video = videoRef.current;
    if (!video || !cameraStream || cameraSnapshotPreview) return;

    video.srcObject = cameraStream;
    video.play().catch(() => {
      // Autoplay may be interrupted when stream is replaced or cleaned up
    });
  }, [cameraStream, cameraSnapshotPreview, activeTab, detectionMethod]);

  // Continuously sample live webcam frames across ALL tabs for fire, smoke, people & object detection
  useEffect(() => {
    if (!cameraStream) {
      return;
    }

    let cancelled = false;
    const sampleCurrentVideoFrame = () => {
      if (cancelled || detectInFlightRef.current) return;
      const visibleVideo = videoRef.current;
      const bgVideo = bgVideoRef.current;
      const video =
        visibleVideo && visibleVideo.readyState >= 2 && visibleVideo.videoWidth > 0 && visibleVideo.videoHeight > 0
          ? visibleVideo
          : bgVideo;
      if (!video || video.readyState < 2 || video.videoWidth === 0 || video.videoHeight === 0) {
        return;
      }

      if (!sampleCanvasRef.current) {
        sampleCanvasRef.current = document.createElement('canvas');
      }
      const canvas = sampleCanvasRef.current;
      // Preserve exact video aspect ratio when scaling frame width for inference
      const targetW = Math.min(640, video.videoWidth);
      const targetH = Math.max(1, Math.round((video.videoHeight / video.videoWidth) * targetW));
      canvas.width = targetW;
      canvas.height = targetH;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;

      ctx.drawImage(video, 0, 0, targetW, targetH);
      canvas.toBlob(
        (blob) => {
          if (!blob || cancelled) return;
          void runFrameInference(blob);
        },
        'image/jpeg',
        0.8
      );
    };

    const videoEl = videoRef.current || bgVideoRef.current;
    const handleStreamReady = () => {
      sampleCurrentVideoFrame();
    };
    videoEl?.addEventListener('loadeddata', handleStreamReady);
    videoEl?.addEventListener('canplay', handleStreamReady);
    videoEl?.addEventListener('playing', handleStreamReady);

    const initialTimer = window.setTimeout(sampleCurrentVideoFrame, 300);
    const intervalId = window.setInterval(sampleCurrentVideoFrame, 1800);

    return () => {
      cancelled = true;
      videoEl?.removeEventListener('loadeddata', handleStreamReady);
      videoEl?.removeEventListener('canplay', handleStreamReady);
      videoEl?.removeEventListener('playing', handleStreamReady);
      window.clearTimeout(initialTimer);
      window.clearInterval(intervalId);
      detectAbortRef.current?.abort();
      detectInFlightRef.current = false;
    };
  }, [cameraStream, runFrameInference]);

  // Keep canvas overlay synced with latest detections and viewport size
  useEffect(() => {
    drawCameraOverlay(liveFrameDetections);
    const canvas = overlayCanvasRef.current;
    if (!canvas || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(() => {
      drawCameraOverlay(liveFrameDetections);
    });
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [liveFrameDetections, cameraStream, cameraSnapshotPreview, drawCameraOverlay]);

  // Stop camera tracks and revoke object URLs on unmount
  useEffect(() => {
    return () => {
      stopCamera();
      detectAbortRef.current?.abort();
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
        previewUrlRef.current = null;
      }
    };
  }, [stopCamera]);

  const clearCapturedSnapshot = useCallback(() => {
    if (previewUrlRef.current && previewUrlRef.current === cameraSnapshotPreview) {
      URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = null;
    }
    setCameraSnapshotPreview(null);
    setSelectedFile((prev) => (prev?.name === 'snapshot.jpg' ? null : prev));
    setFilePreview((prev) => (prev === cameraSnapshotPreview ? null : prev));
    resetLiveDetection();
  }, [cameraSnapshotPreview, resetLiveDetection]);

  const handleCaptureSnapshot = () => {
    const video = videoRef.current;
    if (!video || video.videoWidth === 0 || video.videoHeight === 0) {
      setCameraError('Camera stream is not ready yet. Wait a moment and try capturing again.');
      return;
    }

    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      setCameraError('Unable to initialize canvas for snapshot capture.');
      return;
    }

    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          setCameraError('Failed to encode captured frame as JPEG. Please try again.');
          return;
        }

        const snapshotFile = new File([blob], 'snapshot.jpg', { type: 'image/jpeg' });
        if (previewUrlRef.current) {
          URL.revokeObjectURL(previewUrlRef.current);
        }
        const previewUrl = URL.createObjectURL(snapshotFile);
        previewUrlRef.current = previewUrl;

        setSelectedFile(snapshotFile);
        setFilePreview(previewUrl);
        setCameraSnapshotPreview(previewUrl);
        setScenarioChoice('none');
        setCameraError(null);
        stopCamera();
        void runFrameInference(snapshotFile, true);
      },
      'image/jpeg',
      0.92
    );
  };

  const handleRetakeSnapshot = () => {
    clearCapturedSnapshot();
    void openCamera();
  };

  const handleCloseCamera = () => {
    setCameraPausedByUser(true);
    stopCamera();
    clearCapturedSnapshot();
    setCameraError(null);
    resetLiveDetection();
  };

  // File handler
  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
      }
      const previewUrl = URL.createObjectURL(file);
      previewUrlRef.current = previewUrl;
      setSelectedFile(file);
      setFilePreview(previewUrl);
      setCameraSnapshotPreview(null);
      setScenarioChoice('none');
    }
  };

  // Run emergency analysis
  const handleAnalyze = async () => {
    setAnalyzing(true);
    try {
      const uLat = geo.latitude || 12.9716;
      const uLon = geo.longitude || 77.5946;

      let fileToUpload = selectedFile;
      if (!fileToUpload && detectionMethod === 'camera' && cameraStream && videoRef.current) {
        const video = videoRef.current;
        if (video.videoWidth > 0 && video.videoHeight > 0) {
          const capCanvas = document.createElement('canvas');
          capCanvas.width = video.videoWidth;
          capCanvas.height = video.videoHeight;
          const capCtx = capCanvas.getContext('2d');
          if (capCtx) {
            capCtx.drawImage(video, 0, 0, capCanvas.width, capCanvas.height);
            const capturedBlob = await new Promise<Blob | null>((resolve) =>
              capCanvas.toBlob(resolve, 'image/jpeg', 0.92)
            );
            if (capturedBlob) {
              fileToUpload = new File([capturedBlob], 'snapshot.jpg', { type: 'image/jpeg' });
              if (previewUrlRef.current) {
                URL.revokeObjectURL(previewUrlRef.current);
              }
              const previewUrl = URL.createObjectURL(fileToUpload);
              previewUrlRef.current = previewUrl;
              setSelectedFile(fileToUpload);
              setFilePreview(previewUrl);
              setCameraSnapshotPreview(previewUrl);
              stopCamera();
            }
          }
        }
      }

      if (fileToUpload) {
        const fd = new FormData();
        fd.append('file', fileToUpload);
        fd.append('latitude', String(uLat));
        fd.append('longitude', String(uLon));
        fd.append('user_latitude', String(uLat));
        fd.append('user_longitude', String(uLon));
        fd.append('travel_mode', routeTravelMode);
        fd.append('alert_phone', sosAlertPhone.trim() || '+919110816100');
        if (userSituation === 'trapped_no_exit') {
          fd.append('trapped_no_exit', 'true');
        }

        const res = await runEmergencyUpload(fd);
        setActiveResult(res);
        if (onIncidentAnalyzed) onIncidentAnalyzed(res);
        onChangeTab(userSituation === 'trapped_no_exit' ? 'routes' : 'map');
      } else {
        const res = await runEmergencyPipeline({
          latitude: uLat,
          longitude: uLon,
          user_latitude: uLat,
          user_longitude: uLon,
          source: detectionMethod === 'scenario' ? `demo_${scenarioChoice}` : 'live_sensor',
          travel_mode: routeTravelMode,
          alert_phone: sosAlertPhone.trim() || '+919110816100',
          trapped_no_exit: userSituation === 'trapped_no_exit',
        });
        setActiveResult(res);
        if (onIncidentAnalyzed) onIncidentAnalyzed(res);
        onChangeTab(userSituation === 'trapped_no_exit' ? 'routes' : 'map');
      }
    } catch (err: any) {
      alert(`Emergency Analysis notice: ${err.message || err}`);
    } finally {
      setAnalyzing(false);
    }
  };

  // Recalculate route
  const handleRecalculate = useCallback(async (
    modeOverride?: 'driving' | 'walking',
    originOverride?: [number, number]
  ) => {
    const modeToUse = modeOverride || routeTravelMode;
    setRecalculating(true);
    try {
      const uLat = originOverride ? originOverride[0] : geo.latitude || 12.9716;
      const uLon = originOverride ? originOverride[1] : geo.longitude || 77.5946;
      const incLat = activeResult?.emergency?.latitude || uLat;
      const incLon = activeResult?.emergency?.longitude || uLon;
      const recalc = await recalculateRoute({
        user_latitude: uLat,
        user_longitude: uLon,
        incident_latitude: incLat,
        incident_longitude: incLon,
        emergency_type: activeResult?.emergency?.emergency_type || 'fire',
        wind_direction_deg: activeResult?.weather?.wind_direction_deg,
        wind_speed_ms: activeResult?.weather?.wind_speed_ms,
        danger_radius_m: activeResult?.danger_zones?.immediate_danger_radius_m,
        danger_zones: activeResult?.danger_zones,
        travel_mode: modeToUse,
      });
      if (recalc?.routes) {
        setActiveResult((prev) =>
          prev
            ? {
                ...prev,
                routes: recalc.routes,
                primary_route: recalc.primary_route,
                routing_modes: recalc.routing_modes || prev.routing_modes,
                danger_zones: recalc.danger_zones || prev.danger_zones,
                reassessment_triggers: recalc.reassessment_triggers || prev.reassessment_triggers,
                reassessment_summary: recalc.reassessment_summary || prev.reassessment_summary,
                suppressed_jitter: recalc.suppressed_jitter || prev.suppressed_jitter,
                needs_reassessment:
                  Array.isArray(recalc.reassessment_triggers) && recalc.reassessment_triggers.length > 0
                    ? true
                    : prev.needs_reassessment,
              }
            : ({
                emergency: {
                  incident_id: 'SECTOR-ROUTE',
                  emergency_type: 'none',
                  severity: 'none',
                  risk_score: 0,
                  confidence: 0,
                  is_true_emergency: false,
                  latitude: incLat,
                  longitude: incLon,
                  source: 'route_recalculation',
                },
                reasoning_chain: [],
                alerts_dispatched: [],
                routes: recalc.routes,
                primary_route: recalc.primary_route,
                routing_modes: recalc.routing_modes,
                danger_zones: recalc.danger_zones,
                reassessment_triggers: recalc.reassessment_triggers || [],
                reassessment_summary: recalc.reassessment_summary,
                suppressed_jitter: recalc.suppressed_jitter || [],
                needs_reassessment:
                  Array.isArray(recalc.reassessment_triggers) && recalc.reassessment_triggers.length > 0,
              } as AgentGraphResult)
        );
      }
    } catch (e) {
      console.error(e);
    } finally {
      setRecalculating(false);
    }
  }, [
    routeTravelMode,
    geo.latitude,
    geo.longitude,
    activeResult?.emergency,
    activeResult?.danger_zones,
    activeResult?.weather,
    setActiveResult,
  ]);

  // Assistance submission
  const handleSubmitSos = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sosName || !sosContact || sosInFlightRef.current || sosSubmitting) return;
    sosInFlightRef.current = true;
    setSosSubmitting(true);
    try {
      const uLat = geo.latitude || 12.9716;
      const uLon = geo.longitude || 77.5946;
      const res = await submitAssistanceRequest({
        requester_name: sosName,
        contact: sosContact,
        alert_phone: sosAlertPhone.trim() || undefined,
        latitude: uLat,
        longitude: uLon,
        urgency: sosUrgency,
        category: sosCategory,
        people_count: Number(sosPeople),
        condition_notes: sosNotes,
      });
      setSosSubmittedId(res.id || 'REQ-REGISTERED');
      setSosDelivery(res.notification_delivery || null);
      setSosDeduplicated(Boolean(res.deduplicated));
      if (res.emergency_dial_number) {
        setSosDialNumber(res.emergency_dial_number);
      } else if (sosAlertPhone.trim()) {
        setSosDialNumber(sosAlertPhone.trim());
      }
    } catch (err: any) {
      alert(`Submission notice: ${err.message}`);
    } finally {
      sosInFlightRef.current = false;
      setSosSubmitting(false);
    }
  };

  // Field report submission
  const handleSubmitReport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!repDesc) return;
    try {
      const uLat = geo.latitude || 12.9716;
      const uLon = geo.longitude || 77.5946;
      const repRes = await submitCommunityReport({
        emergency_type: repType,
        description: repDesc,
        latitude: uLat,
        longitude: uLon,
        reported_by: 'Citizen via Public Safety Portal',
        alert_phone: sosAlertPhone.trim() || '+919110816100',
        trapped_no_exit: userSituation === 'trapped_no_exit',
      });
      if (repRes?.auto_sos) {
        setTrappedSosStatus({
          sosId: repRes.auto_sos.assistance_request_id || repRes.auto_sos.sos_id,
          targetPhone: repRes.emergency_dial_number || repRes.auto_sos.target_phone || '+919110816100',
          smsStatus: repRes.notification_delivery?.sms?.status,
          voiceStatus: repRes.notification_delivery?.voice_call?.status,
        });
      }
      setRepSubmitted(true);
      setTimeout(() => {
        setRepSubmitted(false);
        setShowReportForm(false);
        setRepDesc('');
      }, 4500);
    } catch (e) {
      console.error(e);
    }
  };

  // Route extraction & normalization
  const uOriginLat = geo.latitude || 12.9716;
  const uOriginLon = geo.longitude || 77.5946;

  const buildGoogleMapsDirUrl = (
    origLat: number,
    origLon: number,
    destLat: number,
    destLon: number,
    mode: 'driving' | 'walking' = routeTravelMode
  ) =>
    `https://www.google.com/maps/dir/?api=1&origin=${origLat.toFixed(6)},${origLon.toFixed(
      6
    )}&destination=${destLat.toFixed(6)},${destLon.toFixed(6)}&travelmode=${mode}`;

  const routes = activeResult?.routes || [];
  const matchesStrategy = (r: RouteItem, mode: 'mode_c' | 'mode_b' | 'mode_a') => {
    const s = (r.strategy || '').toLowerCase();
    const t = (r.route_type || '').toLowerCase();
    if (mode === 'mode_c') {
      return s.includes('future') || s.includes('mode_c') || t.includes('future') || t === 'alternative_2';
    }
    if (mode === 'mode_b') {
      return s.includes('current') || s.includes('mode_b') || t.includes('current') || t === 'alternative_1';
    }
    return s.includes('shortest') || s.includes('mode_a') || t.includes('shortest') || t === 'primary';
  };

  // Geospatial helpers for realistic road distances, nearest-safest resolution, and navigation
  const haversineMeters = (lat1: number, lon1: number, lat2: number, lon2: number): number => {
    const R = 6371000;
    const toRad = (deg: number) => (deg * Math.PI) / 180;
    const dLat = toRad(lat2 - lat1);
    const dLon = toRad(lon2 - lon1);
    const a =
      Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  };

  const compassBearing = (lat1: number, lon1: number, lat2: number, lon2: number): string => {
    const dLon = ((lon2 - lon1) * Math.PI) / 180;
    const rLat1 = (lat1 * Math.PI) / 180;
    const rLat2 = (lat2 * Math.PI) / 180;
    const y = Math.sin(dLon) * Math.cos(rLat2);
    const x = Math.cos(rLat1) * Math.sin(rLat2) - Math.sin(rLat1) * Math.cos(rLat2) * Math.cos(dLon);
    const deg = ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
    const dirs = ['North', 'Northeast', 'East', 'Southeast', 'South', 'Southwest', 'West', 'Northwest'];
    return dirs[Math.round(deg / 45) % 8];
  };

  const rawModeC =
    activeResult?.routing_modes?.mode_c_future_scenario || routes.find((r) => matchesStrategy(r, 'mode_c'));
  const rawModeB =
    activeResult?.routing_modes?.mode_b_current_risk || routes.find((r) => matchesStrategy(r, 'mode_b'));
  const rawModeA =
    activeResult?.routing_modes?.mode_a_shortest || routes.find((r) => matchesStrategy(r, 'mode_a')) || routes[0];

  const speedMetersPerMin = routeTravelMode === 'walking' ? 80 : 466.7; // ~4.8 km/h walk, ~28 km/h urban drive

  const ensureRouteCorridor = (
    raw: RouteItem | undefined,
    mode: 'mode_c' | 'mode_b' | 'mode_a',
    fallbackDest: { name: string; lat: number; lon: number; score: number; exposureWhenIncident: number; status: 'SAFE' | 'CAUTION' | 'UNSAFE' }
  ): RouteItem => {
    const destLat =
      raw?.destination_lat || raw?.path_coordinates?.[raw.path_coordinates.length - 1]?.[0] || fallbackDest.lat;
    const destLon =
      raw?.destination_lon || raw?.path_coordinates?.[raw.path_coordinates.length - 1]?.[1] || fallbackDest.lon;

    const roadFactor =
      routeTravelMode === 'walking'
        ? mode === 'mode_c'
          ? 1.24
          : mode === 'mode_b'
          ? 1.20
          : 1.15
        : mode === 'mode_c'
        ? 1.32
        : mode === 'mode_b'
        ? 1.27
        : 1.22;

    const dLat = destLat - uOriginLat;
    const dLon = destLon - uOriginLon;
    const perpScale = mode === 'mode_c' ? 0.16 : mode === 'mode_b' ? -0.10 : 0.03;

    let coords: [number, number][];
    if (raw?.path_coordinates && raw.path_coordinates.length >= 2) {
      coords = raw.path_coordinates.map((pt) => [pt[0], pt[1]] as [number, number]);
      if (haversineMeters(coords[0][0], coords[0][1], uOriginLat, uOriginLon) > 50) {
        coords.unshift([uOriginLat, uOriginLon]);
      }
      const last = coords[coords.length - 1];
      if (haversineMeters(last[0], last[1], destLat, destLon) > 50) {
        coords.push([(last[0] + destLat) / 2, (last[1] + destLon) / 2]);
        coords.push([destLat, destLon]);
      }
    } else {
      const q1: [number, number] = [
        uOriginLat + dLat * 0.28 + dLon * perpScale * 0.7,
        uOriginLon + dLon * 0.28 - dLat * perpScale * 0.7,
      ];
      const mid: [number, number] = [
        uOriginLat + dLat * 0.54 + dLon * perpScale,
        uOriginLon + dLon * 0.54 - dLat * perpScale,
      ];
      const q3: [number, number] = [
        uOriginLat + dLat * 0.80 + dLon * perpScale * 0.5,
        uOriginLon + dLon * 0.80 - dLat * perpScale * 0.5,
      ];
      coords = [[uOriginLat, uOriginLon], q1, mid, q3, [destLat, destLon]];
    }

    const geodesicM = haversineMeters(uOriginLat, uOriginLon, destLat, destLon);
    let polylineM = 0;
    for (let i = 0; i < coords.length - 1; i++) {
      polylineM += haversineMeters(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1]);
    }

    const estimatedRoadM = Math.max(polylineM, geodesicM * roadFactor);
    const distanceM =
      raw?.distance_m && raw.distance_m >= geodesicM * 0.98
        ? raw.distance_m
        : Math.round(estimatedRoadM);

    const estimatedTimeMin =
      raw?.estimated_time_min &&
      raw.distance_m &&
      raw.distance_m >= geodesicM * 0.98 &&
      (raw.travel_mode || 'driving') === routeTravelMode
        ? raw.estimated_time_min
        : Math.max(0.5, Number((distanceM / speedMetersPerMin).toFixed(1)));

    const incActive = Boolean(activeResult?.emergency?.is_true_emergency);
    const incLat = activeResult?.emergency?.latitude;
    const incLon = activeResult?.emergency?.longitude;
    const zoneARadius = activeResult?.danger_zones?.immediate_danger_radius_m || 150;
    const zoneBRadius = activeResult?.danger_zones?.high_risk_radius_m || zoneARadius * 2.2;
    const plumePolygon =
      activeResult?.danger_zones?.downwind_cone?.polygon_coordinates ||
      activeResult?.danger_zones?.downwind_cone?.coordinates ||
      activeResult?.danger_zones?.plume_polygon_coordinates ||
      [];

    const isPointInPlume = (ptLat: number, ptLon: number): boolean => {
      if (plumePolygon.length < 3) return false;
      let inside = false;
      for (let i = 0, j = plumePolygon.length - 1; i < plumePolygon.length; j = i++) {
        const xi = plumePolygon[i][0];
        const yi = plumePolygon[i][1];
        const xj = plumePolygon[j][0];
        const yj = plumePolygon[j][1];
        const intersect =
          yi > ptLon !== yj > ptLon &&
          ptLat < ((xj - xi) * (ptLon - yi)) / (yj - yi + 1e-12) + xi;
        if (intersect) inside = !inside;
      }
      return inside;
    };

    let computedExposurePct = 0;
    let computedPlumeHit = false;
    if (incActive && incLat !== undefined && incLon !== undefined && coords.length > 1) {
      const checkPts = coords.slice(1);
      let weightedHits = 0;
      checkPts.forEach((pt) => {
        const distToInc = haversineMeters(pt[0], pt[1], incLat, incLon);
        const inPlume = isPointInPlume(pt[0], pt[1]);
        if (inPlume) computedPlumeHit = true;
        if (distToInc <= zoneARadius || inPlume) {
          weightedHits += 1.0;
        } else if (distToInc <= zoneBRadius) {
          weightedHits += 0.45;
        }
      });
      computedExposurePct = Math.round(Math.min(100, (weightedHits / checkPts.length) * 100));
    }

    const exposurePct =
      raw?.hazard_exposure_pct !== undefined && raw.hazard_exposure_pct !== null
        ? raw.hazard_exposure_pct
        : incActive
        ? Math.max(computedExposurePct, computedExposurePct > 0 ? computedExposurePct : fallbackDest.exposureWhenIncident)
        : 0;
    const downwindIntersect =
      raw?.downwind_plume_intersect !== undefined
        ? raw.downwind_plume_intersect
        : incActive
        ? computedPlumeHit
        : false;

    const safetyStatus: 'SAFE' | 'CAUTION' | 'UNSAFE' =
      exposurePct === 0 && !downwindIntersect
        ? 'SAFE'
        : raw?.safety_status || (exposurePct >= 20 || downwindIntersect ? 'UNSAFE' : 'CAUTION');

    return {
      id: raw?.id || mode,
      route_type: raw?.route_type || mode,
      strategy: raw?.strategy || mode,
      distance_m: distanceM,
      estimated_time_min: estimatedTimeMin,
      safety_status: safetyStatus,
      safety_score: raw?.safety_score ?? (exposurePct === 0 ? 95 : Math.max(20, Math.round(95 - exposurePct * 1.4))),
      destination_name: raw?.destination_name || fallbackDest.name,
      destination_lat: destLat,
      destination_lon: destLon,
      path_coordinates: coords,
      blocked_roads_avoided: raw?.blocked_roads_avoided || [],
      hazard_exposure_pct: exposurePct,
      downwind_plume_intersect: downwindIntersect,
      google_maps_url:
        raw?.google_maps_url && routeTravelMode === 'driving' && raw.distance_m && raw.distance_m >= geodesicM * 0.98
          ? raw.google_maps_url
          : buildGoogleMapsDirUrl(uOriginLat, uOriginLon, destLat, destLon, routeTravelMode),
    };
  };

  // Dynamically derive relative fallback destinations around user's real GPS + wind bearing
  const offsetLatLon = (lat: number, lon: number, bearingDeg: number, distM: number) => {
    const rEarth = 6371000;
    const delta = distM / rEarth;
    const theta = (bearingDeg * Math.PI) / 180;
    const phi1 = (lat * Math.PI) / 180;
    const lambda1 = (lon * Math.PI) / 180;
    const phi2 = Math.asin(
      Math.sin(phi1) * Math.cos(delta) + Math.cos(phi1) * Math.sin(delta) * Math.cos(theta)
    );
    const lambda2 =
      lambda1 +
      Math.atan2(
        Math.sin(theta) * Math.sin(delta) * Math.cos(phi1),
        Math.cos(delta) - Math.sin(phi1) * Math.sin(phi2)
      );
    return {
      lat: Number(((phi2 * 180) / Math.PI).toFixed(6)),
      lon: Number(((lambda2 * 180) / Math.PI).toFixed(6)),
    };
  };

  const downwindBearing = activeResult?.danger_zones?.downwind_bearing_deg ?? 225;
  const fallbackPointC = offsetLatLon(uOriginLat, uOriginLon, (downwindBearing + 180) % 360, 2250);
  const fallbackPointB = offsetLatLon(uOriginLat, uOriginLon, (downwindBearing + 90) % 360, 1750);
  const fallbackPointA = offsetLatLon(uOriginLat, uOriginLon, (downwindBearing + 15) % 360, 1250);

  const modeC = ensureRouteCorridor(rawModeC, 'mode_c', {
    name: 'Upwind Sector Assembly Shelter',
    lat: fallbackPointC.lat,
    lon: fallbackPointC.lon,
    score: 95,
    exposureWhenIncident: 0,
    status: 'SAFE',
  });
  const modeB = ensureRouteCorridor(rawModeB, 'mode_b', {
    name: 'Crosswind Civic Safe Point',
    lat: fallbackPointB.lat,
    lon: fallbackPointB.lon,
    score: 80,
    exposureWhenIncident: 8,
    status: 'CAUTION',
  });
  const modeA = ensureRouteCorridor(rawModeA, 'mode_a', {
    name: 'Nearest Sector Relief Post',
    lat: fallbackPointA.lat,
    lon: fallbackPointA.lon,
    score: 48,
    exposureWhenIncident: 26,
    status: 'UNSAFE',
  });

  const displayRoutes: RouteItem[] = [modeC, modeB, modeA];
  const hasBackendRoutes = routes.length > 0;
  const autoCalcKeyRef = useRef<string>('');

  // Auto-recalculate corridors bound to active emergency & current coordinates when viewing Safe Routes
  useEffect(() => {
    if (activeTab !== 'routes' || !activeResult?.emergency?.is_true_emergency || recalculating) {
      return;
    }
    const incId = activeResult.emergency.incident_id || 'active';
    const key = `${incId}:${uOriginLat.toFixed(3)}:${uOriginLon.toFixed(3)}:${routeTravelMode}`;
    const firstPt = activeResult.routes?.[0]?.path_coordinates?.[0];
    const originMovedFar = firstPt
      ? haversineMeters(firstPt[0], firstPt[1], uOriginLat, uOriginLon) > 250
      : true;
    if (autoCalcKeyRef.current !== key && (!activeResult.routes?.length || originMovedFar)) {
      autoCalcKeyRef.current = key;
      void handleRecalculate(routeTravelMode);
    }
  }, [activeTab, activeResult, uOriginLat, uOriginLon, routeTravelMode, recalculating, handleRecalculate]);

  // Dynamic "Nearest Safest Place" resolver across the EXACT same route objects rendered below
  const resolvedCandidates = (
    [
      { key: 'mode_c' as const, label: 'Mode C: Future-Scenario', route: modeC },
      { key: 'mode_b' as const, label: 'Mode B: Current-Risk', route: modeB },
      { key: 'mode_a' as const, label: 'Mode A: Shortest', route: modeA },
    ] as const
  ).map((entry) => {
    const r = entry.route;
    const exposurePct = r.hazard_exposure_pct ?? 0;
    const intersectsPlume = Boolean(r.downwind_plume_intersect);
    const isZeroExposureSafe = exposurePct === 0 && !intersectsPlume;

    return {
      ...entry,
      exposurePct,
      intersectsPlume,
      isZeroExposureSafe,
    };
  });

  const zeroExposureSafe = resolvedCandidates
    .filter((c) => c.isZeroExposureSafe)
    .sort((a, b) => a.route.distance_m - b.route.distance_m || b.route.safety_score - a.route.safety_score);

  const hasZeroExposureOption = zeroExposureSafe.length > 0;
  const lowestExposureFallback = [...resolvedCandidates].sort(
    (a, b) =>
      a.exposurePct - b.exposurePct ||
      b.route.safety_score - a.route.safety_score ||
      a.route.distance_m - b.route.distance_m
  );

  const nearestSafest = hasZeroExposureOption ? zeroExposureSafe[0] : lowestExposureFallback[0];

  const closerRiskyAlternative = resolvedCandidates.find(
    (c) =>
      c.key !== nearestSafest.key &&
      c.route.distance_m < nearestSafest.route.distance_m &&
      c.exposurePct > nearestSafest.exposurePct
  );
  const nearestSafestReason = hasZeroExposureOption
    ? closerRiskyAlternative
      ? `Selected over closer ${closerRiskyAlternative.route.destination_name} (${closerRiskyAlternative.exposurePct}% hazard exposure) — delivers 0% exposure at ${(nearestSafest.route.distance_m / 1000).toFixed(2)} km.`
      : `Shortest verified 0%-exposure corridor (${(nearestSafest.route.distance_m / 1000).toFixed(2)} km, ~${nearestSafest.route.estimated_time_min.toFixed(1)} min) clear of active hazard zones.`
    : `No 0%-exposure path is available; ${nearestSafest.route.destination_name} offers the lowest estimated exposure (${nearestSafest.exposurePct}%). Follow on-scene responder instructions.`;

  const activeStrategy = isNavigating && navStrategy ? navStrategy : selectedRouteStrategy;
  const currentRoute =
    activeStrategy === 'mode_c' ? modeC : activeStrategy === 'mode_b' ? modeB : modeA;

  // Build corridor checkpoints (sampled up to 7 clean waypoints from Origin -> Safe Destination)
  const navCheckpoints = (() => {
    const pts = currentRoute.path_coordinates;
    if (!pts || pts.length < 2) {
      return [
        {
          index: 0,
          label: 'Origin',
          instruction: `Start at ${uOriginLat.toFixed(4)}, ${uOriginLon.toFixed(4)}`,
          coord: [uOriginLat, uOriginLon] as [number, number],
        },
        {
          index: 1,
          label: currentRoute.destination_name,
          instruction: `Arrive at ${currentRoute.destination_name}`,
          coord: [currentRoute.destination_lat, currentRoute.destination_lon] as [number, number],
        },
      ];
    }

    const maxSteps = 7;
    const sampled: [number, number][] = [];
    if (pts.length <= maxSteps) {
      sampled.push(...pts);
    } else {
      for (let i = 0; i < maxSteps - 1; i++) {
        const idx = Math.round((i / (maxSteps - 1)) * (pts.length - 1));
        sampled.push(pts[idx]);
      }
      sampled.push(pts[pts.length - 1]);
    }

    return sampled.map((pt, idx) => {
      const isStart = idx === 0;
      const isEnd = idx === sampled.length - 1;
      const nextPt = !isEnd ? sampled[idx + 1] : pt;
      const segM = !isEnd ? haversineMeters(pt[0], pt[1], nextPt[0], nextPt[1]) : 0;
      const bearing = !isEnd ? compassBearing(pt[0], pt[1], nextPt[0], nextPt[1]) : '';
      return {
        index: idx,
        label: isStart ? 'Origin' : isEnd ? currentRoute.destination_name : `Checkpoint ${idx}`,
        instruction: isEnd
          ? `Arrived at ${currentRoute.destination_name} (${currentRoute.destination_lat.toFixed(4)}, ${currentRoute.destination_lon.toFixed(4)})`
          : `Head ${bearing} toward ${idx + 1 === sampled.length - 1 ? currentRoute.destination_name : `Checkpoint ${idx + 1}`} (${
              segM >= 1000 ? `${(segM / 1000).toFixed(2)} km` : `${Math.round(segM)} m`
            })`,
        coord: pt,
      };
    });
  })();

  const clampedStepIndex = Math.min(navStepIndex, Math.max(0, navCheckpoints.length - 1));
  const activeStep = navCheckpoints[clampedStepIndex];
  const activePosition: [number, number] = isNavigating
    ? liveNavCoords || activeStep.coord
    : [uOriginLat, uOriginLon];

  // Live remaining distance & ETA scaled to the road-graph distance
  const remainingDistanceM = (() => {
    if (!isNavigating) return currentRoute.distance_m;
    if (clampedStepIndex >= navCheckpoints.length - 1 && !liveNavCoords) return 0;
    if (liveNavCoords) {
      const straightRem = haversineMeters(
        liveNavCoords[0],
        liveNavCoords[1],
        currentRoute.destination_lat,
        currentRoute.destination_lon
      );
      return Math.round(straightRem * 1.25);
    }
    let totalChord = 0;
    let remainingChord = 0;
    for (let i = 0; i < navCheckpoints.length - 1; i++) {
      const a = navCheckpoints[i].coord;
      const b = navCheckpoints[i + 1].coord;
      const seg = haversineMeters(a[0], a[1], b[0], b[1]);
      totalChord += seg;
      if (i >= clampedStepIndex) {
        remainingChord += seg;
      }
    }
    if (totalChord <= 0) return currentRoute.distance_m;
    return Math.round(currentRoute.distance_m * (remainingChord / totalChord));
  })();

  const remainingEtaMin =
    remainingDistanceM <= 15
      ? 0
      : currentRoute.distance_m > 0
      ? (remainingDistanceM / currentRoute.distance_m) * currentRoute.estimated_time_min ||
        remainingDistanceM / speedMetersPerMin
      : remainingDistanceM / speedMetersPerMin;

  const liveGoogleMapsUrl = buildGoogleMapsDirUrl(
    activePosition[0],
    activePosition[1],
    currentRoute.destination_lat,
    currentRoute.destination_lon,
    routeTravelMode
  );

  const startInAppNavigation = useCallback(
    (strategy: 'mode_c' | 'mode_b' | 'mode_a') => {
      setSelectedRouteStrategy(strategy);
      setNavStrategy(strategy);
      setNavStepIndex(0);
      setLiveNavCoords(null);
      setDemoProgressActive(false);
      setNavStatusNote(null);
      lastReassessedPosRef.current = [uOriginLat, uOriginLon];
      setIsNavigating(true);
    },
    [uOriginLat, uOriginLon]
  );

  const stopInAppNavigation = useCallback(() => {
    setIsNavigating(false);
    setDemoProgressActive(false);
    setLiveNavCoords(null);
    setNavStatusNote(null);
    if (gpsWatchIdRef.current !== null && typeof navigator !== 'undefined' && navigator.geolocation) {
      navigator.geolocation.clearWatch(gpsWatchIdRef.current);
      gpsWatchIdRef.current = null;
    }
  }, []);

  // Auto-select nearest safest corridor when routes arrive (if not currently navigating)
  useEffect(() => {
    if (!isNavigating && hasBackendRoutes) {
      setSelectedRouteStrategy(nearestSafest.key);
    }
  }, [hasBackendRoutes, nearestSafest.key, isNavigating]);

  // Stop active navigation cleanly if user leaves Safe Routes tab
  useEffect(() => {
    if (activeTab !== 'routes' && isNavigating) {
      stopInAppNavigation();
    }
  }, [activeTab, isNavigating, stopInAppNavigation]);

  // Real device GPS watcher while navigating + >=150m reassessment trigger
  useEffect(() => {
    if (!isNavigating || typeof navigator === 'undefined' || !navigator.geolocation?.watchPosition) {
      return;
    }

    const watchId = navigator.geolocation.watchPosition(
      (pos) => {
        const lat = pos.coords.latitude;
        const lon = pos.coords.longitude;
        setLiveNavCoords([lat, lon]);

        const prevOrigin = lastReassessedPosRef.current;
        if (prevOrigin) {
          const movedM = haversineMeters(prevOrigin[0], prevOrigin[1], lat, lon);
          if (movedM >= 150) {
            lastReassessedPosRef.current = [lat, lon];
            setNavStatusNote(`Moved ${Math.round(movedM)}m — recalculating corridor from live GPS`);
            void handleRecalculate(routeTravelMode, [lat, lon]);
          }
        }
      },
      () => {
        // Silent fallback to checkpoint navigation if GPS stream unavailable
      },
      { enableHighAccuracy: true, maximumAge: 3000, timeout: 10000 }
    );
    gpsWatchIdRef.current = watchId;

    return () => {
      navigator.geolocation.clearWatch(watchId);
      gpsWatchIdRef.current = null;
    };
  }, [isNavigating, routeTravelMode, handleRecalculate]);

  // Optional smooth demo progression along corridor checkpoints
  useEffect(() => {
    if (!isNavigating || !demoProgressActive) return;
    const timer = setInterval(() => {
      setLiveNavCoords(null);
      setNavStepIndex((prev) => {
        if (prev >= navCheckpoints.length - 1) {
          setDemoProgressActive(false);
          return prev;
        }
        return prev + 1;
      });
    }, 2200);
    return () => clearInterval(timer);
  }, [isNavigating, demoProgressActive, navCheckpoints.length]);

  const severity = activeResult?.emergency?.severity || 'none';
  const isEmergency = activeResult?.emergency?.is_true_emergency ?? false;

  const renderTeamResponseCard = () => {
    if (!incidentTracking || (!isEmergency && !liveEscalation?.triggered)) return null;

    const responderUpdates = [...(incidentTracking.timeline || [])]
      .filter((t) =>
        ['acknowledged', 'assigned', 'en_route', 'on_scene', 'resolved', 'escalated'].includes(
          String(t.stage || '').toLowerCase()
        )
      )
      .reverse();
    const latestUpdate = responderUpdates[0];
    const order = ['detected', 'verified', 'notified', 'acknowledged', 'assigned', 'en_route', 'on_scene', 'resolved'];
    const curIdx = order.indexOf(String(incidentTracking.response_status || 'notified').toLowerCase());

    return (
      <div className="civic-card p-5 border-l-[3px] border-l-emerald-600 space-y-3.5 animate-in fade-in duration-150">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 flex items-center justify-center shrink-0">
              <CheckCircle2 className="w-4 h-4" />
            </div>
            <div>
              <h3 className="font-bold tracking-tight text-slate-900 text-sm">
                Emergency Team Response &amp; Messages
              </h3>
              <p className="text-[11px] font-mono text-slate-500">
                Incident {incidentTracking.incident_id} · {incidentTracking.assigned_department || 'Command Desk'}
              </p>
            </div>
          </div>

          <span
            className={`px-2.5 py-1 rounded-full font-mono text-[10px] font-bold uppercase border ${
              incidentTracking.acknowledged_by
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                : 'bg-amber-50 text-amber-800 border-amber-200 animate-pulse'
            }`}
          >
            {String(incidentTracking.response_status || 'notified').replace(/_/g, ' ')}
          </span>
        </div>

        {/* 5-Stage Progress Strip */}
        <div className="grid grid-cols-5 gap-1.5 text-[10px] font-mono text-center">
          {(['notified', 'acknowledged', 'assigned', 'en_route', 'resolved'] as const).map((step, sIdx) => {
            const reached = curIdx >= order.indexOf(step);
            return (
              <div
                key={step}
                className={`px-1 py-1.5 rounded-lg border ${
                  reached
                    ? 'bg-emerald-50 border-emerald-300 text-emerald-800 font-bold'
                    : 'bg-slate-50 border-slate-200 text-slate-400'
                }`}
              >
                {sIdx + 1}. {step.replace('_', ' ')}
              </div>
            );
          })}
        </div>

        {/* Responder Message / Acknowledgement Box */}
        {latestUpdate ? (
          <div className="p-3 rounded-xl bg-emerald-50/70 border border-emerald-200 space-y-1 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-bold text-emerald-900">
                Message from {latestUpdate.agent_name || incidentTracking.acknowledged_by || 'Emergency Team'}
              </span>
              <span className="font-mono text-[10px] text-emerald-700">
                {latestUpdate.timestamp ? new Date(latestUpdate.timestamp).toLocaleTimeString() : 'Live'}
              </span>
            </div>
            <p className="text-emerald-950 font-medium leading-relaxed">
              {latestUpdate.description || latestUpdate.event_title}
            </p>
            {incidentTracking.assigned_team && (
              <div className="text-[11px] font-mono text-emerald-800 pt-0.5">
                Assigned Unit: <strong>{incidentTracking.assigned_team}</strong>
              </div>
            )}
          </div>
        ) : (
          <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200 text-xs text-amber-900">
            Alert sent to Command Desk ({incidentTracking.assigned_department || 'Emergency Dispatch'}). Awaiting responder acknowledgement and message...
          </div>
        )}

        {/* Older responder updates if multiple exist */}
        {responderUpdates.length > 1 && (
          <div className="space-y-1 pt-1 border-t border-slate-100 max-h-28 overflow-y-auto">
            {responderUpdates.slice(1, 4).map((upd, idx) => (
              <div key={idx} className="flex items-center justify-between gap-2 text-[11px] text-slate-600">
                <span className="truncate">
                  <strong className="text-slate-800">{upd.event_title}:</strong> {upd.description}
                </span>
                <span className="font-mono text-[10px] text-slate-400 shrink-0">
                  {upd.timestamp ? new Date(upd.timestamp).toLocaleTimeString() : ''}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="min-h-[calc(100vh-3.5rem)] px-4 sm:px-6 lg:px-8 py-6 max-w-[1440px] mx-auto space-y-6">
      {/* Persistent off-screen video element keeps always-on live camera scanning across all tabs */}
      <video
        ref={bgVideoRef}
        autoPlay
        playsInline
        muted
        className="fixed bottom-0 right-0 w-px h-px opacity-0 pointer-events-none"
      />

      {/* Unified Tactical Always-On Live Monitor Bar */}
      <div className="bg-gradient-to-r from-[#090F1D] via-[#0F172A] to-[#13203D] text-white px-4 py-3 rounded-2xl border border-slate-800 shadow-md flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <span
            className={`inline-flex items-center gap-1.5 font-mono text-[11px] font-semibold px-2.5 py-1 rounded-full border ${
              cameraStream
                ? 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30'
                : cameraLoading
                ? 'bg-amber-500/15 text-amber-300 border-amber-400/30'
                : 'bg-slate-800 text-slate-300 border-slate-700'
            }`}
          >
            <span
              className={`w-2 h-2 rounded-full ${
                cameraStream
                  ? 'bg-emerald-400 animate-pulse'
                  : cameraLoading
                  ? 'bg-amber-400 animate-pulse'
                  : 'bg-slate-400'
              }`}
            />
            <span>
              {cameraStream
                ? 'LIVE CAMERA · ALWAYS ON'
                : cameraLoading
                ? 'STARTING CAMERA...'
                : cameraPausedByUser
                ? 'CAMERA PAUSED'
                : 'CAMERA STANDBY'}
            </span>
          </span>

          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white/5 border border-white/10 font-mono text-[11px] text-slate-200 tabular-nums">
            <Users className="w-3.5 h-3.5 text-sky-400" />
            <span>
              People:{' '}
              <strong className="text-white">
                {cameraStream && liveFrameDetections !== null
                  ? liveFrameDetections.person_count
                  : '—'}
              </strong>
            </span>
          </span>

          {cameraStream && liveFrameDetections && liveFrameDetections.detections.length > 0 && (
            <div className="flex flex-wrap items-center gap-1">
              {Array.from(
                new Set(
                  liveFrameDetections.detections.map((d) =>
                    d.label.toLowerCase().replace(/\s+/g, '_')
                  )
                )
              )
                .slice(0, 5)
                .map((lbl) => {
                  const isHaz = (liveFrameDetections.hazard_cues || []).includes(lbl);
                  return (
                    <span
                      key={lbl}
                      className={`text-[10px] font-mono font-semibold px-2 py-0.5 rounded-md border ${
                        isHaz
                          ? 'bg-rose-500/20 text-rose-200 border-rose-400/40'
                          : 'bg-sky-500/15 text-sky-200 border-sky-400/25'
                      }`}
                    >
                      {lbl.replace(/_/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase())}
                    </span>
                  );
                })}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <span className="hidden xl:inline-flex items-center gap-1.5 text-[11px] text-slate-300/80 pr-2 border-r border-white/10">
            <ShieldCheck className="w-3.5 h-3.5 text-amber-400" />
            <span>Decision-support aid · Follow responder directives</span>
          </span>
          <span className="text-[11px] font-mono text-slate-300 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white/5 border border-white/10">
            <Phone className="w-3 h-3 text-emerald-400" />
            <span>Auto Alert: <strong className="text-white">{sosAlertPhone.trim() || '+919110816100'}</strong></span>
          </span>
          {cameraStream ? (
            <button
              type="button"
              onClick={handleCloseCamera}
              className="py-1.5 px-3 rounded-lg bg-white/10 hover:bg-white/20 text-white text-[11px] font-semibold border border-white/15 transition-colors"
            >
              Pause Camera
            </button>
          ) : (
            <button
              type="button"
              onClick={() => void openCamera()}
              disabled={cameraLoading}
              className="py-1.5 px-3 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-[11px] font-semibold shadow-sm transition-colors disabled:opacity-60"
            >
              {cameraLoading ? 'Starting...' : 'Resume Camera'}
            </button>
          )}
        </div>
      </div>

      {/* Persistent Auto-Escalated Hazard Banner when browsing other tabs */}
      {liveEscalation && activeTab !== 'report' && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 border-l-4 border-l-rose-600 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 text-xs">
            <span className="w-2.5 h-2.5 rounded-full bg-rose-600 animate-pulse shrink-0" />
            <div>
              <span className="font-bold text-rose-900">
                {liveEscalation.verification_status === 'REJECTED'
                  ? `VERIFICATION REJECTED · ${(liveEscalation.hazard_type || 'cue').toUpperCase()}`
                  : `AUTO-RESPONSE ACTIVE · ${(liveEscalation.hazard_type || 'hazard').toUpperCase()} (${liveEscalation.verification_status || 'CONFIRMED'})`}
              </span>
              <span className="block text-[11px] font-mono text-rose-800">
                Incident {liveEscalation.incident_id}
                {liveEscalation.assigned_unit?.station_name
                  ? ` · Unit: ${liveEscalation.assigned_unit.station_name} (${Math.round(liveEscalation.assigned_unit.distance_m || 0)}m)`
                  : ''}{' '}
                · Target {liveEscalation.target_phone || '+919110816100'} · SMS:{' '}
                {liveEscalation.notification_delivery?.sms?.status || 'NOT_CONFIGURED'} · Call:{' '}
                {liveEscalation.notification_delivery?.voice_call?.status || 'NOT_CONFIGURED'}
              </span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <a
              href={`tel:${(liveEscalation.target_phone || sosAlertPhone || '+919110816100').replace(/[^\d+]/g, '')}`}
              className="py-1.5 px-3 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <Phone className="w-3.5 h-3.5" />
              <span>Call Emergency</span>
            </a>
            <button
              type="button"
              onClick={() => onChangeTab('report')}
              className="py-1.5 px-3 rounded-lg bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold border border-slate-200"
            >
              View Live Feed
            </button>
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* VIEW 1: REPORT & THREAT DETECTION                                     */}
      {/* ==================================================================== */}
      {activeTab === 'report' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 animate-in fade-in duration-150">
          {/* Left Column: Location & Ingestion */}
          <div className="lg:col-span-6 space-y-6">
            {/* Real Device Location Card */}
            <div className="civic-card p-5 space-y-4">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-xl bg-blue-50 border border-blue-100 text-[#1D4ED8] flex items-center justify-center">
                    <MapPin className="w-4 h-4" />
                  </div>
                  <div>
                    <h3 className="font-bold tracking-tight text-slate-900 text-sm">Incident Location</h3>
                    <p className="text-xs text-slate-500">Device GPS telemetry or sector coordinates</p>
                  </div>
                </div>

                <span
                  className={`inline-flex items-center gap-1.5 text-[11px] font-mono px-2.5 py-1 rounded-full font-semibold border ${
                    geo.latitude
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                      : 'bg-slate-50 text-slate-500 border-slate-200'
                  }`}
                >
                  <span className={`w-1.5 h-1.5 rounded-full ${geo.latitude ? 'bg-emerald-500 animate-pulse' : 'bg-slate-400'}`} />
                  <span>{geo.latitude ? 'GPS Active' : 'Standby'}</span>
                </span>
              </div>

              {/* Tabular Coordinates Readout */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-slate-50/80 p-3 rounded-lg border border-slate-200/80 font-mono text-xs tabular-nums">
                <div>
                  <span className="text-[11px] font-sans font-semibold uppercase tracking-wider text-slate-500 block">Latitude</span>
                  <span className="font-semibold text-slate-900 text-[13px]">
                    {geo.latitude ? geo.latitude.toFixed(5) : '—'}
                  </span>
                </div>
                <div>
                  <span className="text-[11px] font-sans font-semibold uppercase tracking-wider text-slate-500 block">Longitude</span>
                  <span className="font-semibold text-slate-900 text-[13px]">
                    {geo.longitude ? geo.longitude.toFixed(5) : '—'}
                  </span>
                </div>
                <div>
                  <span className="text-[11px] font-sans font-semibold uppercase tracking-wider text-slate-500 block">Accuracy</span>
                  <span className={`font-semibold ${geo.accuracy_m ? 'text-emerald-700' : 'text-slate-400'}`}>
                    {geo.accuracy_m ? `±${Math.round(geo.accuracy_m)}m` : '—'}
                  </span>
                </div>
                <div>
                  <span className="text-[11px] font-sans font-semibold uppercase tracking-wider text-slate-500 block">Timestamp</span>
                  <span className="text-slate-700 text-[11px]">
                    {geo.captured_at ? new Date(geo.captured_at).toLocaleTimeString() : '—'}
                  </span>
                </div>
              </div>

              {/* Error Callout if permission denied */}
              {geo.error && (
                <div className="p-3 rounded-lg bg-white border border-slate-200 border-l-[3px] border-l-amber-500 text-xs text-slate-800 flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
                  <div className="space-y-0.5">
                    <span className="font-semibold block">{geo.error}</span>
                    <span className="text-slate-500 text-[11px] block">
                      Use manual coordinates or select a preset sector below.
                    </span>
                  </div>
                </div>
              )}

              {/* Primary Location Action Buttons */}
              <div className="flex flex-wrap items-center gap-2.5 pt-0.5">
                <button
                  type="button"
                  onClick={geo.acquirePosition}
                  disabled={geo.loading}
                  className="flex-1 py-2.5 px-4 rounded-lg bg-[#1D4ED8] hover:bg-blue-800 text-white font-semibold text-xs transition-all duration-150 ease-out flex items-center justify-center gap-2 disabled:opacity-60"
                >
                  {geo.loading ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>Acquiring GPS...</span>
                    </>
                  ) : (
                    <>
                      <MapPin className="w-3.5 h-3.5" />
                      <span>{geo.latitude ? 'Refresh GPS' : 'Use Live Location'}</span>
                    </>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => setShowManualModal(!showManualModal)}
                  className="py-2.5 px-3.5 rounded-lg bg-white hover:bg-slate-50 text-slate-700 font-semibold text-xs border border-slate-200 transition-colors duration-150 flex items-center gap-1.5"
                >
                  <Edit3 className="w-3.5 h-3.5 text-slate-500" />
                  <span>Manual Entry</span>
                </button>
              </div>

              {/* Manual Location Dialog Drawer */}
              {showManualModal && (
                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3 animate-in fade-in duration-150">
                  <div className="text-xs font-bold text-slate-800">Custom Geographic Coordinates</div>
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div>
                      <label className="block text-slate-600 mb-1 font-medium text-[11px]">Latitude</label>
                      <input
                        type="number"
                        step="0.0001"
                        value={manualLat}
                        onChange={(e) => setManualLat(e.target.value)}
                        className="w-full p-2.5 rounded-lg bg-white border border-slate-300 text-slate-900 font-mono text-xs focus:border-blue-500 outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-slate-600 mb-1 font-medium text-[11px]">Longitude</label>
                      <input
                        type="number"
                        step="0.0001"
                        value={manualLon}
                        onChange={(e) => setManualLon(e.target.value)}
                        className="w-full p-2.5 rounded-lg bg-white border border-slate-300 text-slate-900 font-mono text-xs focus:border-blue-500 outline-none"
                      />
                    </div>
                  </div>

                  <div>
                    <span className="block text-slate-500 text-[11px] mb-1 font-medium">Quick Presets</span>
                    <div className="flex flex-wrap gap-1.5">
                      {PRESET_LOCATIONS.map((loc) => (
                        <button
                          key={loc.name}
                          type="button"
                          onClick={() => {
                            setManualLat(String(loc.lat));
                            setManualLon(String(loc.lon));
                            setManualLabel(loc.name);
                            geo.setManualPosition(loc.lat, loc.lon, loc.name);
                          }}
                          className="px-2.5 py-1 rounded-md bg-white hover:bg-slate-100 text-slate-700 border border-slate-200 text-[11px]"
                        >
                          {loc.name}
                        </button>
                      ))}
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={() => {
                      geo.setManualPosition(parseFloat(manualLat), parseFloat(manualLon), manualLabel);
                      setShowManualModal(false);
                    }}
                    className="w-full py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-medium text-xs transition-colors"
                  >
                    Apply Coordinates
                  </button>
                </div>
              )}
            </div>

            {/* Hazard Ingestion Deck */}
            <div className="civic-card p-5 space-y-4">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-xl bg-slate-900 text-sky-400 flex items-center justify-center shadow-xs">
                    <Camera className="w-4 h-4" />
                  </div>
                  <div>
                    <h3 className="font-bold tracking-tight text-slate-900 text-sm">Visual Threat Detection</h3>
                    <p className="text-xs text-slate-500">YOLOv11 &amp; computer vision hazard verification</p>
                  </div>
                </div>
                <span className="text-[10px] font-mono font-semibold uppercase tracking-wider text-blue-700 border border-blue-200 bg-blue-50 px-2.5 py-1 rounded-full">
                  Vision Engine
                </span>
              </div>

              {/* Method selector */}
              <div className="grid grid-cols-3 gap-2 text-xs font-medium">
                <button
                  type="button"
                  onClick={() => setDetectionMethod('upload')}
                  className={`p-3 rounded-lg border text-center transition-all duration-150 ease-out flex flex-col items-center justify-center gap-1 ${
                    detectionMethod === 'upload'
                      ? 'bg-white border-[#1D4ED8] ring-1 ring-[#1D4ED8]/20 text-slate-900 font-semibold'
                      : 'bg-slate-50/60 border-slate-200 text-slate-600 hover:bg-white hover:border-slate-300'
                  }`}
                >
                  <Upload className={`w-4 h-4 ${detectionMethod === 'upload' ? 'text-[#1D4ED8]' : 'text-slate-500'}`} />
                  <span>Upload Media</span>
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setDetectionMethod('camera');
                    if (!cameraStream && !cameraSnapshotPreview) {
                      void openCamera();
                    }
                  }}
                  className={`p-3 rounded-lg border text-center transition-all duration-150 ease-out flex flex-col items-center justify-center gap-1 ${
                    detectionMethod === 'camera'
                      ? 'bg-white border-[#1D4ED8] ring-1 ring-[#1D4ED8]/20 text-slate-900 font-semibold'
                      : 'bg-slate-50/60 border-slate-200 text-slate-600 hover:bg-white hover:border-slate-300'
                  }`}
                >
                  <Camera className={`w-4 h-4 ${detectionMethod === 'camera' ? 'text-[#1D4ED8]' : 'text-slate-500'}`} />
                  <span>Live Optical Camera</span>
                  <span className="text-[10px] font-mono px-1.5 py-0 rounded bg-slate-100 text-slate-700 border border-slate-200 tabular-nums">
                    People:{' '}
                    {(cameraStream || cameraSnapshotPreview) &&
                    liveFrameDetections !== null &&
                    liveDetectStatus === 'active'
                      ? liveFrameDetections.detections.filter((d) => {
                          const lbl = d.label.toLowerCase();
                          return lbl === 'person' || lbl === 'pedestrian';
                        }).length
                      : '—'}
                  </span>
                </button>

                <button
                  type="button"
                  onClick={() => setDetectionMethod('scenario')}
                  className={`p-3 rounded-lg border text-center transition-all duration-150 ease-out flex flex-col items-center justify-center gap-1 ${
                    detectionMethod === 'scenario'
                      ? 'bg-white border-[#1D4ED8] ring-1 ring-[#1D4ED8]/20 text-slate-900 font-semibold'
                      : 'bg-slate-50/60 border-slate-200 text-slate-600 hover:bg-white hover:border-slate-300'
                  }`}
                >
                  <Radio className={`w-4 h-4 ${detectionMethod === 'scenario' ? 'text-[#1D4ED8]' : 'text-slate-500'}`} />
                  <span>Test Scenario</span>
                </button>
              </div>

              {/* Upload Dropzone */}
              {detectionMethod === 'upload' && (
                <div className="space-y-3">
                  <label className="block border border-dashed border-slate-300 hover:border-[#1D4ED8] rounded-lg p-5 text-center cursor-pointer transition-colors duration-150 bg-slate-50/70 hover:bg-slate-50 group">
                    <input type="file" accept="image/*,video/*" onChange={handleFileChange} className="hidden" />
                    <Upload className="w-6 h-6 text-slate-400 group-hover:text-[#1D4ED8] mx-auto mb-1.5 transition-colors" />
                    <span className="text-xs font-semibold text-slate-800 block">
                      {selectedFile ? selectedFile.name : 'Select or drop visual media (JPEG, PNG, MP4)'}
                    </span>
                    <span className="text-[11px] text-slate-500 block mt-0.5">Maximum payload size: 25 MB</span>
                  </label>

                  {filePreview && (
                    <div className="relative rounded-lg overflow-hidden border border-slate-200 bg-[#0B1120]">
                      {selectedFile?.type.startsWith('video/') ? (
                        <video src={filePreview} controls muted className="w-full aspect-video object-contain" />
                      ) : (
                        <img src={filePreview} alt="Upload Preview" className="w-full aspect-video object-contain" />
                      )}
                      <span className="absolute bottom-2 left-2 px-2 py-0.5 rounded bg-slate-900/90 border border-slate-700 text-[10px] font-mono text-slate-100">
                        {selectedFile?.type.startsWith('video/') ? 'VIDEO STAGED · KEYFRAME AI SCAN' : 'MEDIA STAGED'}
                      </span>
                    </div>
                  )}
                </div>
              )}

              {/* Camera mode — Precision Optical Viewport */}
              {detectionMethod === 'camera' && (
                <div className="p-4 rounded-lg bg-slate-50/80 border border-slate-200/90 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Camera className="w-4 h-4 text-[#0F172A]" />
                      <span className="text-[11px] uppercase tracking-wider text-slate-700 font-semibold">
                        Optical Sensor Feed
                      </span>
                    </div>
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-mono px-2 py-0.5 rounded bg-white text-slate-700 border border-slate-200 font-medium">
                      <span
                        className={`w-1.5 h-1.5 rounded-full ${
                          cameraStream
                            ? 'bg-emerald-500 animate-pulse'
                            : cameraSnapshotPreview
                            ? 'bg-[#1D4ED8]'
                            : cameraLoading
                            ? 'bg-amber-500 animate-pulse'
                            : 'bg-slate-400'
                        }`}
                      />
                      <span>
                        {cameraStream
                          ? 'LIVE'
                          : cameraSnapshotPreview
                          ? 'SNAPSHOT'
                          : cameraLoading
                          ? 'INIT'
                          : 'STANDBY'}
                      </span>
                    </span>
                  </div>

                  {/* Instrument-style Live People Count & Hazard Readout */}
                  <div className="p-3 rounded-lg bg-white border border-slate-200/90 border-l-[3px] border-l-[#1D4ED8] space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <div className="w-7 h-7 rounded-md bg-slate-100 border border-slate-200 flex items-center justify-center">
                          <Users className="w-3.5 h-3.5 text-[#0F172A]" />
                        </div>
                        <div>
                          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                            People Detected
                          </div>
                          <div className="text-base font-bold font-mono text-slate-900 tabular-nums leading-tight">
                            {(cameraStream || cameraSnapshotPreview) &&
                            liveFrameDetections !== null &&
                            liveDetectStatus === 'active'
                              ? `People Detected: ${
                                  liveFrameDetections.detections.filter((d) => {
                                    const lbl = d.label.toLowerCase();
                                    return lbl === 'person' || lbl === 'pedestrian';
                                  }).length
                                }`
                              : 'People Detected: —'}
                          </div>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        {liveDetectStatus === 'scanning' && (cameraStream || cameraSnapshotPreview) && (
                          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200">
                            Scanning frame...
                          </span>
                        )}
                        {liveFrameDetections?.hazard_cues &&
                          liveFrameDetections.hazard_cues.length > 0 &&
                          liveFrameDetections.hazard_cues.map((cue) => (
                            <span
                              key={cue}
                              className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200"
                            >
                              {cue === 'fire'
                                ? 'Fire'
                                : cue === 'smoke'
                                ? 'Smoke'
                                : cue.replace(/_/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase())}
                            </span>
                          ))}
                        {liveFrameDetections?.detections &&
                          Array.from(
                            new Set(
                              liveFrameDetections.detections
                                .map((d) => d.label.toLowerCase().replace(/\s+/g, '_'))
                                .filter(
                                  (lbl) =>
                                    lbl !== 'person' &&
                                    lbl !== 'pedestrian' &&
                                    !(liveFrameDetections.hazard_cues || []).includes(lbl)
                                )
                            )
                          )
                            .slice(0, 6)
                            .map((objLbl) => (
                              <span
                                key={objLbl}
                                className="text-[10px] font-mono font-medium px-2 py-0.5 rounded bg-sky-50 text-sky-700 border border-sky-200"
                              >
                                {objLbl.replace(/_/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase())}
                              </span>
                            ))}
                      </div>
                    </div>

                    <p className="text-[11px] text-slate-500">
                      Preliminary visual presence cues for human review only (no injury inferred). Fire/smoke cues escalate automatically to{' '}
                      <span className="font-mono font-semibold text-slate-700">
                        {sosAlertPhone.trim() || '+919110816100'}
                      </span>
                      .
                    </p>

                    {liveDetectError && (cameraStream || cameraSnapshotPreview) && (
                      <p className="text-[11px] text-amber-700 font-medium">{liveDetectError}</p>
                    )}
                  </div>

                  {liveEscalation && (
                    <div className="p-3.5 rounded-xl bg-rose-50/85 border border-rose-200 border-l-[3px] border-l-rose-600 space-y-2.5 text-left">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="w-2 h-2 rounded-full bg-rose-600 animate-pulse" />
                          <span className="text-xs font-bold text-rose-900">
                            {liveEscalation.verification_status === 'REJECTED'
                              ? `Verification Agent Rejected · ${(liveEscalation.hazard_type || 'cue').toUpperCase()}`
                              : `Automated Response Active · ${(liveEscalation.hazard_type || 'hazard').toUpperCase()}`}
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span
                            className={`text-[10px] font-mono px-2 py-0.5 rounded border font-semibold ${
                              liveEscalation.verification_status === 'CONFIRMED'
                                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                                : liveEscalation.verification_status === 'REJECTED'
                                ? 'bg-slate-100 border-slate-200 text-slate-700'
                                : 'bg-amber-50 border-amber-200 text-amber-800'
                            }`}
                          >
                            Verify: {liveEscalation.verification_status || 'CONFIRMED'}
                          </span>
                          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-white border border-rose-200 text-rose-800 font-semibold">
                            {liveEscalation.cooldown_active
                              ? `Cooldown Guard (${liveEscalation.cooldown_remaining_sec ?? 90}s)`
                              : `Risk ${Math.round(liveEscalation.risk_score || 0)}/100`}
                          </span>
                        </div>
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px] font-mono text-slate-700">
                        <div>
                          Incident: <span className="font-semibold text-slate-900">{liveEscalation.incident_id}</span>
                        </div>
                        <div>
                          Auto-SOS: <span className="font-semibold text-slate-900">{liveEscalation.assistance_request_id || 'N/A'}</span>
                        </div>
                        {liveEscalation.assigned_unit?.station_name && (
                          <div className="sm:col-span-2 bg-white/80 px-2.5 py-1.5 rounded-lg border border-rose-200/80">
                            Nearby Dispatched:{' '}
                            <span className="font-semibold text-slate-900">
                              {liveEscalation.assigned_unit.station_name}
                            </span>{' '}
                            ({liveEscalation.assigned_unit.unit_type} ·{' '}
                            {liveEscalation.assigned_unit.distance_m
                              ? `${Math.round(liveEscalation.assigned_unit.distance_m)}m away`
                              : 'dispatched'}
                            )
                          </div>
                        )}
                        <div className="sm:col-span-2 flex flex-wrap items-center justify-between gap-2">
                          <span>
                            Department:{' '}
                            <span className="font-semibold text-slate-900">
                              {liveEscalation.department ||
                                liveEscalation.notification_delivery?.department ||
                                'Emergency Response Dispatch'}
                            </span>
                          </span>
                          <span>
                            Target:{' '}
                            <span className="font-semibold text-emerald-700">
                              {liveEscalation.target_phone || '+919110816100'}
                            </span>
                          </span>
                        </div>
                        <div>
                          SMS:{' '}
                          <span
                            className={`font-semibold ${
                              liveEscalation.notification_delivery?.sms?.status === 'SENT'
                                ? 'text-emerald-700'
                                : liveEscalation.notification_delivery?.sms?.status === 'SIMULATED'
                                ? 'text-blue-700'
                                : liveEscalation.notification_delivery?.sms?.status === 'FAILED'
                                ? 'text-rose-700'
                                : 'text-amber-800'
                            }`}
                          >
                            {liveEscalation.notification_delivery?.sms?.status || 'NOT_CONFIGURED'}
                          </span>
                        </div>
                        <div>
                          WhatsApp:{' '}
                          <span
                            className={`font-semibold ${
                              liveEscalation.notification_delivery?.whatsapp?.status === 'SENT'
                                ? 'text-emerald-700'
                                : liveEscalation.notification_delivery?.whatsapp?.status === 'SIMULATED'
                                ? 'text-blue-700'
                                : liveEscalation.notification_delivery?.whatsapp?.status === 'FAILED'
                                ? 'text-rose-700'
                                : 'text-amber-800'
                            }`}
                          >
                            {liveEscalation.notification_delivery?.whatsapp?.status || 'NOT_CONFIGURED'}
                          </span>
                        </div>
                        <div className="sm:col-span-2">
                          Voice Call:{' '}
                          <span
                            className={`font-semibold ${
                              liveEscalation.notification_delivery?.voice_call?.status === 'SENT'
                                ? 'text-emerald-700'
                                : liveEscalation.notification_delivery?.voice_call?.status === 'SIMULATED'
                                ? 'text-blue-700'
                                : liveEscalation.notification_delivery?.voice_call?.status === 'FAILED'
                                ? 'text-rose-700'
                                : 'text-amber-800'
                            }`}
                          >
                            {liveEscalation.notification_delivery?.voice_call?.status || 'NOT_CONFIGURED'}
                          </span>
                          {liveEscalation.evidence_url && (
                            <span className="ml-3 text-emerald-700 font-semibold">· Evidence Snapshot Attached</span>
                          )}
                        </div>
                      </div>

                      {incidentTracking && (
                        <div className="p-2.5 rounded-lg bg-white border border-slate-200 space-y-1.5 text-[11px]">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-bold text-slate-900 uppercase font-mono">
                              Response Progress: {String(incidentTracking.response_status || 'notified').replace(/_/g, ' ')}
                            </span>
                            {incidentTracking.acknowledged_by ? (
                              <span className="text-emerald-700 font-semibold">
                                Acknowledged by {incidentTracking.acknowledged_by}
                              </span>
                            ) : (
                              <span className="text-amber-700 font-semibold">
                                Awaiting Team Acknowledgement
                              </span>
                            )}
                          </div>
                          <div className="grid grid-cols-5 gap-1 pt-0.5 text-[10px] font-mono text-center">
                            {(['notified', 'acknowledged', 'assigned', 'en_route', 'resolved'] as const).map((step, sIdx) => {
                              const order = ['detected', 'verified', 'notified', 'acknowledged', 'assigned', 'en_route', 'on_scene', 'resolved'];
                              const curIdx = order.indexOf(String(incidentTracking.response_status || 'notified').toLowerCase());
                              const stepIdx = order.indexOf(step);
                              const reached = curIdx >= stepIdx;
                              return (
                                <div
                                  key={step}
                                  className={`px-1 py-1 rounded border ${
                                    reached
                                      ? 'bg-emerald-50 border-emerald-300 text-emerald-800 font-bold'
                                      : 'bg-slate-50 border-slate-200 text-slate-400'
                                  }`}
                                >
                                  {sIdx + 1}. {step.replace('_', ' ')}
                                </div>
                              );
                            })}
                          </div>
                          {incidentTracking.assigned_team && (
                            <div className="text-slate-700 font-medium">
                              Assigned Team: <span className="font-semibold text-slate-900">{incidentTracking.assigned_team}</span>
                            </div>
                          )}
                        </div>
                      )}

                      {liveEscalation.notification_delivery?.sms?.status === 'NOT_CONFIGURED' && (
                        <p className="text-[11px] text-amber-800 bg-white/80 px-2.5 py-1.5 rounded border border-amber-200">
                          Alert target{' '}
                          <span className="font-mono font-semibold">{liveEscalation.target_phone || '+919110816100'}</span> is configured and SOS is queued in Command Desk; configure Twilio SID/Token/From on the backend for live external carrier delivery.
                        </p>
                      )}

                      <div className="flex flex-wrap items-center gap-2 pt-0.5">
                        <a
                          href={`tel:${(liveEscalation.target_phone || sosAlertPhone || '+919110816100').replace(/[^\d+]/g, '')}`}
                          className="py-1.5 px-3 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors duration-150"
                        >
                          <Phone className="w-3.5 h-3.5" />
                          <span>Call {liveEscalation.target_phone || '+919110816100'}</span>
                        </a>
                        {userSituation === 'trapped_no_exit' ? (
                          <button
                            type="button"
                            onClick={() => onChangeTab('routes')}
                            className="py-1.5 px-3 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors duration-150"
                          >
                            <Shield className="w-3.5 h-3.5" />
                            <span>Trapped Survival Steps</span>
                          </button>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => onChangeTab('routes')}
                              className="py-1.5 px-3 rounded-lg bg-[#1D4ED8] hover:bg-blue-800 text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors duration-150"
                            >
                              <Navigation className="w-3.5 h-3.5" />
                              <span>Evacuate · Safe Routes</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                void handleTriggerTrappedEmergency();
                                onChangeTab('routes');
                              }}
                              className="py-1.5 px-3 rounded-lg bg-white hover:bg-rose-50 text-rose-700 text-xs font-semibold border border-rose-300 inline-flex items-center gap-1.5 transition-colors duration-150"
                            >
                              <AlertTriangle className="w-3.5 h-3.5" />
                              <span>Trapped · No Exit</span>
                            </button>
                          </>
                        )}
                        <button
                          type="button"
                          onClick={() => onChangeTab('map')}
                          className="py-1.5 px-3 rounded-lg bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold border border-slate-200 inline-flex items-center gap-1.5 transition-colors duration-150"
                        >
                          <MapPin className="w-3.5 h-3.5 text-rose-600" />
                          <span>View Hazard Map</span>
                        </button>
                      </div>
                    </div>
                  )}

                  {cameraError && (
                    <div className="p-3 rounded-lg bg-white border border-slate-200 border-l-[3px] border-l-amber-500 text-xs text-slate-800 flex items-start gap-2 text-left">
                      <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
                      <span>{cameraError}</span>
                    </div>
                  )}

                  {cameraSnapshotPreview ? (
                    <div className="space-y-3">
                      <div className="relative rounded-lg overflow-hidden border border-slate-800 bg-[#0B1120]">
                        <img
                          src={cameraSnapshotPreview}
                          alt="Captured Snapshot Preview"
                          onLoad={() => drawCameraOverlay(liveFrameDetections)}
                          className="w-full aspect-video object-contain bg-[#0B1120]"
                        />
                        <canvas
                          ref={overlayCanvasRef}
                          className="pointer-events-none absolute inset-0 w-full h-full"
                        />
                        {/* Subtle optical corner reticles */}
                        <span className="pointer-events-none absolute top-2 left-2 w-2.5 h-2.5 border-t border-l border-white/40" />
                        <span className="pointer-events-none absolute top-2 right-2 w-2.5 h-2.5 border-t border-r border-white/40" />
                        <span className="pointer-events-none absolute bottom-2 left-2 w-2.5 h-2.5 border-b border-l border-white/40" />
                        <span className="pointer-events-none absolute bottom-2 right-2 w-2.5 h-2.5 border-b border-r border-white/40" />
                        <span className="absolute bottom-2 left-4 px-2 py-0.5 rounded bg-slate-900/90 border border-slate-700 text-[10px] font-mono text-slate-100">
                          snapshot.jpg · LOCKED
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={handleRetakeSnapshot}
                          className="flex-1 py-2 px-3 rounded-lg bg-[#1D4ED8] hover:bg-blue-800 text-white font-semibold text-xs transition-colors duration-150 flex items-center justify-center gap-1.5"
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                          <span>Retake Frame</span>
                        </button>
                        <button
                          type="button"
                          onClick={handleCloseCamera}
                          className="py-2 px-3 rounded-lg bg-white hover:bg-slate-100 text-slate-700 font-semibold text-xs border border-slate-200 transition-colors duration-150 flex items-center justify-center gap-1.5"
                        >
                          <X className="w-3.5 h-3.5" />
                          <span>Close Camera</span>
                        </button>
                      </div>
                    </div>
                  ) : cameraStream ? (
                    <div className="space-y-3">
                      <div className="relative rounded-lg overflow-hidden border border-slate-800 bg-[#0B1120]">
                        <video
                          ref={videoRef}
                          autoPlay
                          playsInline
                          muted
                          className="w-full aspect-video object-contain bg-[#0B1120]"
                        />
                        <canvas
                          ref={overlayCanvasRef}
                          className="pointer-events-none absolute inset-0 w-full h-full"
                        />
                        <span className="pointer-events-none absolute top-2 left-2 w-2.5 h-2.5 border-t border-l border-white/40" />
                        <span className="pointer-events-none absolute top-2 right-2 w-2.5 h-2.5 border-t border-r border-white/40" />
                        <span className="pointer-events-none absolute bottom-2 left-2 w-2.5 h-2.5 border-b border-l border-white/40" />
                        <span className="pointer-events-none absolute bottom-2 right-2 w-2.5 h-2.5 border-b border-r border-white/40" />
                        <span className="absolute top-2.5 left-3.5 px-2.5 py-1 rounded-full bg-slate-950/85 backdrop-blur-sm border border-white/15 text-[10px] font-mono font-semibold text-emerald-300 flex items-center gap-1.5">
                          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                          OPTICAL LIVE · YOLOv11
                        </span>
                        <span className="absolute top-2.5 right-3.5 px-2.5 py-1 rounded-full bg-slate-950/85 backdrop-blur-sm border border-white/15 text-[10px] font-mono font-semibold text-sky-200 tabular-nums">
                          People: {liveFrameDetections !== null ? liveFrameDetections.person_count : '—'}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={handleCaptureSnapshot}
                          className="flex-1 py-2.5 px-3 rounded-xl bg-[#0F172A] hover:bg-slate-800 text-white font-semibold text-xs shadow-xs transition-colors duration-150 flex items-center justify-center gap-1.5"
                        >
                          <Camera className="w-3.5 h-3.5" />
                          <span>Capture Frame</span>
                        </button>
                        <button
                          type="button"
                          onClick={handleCloseCamera}
                          className="py-2.5 px-3.5 rounded-xl bg-white hover:bg-slate-100 text-slate-700 font-semibold text-xs border border-slate-200 transition-colors duration-150 flex items-center justify-center gap-1.5"
                        >
                          <X className="w-3.5 h-3.5" />
                          <span>Pause Camera</span>
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="py-5 text-center space-y-3 bg-white rounded-lg border border-dashed border-slate-300">
                      <p className="text-xs text-slate-500 max-w-xs mx-auto">
                        Stream live frames for automated people count and hazard box detection.
                      </p>
                      <button
                        type="button"
                        onClick={() => void openCamera()}
                        disabled={cameraLoading}
                        className="py-2 px-4 rounded-lg bg-[#0F172A] hover:bg-slate-800 text-white font-semibold text-xs transition-colors duration-150 inline-flex items-center justify-center gap-2 disabled:opacity-60"
                      >
                        {cameraLoading ? (
                          <>
                            <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                            <span>Initializing Camera...</span>
                          </>
                        ) : (
                          <>
                            <Camera className="w-3.5 h-3.5" />
                            <span>Activate Camera</span>
                          </>
                        )}
                      </button>
                    </div>
                  )}
                </div>
              )}

              {/* Scenarios mode */}
              {detectionMethod === 'scenario' && (
                <div className="grid grid-cols-3 gap-2.5">
                  {(
                    [
                      { id: 'fire', label: 'Fire Hazard', icon: Flame },
                      { id: 'flood', label: 'Flood Surge', icon: Wind },
                      { id: 'collision', label: 'Collision', icon: AlertTriangle },
                    ] as const
                  ).map((sc) => {
                    const Icon = sc.icon;
                    const active = scenarioChoice === sc.id;
                    return (
                      <button
                        key={sc.id}
                        type="button"
                        onClick={() => {
                          setScenarioChoice(sc.id);
                          setSelectedFile(null);
                        }}
                        className={`p-3 rounded-lg border text-center text-xs transition-all duration-150 flex flex-col items-center gap-1.5 ${
                          active
                            ? 'bg-white border-[#1D4ED8] border-l-[3px] border-l-[#1D4ED8] text-slate-900 font-semibold ring-1 ring-[#1D4ED8]/15'
                            : 'bg-slate-50/70 border-slate-200 text-slate-600 hover:bg-white hover:border-slate-300 font-medium'
                        }`}
                      >
                        <Icon className={`w-4 h-4 ${active ? 'text-[#1D4ED8]' : 'text-slate-500'}`} />
                        <span>{sc.label}</span>
                      </button>
                    );
                  })}
                </div>
              )}

              {/* Quick Exit Status Selector (Evacuate vs Trapped / No Safe Exit) */}
              <div className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-lg bg-slate-50 border border-slate-200/80 text-xs">
                <span className="font-semibold text-slate-700">Exit Status:</span>
                <div className="inline-flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setUserSituation('evacuate')}
                    className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
                      userSituation === 'evacuate'
                        ? 'bg-emerald-600 text-white'
                        : 'bg-white text-slate-700 border border-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    Can Evacuate
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleTriggerTrappedEmergency()}
                    className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
                      userSituation === 'trapped_no_exit'
                        ? 'bg-rose-600 text-white'
                        : 'bg-white text-rose-700 border border-rose-200 hover:bg-rose-50'
                    }`}
                  >
                    Trapped · No Exit (SOS)
                  </button>
                </div>
              </div>

              {/* Primary Threat Analysis CTA */}
              <button
                type="button"
                onClick={handleAnalyze}
                disabled={analyzing}
                className="w-full py-3 px-4 rounded-xl bg-gradient-to-r from-[#0F172A] via-slate-800 to-[#1E3A8A] hover:from-slate-800 hover:to-[#1D4ED8] text-white font-semibold text-xs uppercase tracking-wider shadow-sm flex items-center justify-center gap-2 transition-all duration-150 disabled:opacity-50"
              >
                {analyzing ? (
                  <>
                    <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    <span>Running Multi-Agent Verification...</span>
                  </>
                ) : (
                  <>
                    <Flame className="w-3.5 h-3.5 text-amber-400" />
                    <span>Run Real-Time AI Threat Detection</span>
                  </>
                )}
              </button>

              {/* Field Observation Trigger */}
              <div className="text-center pt-1 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setShowReportForm(!showReportForm)}
                  className="text-xs text-slate-500 hover:text-slate-800 font-medium inline-flex items-center gap-1"
                >
                  <span>Submit community ground report instead</span>
                  <ArrowRight className="w-3 h-3" />
                </button>
              </div>

              {/* Community Ground Report Sub-Form */}
              {showReportForm && (
                <form
                  onSubmit={handleSubmitReport}
                  className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3 animate-in fade-in duration-150"
                >
                  <div className="text-xs font-bold text-slate-800">Ground Observation Notice</div>
                  <div className="grid grid-cols-2 gap-2">
                    <select
                      value={repType}
                      onChange={(e) => setRepType(e.target.value)}
                      className="p-2 rounded-lg bg-white border border-slate-300 text-slate-800 text-xs"
                    >
                      <option value="smoke">Smoke Plume</option>
                      <option value="flood">Water Accumulation</option>
                      <option value="road_blocked">Fallen Tree / Blockage</option>
                      <option value="accident">Traffic Collision</option>
                    </select>
                    <input
                      type="text"
                      placeholder="Brief note..."
                      value={repDesc}
                      onChange={(e) => setRepDesc(e.target.value)}
                      className="p-2 rounded-lg bg-white border border-slate-300 text-slate-800 text-xs"
                      required
                    />
                  </div>
                  <button
                    type="submit"
                    className="w-full py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium"
                  >
                    {repSubmitted
                      ? `Report Queued (Unverified) · Auto-SOS Sent to ${trappedSosStatus?.targetPhone || '+919110816100'} ✓`
                      : 'Submit Hazard Report & Alert'}
                  </button>
                  {repSubmitted && trappedSosStatus?.smsStatus && (
                    <p className="text-[11px] font-mono text-slate-600">
                      SOS Ref: {trappedSosStatus.sosId || 'QUEUED'} · SMS: {trappedSosStatus.smsStatus} · Call: {trappedSosStatus.voiceStatus}
                    </p>
                  )}
                </form>
              )}
            </div>
          </div>

          {/* Right Column: Live Team Messages & Mini Map Preview */}
          <div className="lg:col-span-6 space-y-6 lg:sticky lg:top-20 lg:self-start">
            {renderTeamResponseCard()}

            <div className="civic-card p-5 sm:p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-xl bg-emerald-50 border border-emerald-200/80 text-emerald-700 flex items-center justify-center">
                    <Compass className="w-4 h-4" />
                  </div>
                  <div>
                    <h3 className="font-bold tracking-tight text-slate-900 text-sm">Geospatial Sector View</h3>
                    <p className="text-xs text-slate-500">Live coordinates &amp; hazard overlays on OpenStreetMap</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onChangeTab('map')}
                  className="py-1.5 px-3 rounded-lg bg-blue-50 hover:bg-blue-100 text-[#1D4ED8] border border-blue-200/80 text-xs font-semibold flex items-center gap-1.5 transition-colors"
                >
                  <span>Open Full Map</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>

              <div className="rounded-xl overflow-hidden border border-slate-200/90 shadow-inner">
                <IncidentMap
                  userLocation={{
                    latitude: geo.latitude || 12.9716,
                    longitude: geo.longitude || 77.5946,
                    accuracy_m: geo.accuracy_m,
                    source: geo.source,
                    captured_at: geo.captured_at || undefined,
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
                  dangerZones={
                    activeResult?.emergency?.is_true_emergency ? activeResult?.danger_zones : undefined
                  }
                  routes={activeResult?.emergency?.is_true_emergency ? activeResult?.routes : []}
                  activeRouteId={currentRoute?.id}
                  height="520px"
                  isLightMode={true}
                />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* VIEW 2: ALERTS & HAZARD MAP                                          */}
      {/* ==================================================================== */}
      {activeTab === 'map' && (
        <div className="space-y-6 animate-in fade-in duration-150">
          {/* Safety Status Hero Strip */}
          <div
            className={`p-5 rounded-xl border border-slate-200/90 bg-white shadow-xs flex flex-wrap items-center justify-between gap-4 border-l-[3px] ${
              isEmergency ? 'border-l-rose-600' : 'border-l-emerald-600'
            }`}
          >
            <div className="flex items-center gap-3.5">
              <div
                className={`w-10 h-10 rounded-lg border flex items-center justify-center shrink-0 ${
                  isEmergency
                    ? 'bg-rose-50 border-rose-200 text-rose-600'
                    : 'bg-emerald-50 border-emerald-200 text-emerald-600'
                }`}
              >
                {isEmergency ? <AlertTriangle className="w-5 h-5" /> : <ShieldCheck className="w-5 h-5" />}
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`text-[11px] uppercase font-mono font-semibold px-2 py-0.5 rounded border ${
                      isEmergency
                        ? 'bg-rose-50 text-rose-700 border-rose-200'
                        : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    }`}
                  >
                    {isEmergency ? `${severity.toUpperCase()} HAZARD CONFIRMED` : 'ALL CLEAR / NORMAL'}
                  </span>
                  {activeResult?.verification_status && (
                    <span
                      className={`text-[11px] uppercase font-mono font-semibold px-2 py-0.5 rounded border ${
                        activeResult.verification_status === 'CONFIRMED'
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                          : activeResult.verification_status === 'UNCONFIRMED'
                          ? 'bg-amber-50 text-amber-800 border-amber-200'
                          : 'bg-slate-100 text-slate-700 border-slate-200'
                      }`}
                    >
                      Verify: {activeResult.verification_status}
                    </span>
                  )}
                  {activeResult?.auto_sos?.target_phone && (
                    <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-800 border border-slate-200">
                      Auto-SOS → {activeResult.auto_sos.target_phone} (SMS: {activeResult.auto_sos.notification_delivery?.sms?.status || 'QUEUED'} · WA: {activeResult.auto_sos.notification_delivery?.whatsapp?.status || 'NOT_CONFIGURED'})
                    </span>
                  )}
                  {incidentTracking?.assigned_department && (
                    <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-blue-50 text-blue-800 border border-blue-200 font-semibold">
                      Dept: {incidentTracking.assigned_department}
                    </span>
                  )}
                  {incidentTracking?.response_status && isEmergency && (
                    <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200 font-semibold uppercase">
                      Team Status: {incidentTracking.response_status.replace(/_/g, ' ')}
                    </span>
                  )}
                  {activeResult?.weather?.source && (
                    <span className="text-[11px] text-slate-500 font-mono">· {activeResult.weather.source}</span>
                  )}
                </div>
                <h2 className="text-lg font-semibold tracking-tight text-slate-900 mt-1">
                  {isEmergency
                    ? `Active ${activeResult?.emergency?.emergency_type?.replace(/_/g, ' ').toUpperCase()} Incident`
                    : 'No Active Hazards Detected in Sector'}
                </h2>
                <p className="text-xs text-slate-600 max-w-2xl mt-0.5">
                  {activeResult?.emergency?.reasoning ||
                    'Computer vision and meteorological telemetry confirm normal baseline conditions.'}
                </p>
              </div>
            </div>

            {/* Tabular Telemetry Readout */}
            <div className="flex items-center gap-5 bg-slate-50/80 py-2.5 px-4 rounded-lg border border-slate-200/80 font-mono text-xs tabular-nums">
              <div>
                <span className="text-[10px] font-sans font-semibold text-slate-500 block uppercase tracking-wider">Risk Score</span>
                <span className="font-semibold text-slate-900 text-sm">
                  {Math.round(activeResult?.emergency?.risk_score || 0)}/100
                </span>
              </div>
              <div className="w-[1px] h-7 bg-slate-200" />
              <div>
                <span className="text-[10px] font-sans font-semibold text-slate-500 block uppercase tracking-wider">Danger Core</span>
                <span className="font-semibold text-slate-900 text-sm">
                  {Math.round(activeResult?.danger_zones?.immediate_danger_radius_m || 150)}m
                </span>
              </div>
              <div className="w-[1px] h-7 bg-slate-200" />
              <div>
                <span className="text-[10px] font-sans font-semibold text-slate-500 block uppercase tracking-wider">Wind</span>
                <span className="font-semibold text-slate-900 text-sm">
                  {activeResult?.weather?.wind_speed_ms?.toFixed(1) || '3.2'} m/s
                </span>
              </div>
            </div>
          </div>

          {renderTeamResponseCard()}

          {/* Full Centerpiece Map Viewport */}
          <div className="bg-white p-5 rounded-xl border border-slate-200/90 shadow-xs space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-semibold tracking-tight text-slate-900 text-sm">
                  Hazard Propagation &amp; Sector Map
                </h3>
                <p className="text-xs text-slate-500">
                  Concentric Zones A/B/C, downwind plume dispersion, and projected spread envelopes
                </p>
              </div>
              <button
                type="button"
                onClick={() => onChangeTab('routes')}
                className="py-2 px-3.5 rounded-lg bg-[#1D4ED8] hover:bg-blue-800 text-white font-semibold text-xs flex items-center gap-1.5 transition-colors duration-150"
              >
                <span>Compare Safe Routes</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>

            <IncidentMap
              userLocation={{
                latitude: geo.latitude || 12.9716,
                longitude: geo.longitude || 77.5946,
                accuracy_m: geo.accuracy_m,
                source: geo.source,
                captured_at: geo.captured_at || undefined,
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
              routes={activeResult?.emergency?.is_true_emergency ? activeResult?.routes : []}
              activeRouteId={currentRoute?.id}
              scenarios={activeResult?.emergency?.is_true_emergency ? activeResult?.scenarios : undefined}
              satelliteContext={activeResult?.satellite}
              height="620px"
              isLightMode={true}
            />
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* VIEW 3: SAFE EVACUATION ROUTES                                       */}
      {/* ==================================================================== */}
      {activeTab === 'routes' && (
        <div className="space-y-6 animate-in fade-in duration-200">
          {/* Page Header & Single-Row Responsive Control Toolbar */}
          <div className="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200/90 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 transition-all duration-200 ease-out">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900">
                  Safe Evacuation Corridors
                </h2>
                <span
                  className={`text-[11px] font-mono px-2.5 py-0.5 rounded-full font-semibold border ${
                    hasBackendRoutes
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                      : 'bg-slate-100 text-slate-600 border-slate-200'
                  }`}
                >
                  {hasBackendRoutes ? 'Live Calculated Corridors' : 'Sector Baseline Preview'}
                </span>
              </div>
              <p className="text-[13px] text-slate-500">
                Compare hazard-aware corridors, lock onto the nearest safest shelter, or launch active step-by-step guidance.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5 shrink-0">
              {/* Travel Mode Segmented Toggle */}
              <div className="inline-flex items-center bg-slate-100 p-1 rounded-xl border border-slate-200 text-xs font-medium">
                <button
                  type="button"
                  onClick={() => {
                    setRouteTravelMode('driving');
                    if (hasBackendRoutes) void handleRecalculate('driving');
                  }}
                  className={`px-3 py-1.5 rounded-lg transition-all duration-150 ease-out ${
                    routeTravelMode === 'driving'
                      ? 'bg-white text-blue-700 font-semibold shadow-sm'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Driving
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setRouteTravelMode('walking');
                    if (hasBackendRoutes) void handleRecalculate('walking');
                  }}
                  className={`px-3 py-1.5 rounded-lg transition-all duration-150 ease-out ${
                    routeTravelMode === 'walking'
                      ? 'bg-white text-blue-700 font-semibold shadow-sm'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Walking
                </button>
              </div>

              <button
                type="button"
                onClick={() => void handleRecalculate()}
                disabled={recalculating}
                className="py-2 px-3.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold border border-slate-300 flex items-center gap-1.5 transition-all duration-150 ease-out disabled:opacity-60"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${recalculating ? 'animate-spin' : ''}`} />
                <span>{recalculating ? 'Recalculating...' : 'Recalculate Routes'}</span>
              </button>

              {isNavigating ? (
                <button
                  type="button"
                  onClick={stopInAppNavigation}
                  className="py-2 px-4 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-semibold text-xs flex items-center gap-1.5 transition-all duration-150 ease-out shadow-sm"
                >
                  <Square className="w-3.5 h-3.5" />
                  <span>Stop Navigation</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => startInAppNavigation(activeStrategy)}
                  className="py-2 px-4 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs flex items-center gap-1.5 transition-all duration-150 ease-out shadow-sm"
                >
                  <Navigation className="w-3.5 h-3.5" />
                  <span>Start Navigation</span>
                </button>
              )}
            </div>
          </div>

          {/* Occupant Situation Switch: Evacuate vs Trapped / No Safe Exit */}
          <div className="bg-white p-4 rounded-xl border border-slate-200/90 shadow-xs flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="space-y-0.5">
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Your Current Exit Status
              </div>
              <p className="text-xs text-slate-700">
                {userSituation === 'trapped_no_exit'
                  ? 'Trapped mode active: Do not enter hazardous smoke or fire corridors. Immediate SOS & survival steps prioritized.'
                  : 'Safe exit mode active: Follow the highlighted hazard-avoiding evacuation corridor below.'}
              </p>
            </div>
            <div className="inline-flex items-center bg-slate-100 p-1 rounded-xl border border-slate-200 text-xs font-semibold shrink-0">
              <button
                type="button"
                onClick={() => setUserSituation('evacuate')}
                className={`px-3 py-1.5 rounded-lg transition-colors duration-150 ${
                  userSituation === 'evacuate'
                    ? 'bg-emerald-600 text-white shadow-xs'
                    : 'text-slate-700 hover:text-slate-900'
                }`}
              >
                Can Evacuate (Safe Exit)
              </button>
              <button
                type="button"
                onClick={() => void handleTriggerTrappedEmergency()}
                disabled={trappedSosSubmitting}
                className={`px-3 py-1.5 rounded-lg transition-colors duration-150 ${
                  userSituation === 'trapped_no_exit'
                    ? 'bg-rose-600 text-white shadow-xs'
                    : 'text-rose-700 hover:bg-rose-50'
                }`}
              >
                {trappedSosSubmitting ? 'Sending Trapped SOS...' : 'Trapped · No Safe Exit'}
              </button>
            </div>
          </div>

          {userSituation === 'trapped_no_exit' ? (
            <div className="bg-rose-50/90 p-5 sm:p-6 rounded-2xl border border-rose-300 border-l-[4px] border-l-rose-600 shadow-xs space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-1">
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded bg-rose-600 text-white font-mono text-[11px] font-bold uppercase">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    <span>Trapped Inside Hazard · Shelter-in-Place Survival Protocol</span>
                  </span>
                  <h3 className="text-lg font-bold text-rose-950">
                    Do Not Attempt Hazardous Corridor Exit — Rescue Alert Prioritized
                  </h3>
                  <p className="text-xs text-rose-900">
                    If fire, dense smoke, or structural blockage seals every doorway or stairwell, stay inside a sealable room, call emergency dispatch immediately, and follow these survival steps.
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <a
                    href={`tel:${(sosAlertPhone.trim() || sosDialNumber || '+919110816100').replace(/[^\d+]/g, '')}`}
                    className="py-2.5 px-4 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs inline-flex items-center gap-2 shadow-sm"
                  >
                    <Phone className="w-4 h-4" />
                    <span>Call Alert Number ({sosAlertPhone.trim() || '+919110816100'})</span>
                  </a>
                  <a
                    href="tel:112"
                    className="py-2.5 px-3.5 rounded-xl bg-white hover:bg-slate-50 text-rose-800 border border-rose-300 font-bold text-xs inline-flex items-center gap-1.5"
                  >
                    <Phone className="w-3.5 h-3.5" />
                    <span>Call 112</span>
                  </a>
                </div>
              </div>

              {(trappedSosStatus || activeResult?.auto_sos || liveEscalation) && (
                <div className="p-3 rounded-xl bg-white border border-rose-200 grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs font-mono text-slate-800">
                  <div>
                    SOS Ref:{' '}
                    <span className="font-bold">
                      {trappedSosStatus?.sosId ||
                        activeResult?.auto_sos?.assistance_request_id ||
                        liveEscalation?.assistance_request_id ||
                        'ACTIVE'}
                    </span>
                  </div>
                  <div>
                    Target:{' '}
                    <span className="font-bold text-emerald-700">
                      {trappedSosStatus?.targetPhone ||
                        activeResult?.auto_sos?.target_phone ||
                        liveEscalation?.target_phone ||
                        '+919110816100'}
                    </span>
                  </div>
                  <div>
                    Twilio SMS / Call:{' '}
                    <span className="font-bold">
                      {trappedSosStatus?.smsStatus ||
                        activeResult?.auto_sos?.notification_delivery?.sms?.status ||
                        liveEscalation?.notification_delivery?.sms?.status ||
                        'QUEUED'}
                    </span>
                  </div>
                </div>
              )}

              <ol className="space-y-2 bg-white/90 p-4 rounded-xl border border-rose-200 text-xs text-slate-900">
                {(activeResult?.survival_guidance && activeResult.survival_guidance.length > 0
                  ? activeResult.survival_guidance
                  : INDOOR_SURVIVAL_STEPS
                ).map((step, i) => (
                  <li key={i} className="flex items-start gap-2.5">
                    <span className="w-5 h-5 rounded-full bg-rose-100 text-rose-800 font-mono font-bold text-[11px] flex items-center justify-center shrink-0 mt-0.5">
                      {i + 1}
                    </span>
                    <span className="leading-relaxed font-medium">{step}</span>
                  </li>
                ))}
              </ol>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setUserSituation('evacuate')}
                  className="py-2 px-3.5 rounded-lg bg-white hover:bg-slate-50 text-slate-800 border border-slate-300 text-xs font-semibold inline-flex items-center gap-1.5"
                >
                  <Navigation className="w-3.5 h-3.5 text-emerald-600" />
                  <span>Safe Exit Cleared — Show Safest Evacuation Route</span>
                </button>
              </div>
            </div>
          ) : (
            /* Dynamic Nearest Safest Place Resolution Banner */
            <div
              className={`p-5 rounded-xl border border-slate-200/90 bg-white shadow-xs transition-all duration-150 ease-out flex flex-col md:flex-row md:items-center md:justify-between gap-4 border-l-[3px] ${
                hasZeroExposureOption ? 'border-l-emerald-600' : 'border-l-amber-500'
              }`}
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex items-center gap-1.5 text-[11px] font-mono font-semibold uppercase px-2 py-0.5 rounded border ${
                      hasZeroExposureOption
                        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        : 'bg-amber-50 text-amber-800 border-amber-200'
                    }`}
                  >
                    {hasZeroExposureOption ? (
                      <ShieldCheck className="w-3.5 h-3.5" />
                    ) : (
                      <AlertTriangle className="w-3.5 h-3.5" />
                    )}
                    <span>{hasZeroExposureOption ? 'Nearest Safest Place' : 'Lowest-Exposure Option'}</span>
                  </span>
                  <span className="text-[15px] font-semibold tracking-tight text-slate-900">
                    {nearestSafest.route.destination_name}
                  </span>
                  <span className="text-xs font-mono text-slate-500 tabular-nums">
                    ({nearestSafest.route.destination_lat.toFixed(4)}, {nearestSafest.route.destination_lon.toFixed(4)})
                  </span>
                </div>

                <p className="text-xs text-slate-600">{nearestSafestReason}</p>
              </div>

              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => startInAppNavigation(nearestSafest.key)}
                  className="py-2 px-3.5 rounded-lg bg-[#0F172A] hover:bg-slate-800 text-white font-semibold text-xs flex items-center gap-1.5 transition-colors duration-150"
                >
                  <Navigation className="w-3.5 h-3.5" />
                  <span>Navigate to Safest</span>
                </button>

                <a
                  href={nearestSafest.route.google_maps_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="py-2 px-3 rounded-lg bg-white hover:bg-slate-50 text-slate-700 font-semibold text-xs border border-slate-200 inline-flex items-center gap-1.5 transition-colors duration-150"
                >
                  <span>Google Maps</span>
                  <ExternalLink className="w-3 h-3 opacity-75" />
                </a>
              </div>
            </div>
          )}

          {/* Active In-App Navigation Banner */}
          {isNavigating && (
            <div className="bg-white p-5 rounded-xl border border-slate-200/90 border-l-[3px] border-l-[#1D4ED8] shadow-sm space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span
                    className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded text-[11px] font-mono font-semibold uppercase ${
                      remainingDistanceM <= 15
                        ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        : 'bg-[#1D4ED8] text-white'
                    }`}
                  >
                    <span className="w-1.5 h-1.5 rounded-full bg-current animate-pulse" />
                    <span>{remainingDistanceM <= 15 ? 'Arrived' : 'Active Guidance'}</span>
                  </span>
                  <h3 className="text-base font-semibold tracking-tight text-slate-900">
                    {currentRoute.destination_name}
                  </h3>
                  <span className="text-xs font-mono text-slate-500 tabular-nums">
                    {currentRoute.destination_lat.toFixed(5)}, {currentRoute.destination_lon.toFixed(5)}
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  <a
                    href={liveGoogleMapsUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="py-1.5 px-3 rounded-lg bg-[#0F172A] hover:bg-slate-800 text-white font-semibold text-xs inline-flex items-center gap-1.5 transition-colors duration-150"
                  >
                    <Navigation className="w-3.5 h-3.5" />
                    <span>Open in Google Maps</span>
                    <ExternalLink className="w-3 h-3 opacity-80" />
                  </a>
                  <button
                    type="button"
                    onClick={stopInAppNavigation}
                    className="py-1.5 px-3 rounded-lg bg-white hover:bg-slate-50 text-slate-700 font-semibold text-xs border border-slate-200 inline-flex items-center gap-1.5 transition-colors duration-150"
                  >
                    <Square className="w-3 h-3 text-rose-600" />
                    <span>Stop Navigation</span>
                  </button>
                </div>
              </div>

              {/* Live Navigation Readout Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 p-3.5 rounded-lg bg-slate-50/80 border border-slate-200/80 font-mono text-xs tabular-nums">
                <div>
                  <span className="text-[11px] font-sans font-semibold uppercase tracking-wider text-slate-500 block">Remaining</span>
                  <span className="text-base font-semibold text-slate-900">
                    {remainingDistanceM >= 1000
                      ? `${(remainingDistanceM / 1000).toFixed(2)} km`
                      : `${Math.round(remainingDistanceM)} m`}
                  </span>
                </div>
                <div>
                  <span className="text-[11px] font-sans font-semibold uppercase tracking-wider text-slate-500 block">ETA ({routeTravelMode})</span>
                  <span className="text-base font-semibold text-slate-900">
                    {remainingEtaMin.toFixed(1)} min
                  </span>
                </div>
                <div>
                  <span className="text-[11px] font-sans font-semibold uppercase tracking-wider text-slate-500 block">Checkpoint</span>
                  <span className="text-base font-semibold text-[#1D4ED8]">
                    {clampedStepIndex + 1} / {navCheckpoints.length}
                  </span>
                </div>
                <div>
                  <span className="text-[11px] font-sans font-semibold uppercase tracking-wider text-slate-500 block">Telemetry</span>
                  <span className="text-xs font-semibold text-slate-800">
                    {activePosition[0].toFixed(5)}, {activePosition[1].toFixed(5)}
                  </span>
                  <span className="text-[10px] text-emerald-700 font-sans block">
                    {liveNavCoords ? 'GPS Watch' : demoProgressActive ? 'Auto-Progress' : 'Manual Step'}
                  </span>
                </div>
              </div>

              {/* Active Instruction & Controls */}
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pt-1">
                <div className="flex items-start gap-2 text-xs sm:text-sm text-slate-800">
                  <ArrowRight className="w-4 h-4 text-[#1D4ED8] shrink-0 mt-0.5" />
                  <div>
                    <span className="font-semibold text-slate-900">{activeStep.instruction}</span>
                    {navStatusNote && (
                      <span className="block text-xs text-amber-700 mt-0.5">{navStatusNote}</span>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  <button
                    type="button"
                    disabled={clampedStepIndex <= 0}
                    onClick={() => {
                      setDemoProgressActive(false);
                      setLiveNavCoords(null);
                      setNavStepIndex((i) => Math.max(0, i - 1));
                    }}
                    className="py-1.5 px-2.5 rounded-lg bg-white hover:bg-slate-50 disabled:opacity-40 text-slate-700 text-xs font-semibold border border-slate-200 inline-flex items-center gap-1 transition-colors duration-150"
                  >
                    <ChevronLeft className="w-3.5 h-3.5" />
                    <span>Prev</span>
                  </button>

                  <button
                    type="button"
                    disabled={clampedStepIndex >= navCheckpoints.length - 1}
                    onClick={() => {
                      setDemoProgressActive(false);
                      setLiveNavCoords(null);
                      setNavStepIndex((i) => Math.min(navCheckpoints.length - 1, i + 1));
                    }}
                    className="py-1.5 px-3 rounded-lg bg-[#1D4ED8] hover:bg-blue-800 disabled:opacity-40 text-white text-xs font-semibold inline-flex items-center gap-1 transition-colors duration-150"
                  >
                    <span>Next Step</span>
                    <ChevronRight className="w-3.5 h-3.5" />
                  </button>

                  <button
                    type="button"
                    onClick={() => setDemoProgressActive((prev) => !prev)}
                    className={`py-1.5 px-3 rounded-lg text-xs font-semibold border inline-flex items-center gap-1.5 transition-colors duration-150 ${
                      demoProgressActive
                        ? 'bg-amber-50 border-amber-300 text-amber-800'
                        : 'bg-white hover:bg-slate-50 border-slate-200 text-slate-700'
                    }`}
                  >
                    {demoProgressActive ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                    <span>{demoProgressActive ? 'Pause Demo' : 'Demo Auto'}</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* 3 Comparative Telemetry Route Cards */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-base font-semibold tracking-tight text-slate-900">
                Evacuation Corridor Comparison
              </h3>
              <span className="text-xs text-slate-500">
                Select a corridor to inspect geometry or initiate turn-by-turn guidance
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-5 items-stretch">
              {(
                [
                  {
                    key: 'mode_c' as const,
                    route: modeC,
                    badge: 'MODE C · FUTURE-SCENARIO',
                    accentBorder: 'border-l-[#1D4ED8]',
                    scoreText: `${Math.round(modeC.safety_score)}% Safe`,
                    scoreColor: 'text-[#1D4ED8]',
                    desc: 'Avoids downwind plume dispersion cone and projected expansion envelopes.',
                    expLabel: `${modeC.hazard_exposure_pct ?? 0}%`,
                    expColor: (modeC.hazard_exposure_pct ?? 0) === 0 ? 'text-emerald-600' : 'text-amber-600',
                  },
                  {
                    key: 'mode_b' as const,
                    route: modeB,
                    badge: 'MODE B · CURRENT-RISK',
                    accentBorder: 'border-l-amber-500',
                    scoreText: `${Math.round(modeB.safety_score)}% Safe`,
                    scoreColor: 'text-amber-700',
                    desc: 'Circumvents immediate Zone A perimeter; subject to ambient wind shifts.',
                    expLabel: `${modeB.hazard_exposure_pct ?? 8}%`,
                    expColor: (modeB.hazard_exposure_pct ?? 8) === 0 ? 'text-emerald-600' : 'text-amber-600',
                  },
                  {
                    key: 'mode_a' as const,
                    route: modeA,
                    badge: 'MODE A · SHORTEST PATH',
                    accentBorder: 'border-l-rose-600',
                    scoreText: `${Math.round(modeA.safety_score)}% ${modeA.safety_score < 60 ? 'Unsafe' : 'Safe'}`,
                    scoreColor: modeA.safety_score < 60 ? 'text-rose-600' : 'text-emerald-700',
                    desc: 'Minimizes distance without active danger zone or plume avoidance.',
                    expLabel: `${modeA.hazard_exposure_pct ?? 28}%`,
                    expColor: (modeA.hazard_exposure_pct ?? 28) === 0 ? 'text-emerald-600' : 'text-rose-600',
                  },
                ] as const
              ).map((card) => {
                const isSelected = activeStrategy === card.key;
                const isNearestSafest = nearestSafest.key === card.key;
                return (
                  <div
                    key={card.key}
                    onClick={() => {
                      setSelectedRouteStrategy(card.key);
                      if (isNavigating) {
                        setNavStrategy(card.key);
                        setNavStepIndex(0);
                        setLiveNavCoords(null);
                      }
                    }}
                    className={`h-full p-5 rounded-xl bg-white border border-slate-200/90 border-l-[3px] ${card.accentBorder} cursor-pointer transition-all duration-150 ease-out flex flex-col justify-between gap-4 ${
                      isSelected
                        ? 'ring-1 ring-[#1D4ED8] border-[#1D4ED8]/60 shadow-sm'
                        : 'hover:border-slate-300 shadow-xs'
                    }`}
                  >
                    <div className="space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200">
                            {card.badge}
                          </span>
                          {isNearestSafest && (
                            <span className="font-mono text-[10px] font-semibold uppercase px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                              Safest Nearest
                            </span>
                          )}
                        </div>
                        <span className={`font-mono font-semibold text-xs tabular-nums shrink-0 ${card.scoreColor}`}>
                          {card.scoreText}
                        </span>
                      </div>

                      <div className="text-[15px] font-semibold tracking-tight text-slate-900 leading-snug pt-0.5">
                        {card.route.destination_name}
                      </div>
                      <div className="text-xs font-mono text-slate-500 tabular-nums">
                        {card.route.destination_lat.toFixed(4)}, {card.route.destination_lon.toFixed(4)}
                      </div>
                      <p className="text-xs text-slate-600 leading-relaxed">{card.desc}</p>
                    </div>

                    <div className="space-y-3">
                      <div className="grid grid-cols-3 gap-2 pt-3 border-t border-slate-100 font-mono text-xs tabular-nums">
                        <div>
                          <span className="text-[10px] uppercase tracking-wider text-slate-500 font-sans font-semibold block">
                            Distance
                          </span>
                          <span className="font-semibold text-slate-900">{(card.route.distance_m / 1000).toFixed(2)} km</span>
                        </div>
                        <div>
                          <span className="text-[10px] uppercase tracking-wider text-slate-500 font-sans font-semibold block">
                            Est. Time
                          </span>
                          <span className="font-semibold text-slate-900">{card.route.estimated_time_min.toFixed(1)} min</span>
                        </div>
                        <div>
                          <span className="text-[10px] uppercase tracking-wider text-slate-500 font-sans font-semibold block">
                            Exposure
                          </span>
                          <span className={`font-semibold ${card.expColor}`}>{card.expLabel}</span>
                        </div>
                      </div>

                      <div className="grid grid-cols-2 gap-2">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            startInAppNavigation(card.key);
                          }}
                          className={`py-2 px-3 rounded-lg font-semibold text-xs flex items-center justify-center gap-1.5 transition-colors duration-150 ${
                            isSelected
                              ? 'bg-[#1D4ED8] hover:bg-blue-800 text-white'
                              : 'bg-[#0F172A] hover:bg-slate-800 text-white'
                          }`}
                        >
                          <Navigation className="w-3.5 h-3.5" />
                          <span>Start Nav</span>
                        </button>

                        <a
                          href={card.route.google_maps_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          onClick={(e) => e.stopPropagation()}
                          className="py-2 px-3 rounded-lg bg-white hover:bg-slate-50 text-slate-700 font-semibold text-xs border border-slate-200 flex items-center justify-center gap-1.5 transition-colors duration-150"
                        >
                          <span>Google Maps</span>
                          <ExternalLink className="w-3 h-3 opacity-75" />
                        </a>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Selected Corridor Checkpoint Summary */}
          <div className="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200/90 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-0.5">
                <h3 className="text-base sm:text-[17px] font-semibold text-slate-900 flex items-center gap-2">
                  <Compass className="w-4 h-4 text-blue-600" />
                  <span>Corridor Checkpoints: {currentRoute.destination_name}</span>
                </h3>
                <p className="text-[13px] text-slate-500">
                  Advisory guidance only — follow on-scene municipal responder barricades and road closures.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {!isNavigating && (
                  <button
                    type="button"
                    onClick={() => startInAppNavigation(activeStrategy)}
                    className="py-2 px-3.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs inline-flex items-center gap-1.5 shadow-sm transition-colors"
                  >
                    <Navigation className="w-3.5 h-3.5" />
                    <span>Launch Turn-by-Turn Navigation</span>
                  </button>
                )}
                <a
                  href={liveGoogleMapsUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="py-2 px-3.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 font-semibold text-xs border border-slate-300 inline-flex items-center gap-1.5 transition-colors"
                >
                  <span>Open in Google Maps</span>
                  <ExternalLink className="w-3 h-3" />
                </a>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 font-mono text-xs">
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                <span className="text-[10px] font-bold uppercase text-blue-600 block">1. Origin (Current Position)</span>
                <span className="font-bold text-slate-900 block tabular-nums">
                  {activePosition[0].toFixed(5)}, {activePosition[1].toFixed(5)}
                </span>
                <span className="text-xs text-slate-500 font-sans block">
                  {liveNavCoords
                    ? 'Live GPS Active'
                    : geo.latitude
                    ? 'Verified Device GPS / Sector'
                    : 'Default Central Sector Origin'}
                </span>
              </div>

              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                <span className="text-[10px] font-bold uppercase text-sky-600 block">2. Corridor Waypoints</span>
                <span className="font-bold text-slate-900 block tabular-nums">
                  {navCheckpoints.length} Checkpoints · {currentRoute.path_coordinates.length} Path Nodes ({routeTravelMode})
                </span>
                <span className="text-xs text-slate-500 font-sans block">
                  {currentRoute.blocked_roads_avoided && currentRoute.blocked_roads_avoided.length > 0
                    ? `Avoiding ${currentRoute.blocked_roads_avoided.length} blocked/hazardous segment(s)`
                    : activeStrategy === 'mode_c'
                    ? 'Routed clear of Zone A/B and downwind plume cone'
                    : activeStrategy === 'mode_b'
                    ? 'Bypassing immediate Zone A perimeter'
                    : 'Direct shortest street segment'}
                </span>
              </div>

              <div className="p-4 rounded-xl bg-emerald-50/70 border border-emerald-200 space-y-1">
                <span className="text-[10px] font-bold uppercase text-emerald-700 block">3. Safe Destination</span>
                <span className="font-bold text-slate-900 font-sans block">{currentRoute.destination_name}</span>
                <span className="text-xs text-emerald-800 block tabular-nums">
                  {currentRoute.destination_lat.toFixed(5)}, {currentRoute.destination_lon.toFixed(5)}
                </span>
              </div>
            </div>
          </div>

          {/* Interactive Auto-Fitted Routing Map */}
          <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-base sm:text-[17px] font-semibold text-slate-900">
                Interactive Corridor Map
              </h3>
              <span className="text-xs font-mono text-slate-500">
                {isNavigating ? 'Tracking live position along corridor' : 'Auto-fitted to selected corridor bounds'}
              </span>
            </div>

            <IncidentMap
              userLocation={{
                latitude: activePosition[0],
                longitude: activePosition[1],
                accuracy_m: geo.accuracy_m,
                source: liveNavCoords ? 'Live GPS Watch' : isNavigating ? 'Checkpoint Tracker' : geo.source,
                captured_at: geo.captured_at || undefined,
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
              routes={displayRoutes}
              activeRouteId={currentRoute.id}
              selectedStrategy={activeStrategy}
              autoFitRoute={true}
              activeNavigating={isNavigating}
              fitTrigger={`${activeTab}-${activeStrategy}-${displayRoutes.length}-${isNavigating}`}
              onSelectRoute={(rid) => {
                const lower = rid.toLowerCase();
                if (lower.includes('mode_c') || lower.includes('future')) setSelectedRouteStrategy('mode_c');
                else if (lower.includes('mode_b') || lower.includes('current')) setSelectedRouteStrategy('mode_b');
                else if (lower.includes('mode_a') || lower.includes('shortest')) setSelectedRouteStrategy('mode_a');
              }}
              onStartNavigation={() => startInAppNavigation(activeStrategy)}
              height="520px"
              isLightMode={true}
            />
          </div>
        </div>
      )}

      {/* ==================================================================== */}
      {/* VIEW 4: EMERGENCY SOS & RESCUE ASSISTANCE                            */}
      {/* ==================================================================== */}
      {activeTab === 'sos' && (
        <div className="max-w-2xl mx-auto space-y-6 animate-in fade-in duration-150">
          <div className="bg-white p-6 sm:p-7 rounded-xl border border-slate-200/90 shadow-xs space-y-6">
            <div className="flex items-center gap-3 border-b border-slate-100 pb-4">
              <div className="w-10 h-10 rounded-lg bg-rose-50 border border-rose-200 text-rose-600 flex items-center justify-center">
                <LifeBuoy className="w-5 h-5" />
              </div>
              <div>
                <h2 className="text-base font-semibold tracking-tight text-slate-900">Emergency Rescue Assistance</h2>
                <p className="text-xs text-slate-500">Dispatched directly to the Command Desk priority triage queue</p>
              </div>
            </div>

            {sosSubmittedId ? (
              <div className="p-5 rounded-xl bg-white border border-slate-200/90 border-l-[3px] border-l-emerald-600 text-center space-y-4">
                <div className="w-10 h-10 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 flex items-center justify-center mx-auto">
                  <CheckCircle2 className="w-5 h-5" />
                </div>
                <div className="space-y-1">
                  <h3 className="font-semibold text-slate-900 text-base">
                    {sosDeduplicated ? 'Existing Distress Ticket Updated' : 'Distress Ticket Registered'}
                  </h3>
                  <p className="text-xs text-slate-600 font-mono tabular-nums">Reference: {sosSubmittedId}</p>
                </div>

                <div className="text-xs text-slate-600 bg-slate-50 p-3 rounded-lg border border-slate-200/80 max-w-md mx-auto">
                  GPS telemetry and incident details queued for responder dispatch. Proceed to a designated safe perimeter.
                </div>

                {/* Honest SMS & Automated Voice Call Delivery Status */}
                {sosDelivery && (
                  <div className="max-w-md mx-auto bg-white p-3.5 rounded-xl border border-slate-200 text-left space-y-2 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px] font-bold text-slate-700">
                      <span>Automated Call &amp; SMS Dispatch</span>
                      <span className="text-emerald-700 font-semibold">
                        Target: {sosDelivery.target_phone || '+919110816100'} (Set)
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
                      <div className="p-2 rounded-lg bg-slate-50 border border-slate-200">
                        <span className="text-slate-500 block">SMS Dispatch (Twilio)</span>
                        <span
                          className={`font-bold ${
                            sosDelivery.sms.status === 'SENT'
                              ? 'text-emerald-700'
                              : sosDelivery.sms.status === 'FAILED'
                              ? 'text-rose-700'
                              : 'text-amber-700'
                          }`}
                        >
                          {sosDelivery.sms.status === 'NOT_CONFIGURED'
                            ? 'NOT_CONFIGURED (Twilio creds missing)'
                            : sosDelivery.sms.twilio_status || sosDelivery.sms.status}
                        </span>
                        {sosDelivery.sms.sid && (
                          <span className="text-[10px] text-slate-500 block truncate">SID: {sosDelivery.sms.sid}</span>
                        )}
                      </div>
                      <div className="p-2 rounded-lg bg-slate-50 border border-slate-200">
                        <span className="text-slate-500 block">Voice Call (Twilio)</span>
                        <span
                          className={`font-bold ${
                            sosDelivery.voice_call.status === 'SENT'
                              ? 'text-emerald-700'
                              : sosDelivery.voice_call.status === 'FAILED'
                              ? 'text-rose-700'
                              : 'text-amber-700'
                          }`}
                        >
                          {sosDelivery.voice_call.status === 'NOT_CONFIGURED'
                            ? 'NOT_CONFIGURED (Twilio creds missing)'
                            : sosDelivery.voice_call.twilio_status || sosDelivery.voice_call.status}
                        </span>
                        {sosDelivery.voice_call.sid && (
                          <span className="text-[10px] text-slate-500 block truncate">
                            SID: {sosDelivery.voice_call.sid}
                          </span>
                        )}
                      </div>
                    </div>
                    {(sosDelivery.sms.error_reason || sosDelivery.voice_call.error_reason) && (
                      <p className="text-[11px] text-slate-600 leading-snug">
                        {sosDelivery.sms.error_reason || sosDelivery.voice_call.error_reason}
                      </p>
                    )}
                  </div>
                )}

                {/* One-tap tel: Emergency Dial Button */}
                <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
                  <a
                    href={`tel:${(sosDialNumber || '112').replace(/[^\d+]/g, '') || '112'}`}
                    className="py-2.5 px-4 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs inline-flex items-center gap-2 shadow-sm transition-colors"
                  >
                    <Phone className="w-4 h-4" />
                    <span>Call Emergency Number ({sosDialNumber || '112'})</span>
                  </a>

                  <button
                    type="button"
                    onClick={() => {
                      setSosSubmittedId(null);
                      setSosDelivery(null);
                      setSosDeduplicated(false);
                    }}
                    className="py-2.5 px-4 rounded-xl bg-white hover:bg-slate-100 text-slate-700 font-semibold text-xs border border-slate-300 transition-colors"
                  >
                    Submit another emergency request
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleSubmitSos} className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Your Full Name</label>
                    <input
                      type="text"
                      required
                      placeholder="e.g. Rahul Sharma"
                      value={sosName}
                      onChange={(e) => setSosName(e.target.value)}
                      className="w-full p-3 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 text-xs focus:bg-white focus:border-blue-500 outline-none"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Contact Phone Number</label>
                    <input
                      type="tel"
                      required
                      placeholder="e.g. +91 98765 43210"
                      value={sosContact}
                      onChange={(e) => setSosContact(e.target.value)}
                      className="w-full p-3 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 text-xs focus:bg-white focus:border-blue-500 outline-none"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Emergency Alert Phone (Default +919110816100 · Optional SMS &amp; Voice Override)
                  </label>
                  <input
                    type="tel"
                    placeholder="E.164 alert target (default +919110816100)"
                    value={sosAlertPhone}
                    onChange={(e) => setSosAlertPhone(e.target.value)}
                    className="w-full p-3 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 font-mono text-xs focus:bg-white focus:border-blue-500 outline-none"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Urgency Priority</label>
                    <select
                      value={sosUrgency}
                      onChange={(e: any) => setSosUrgency(e.target.value)}
                      className="w-full p-3 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 text-xs focus:bg-white focus:border-blue-500 outline-none"
                    >
                      <option value="critical">🚨 Critical / Life Threat</option>
                      <option value="high">⚠️ High / Urgent Help</option>
                      <option value="medium">🟡 Medium / Moderate</option>
                      <option value="low">⚪ Low / Non-Urgent</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Assistance Type</label>
                    <select
                      value={sosCategory}
                      onChange={(e: any) => setSosCategory(e.target.value)}
                      className="w-full p-3 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 text-xs focus:bg-white focus:border-blue-500 outline-none"
                    >
                      <option value="medical">🏥 Medical / Trauma</option>
                      <option value="trapped">🚪 Trapped / Evacuation</option>
                      <option value="evacuation">🚶 Mobility Escort</option>
                      <option value="supplies">💧 Water / Supplies</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Persons in Need</label>
                    <input
                      type="number"
                      min={1}
                      max={50}
                      value={sosPeople}
                      onChange={(e) => setSosPeople(Number(e.target.value))}
                      className="w-full p-3 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 text-xs focus:bg-white focus:border-blue-500 outline-none"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Location Details & Notes</label>
                  <textarea
                    rows={3}
                    placeholder="e.g. 2nd floor, water entering lobby, elderly family member requires wheelchair assistance..."
                    value={sosNotes}
                    onChange={(e) => setSosNotes(e.target.value)}
                    className="w-full p-3 rounded-xl bg-slate-50 border border-slate-300 text-slate-900 text-xs focus:bg-white focus:border-blue-500 outline-none"
                  />
                </div>

                <button
                  type="submit"
                  disabled={sosSubmitting}
                  className="w-full py-3.5 px-4 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs uppercase tracking-wider flex items-center justify-center gap-2 shadow-sm transition-all disabled:opacity-50"
                >
                  {sosSubmitting ? (
                    <>
                      <RefreshCw className="w-4 h-4 animate-spin" />
                      <span>Transmitting Distress Signal to Dispatch Desk...</span>
                    </>
                  ) : (
                    <>
                      <LifeBuoy className="w-4 h-4" />
                      <span>Transmit Emergency SOS Request</span>
                    </>
                  )}
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
