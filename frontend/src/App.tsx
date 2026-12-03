import React, { useState, useEffect, useCallback } from 'react';
import { Shield, Lock, Unlock, ArrowRight, Camera, Radio, Eye, EyeOff, Activity, CheckCircle2, ExternalLink } from 'lucide-react';
import { Navbar, CitizenTab, ResponderTab } from './components/Navbar';
import { PublicPortal } from './portals/PublicPortal';
import { ResponderPortal } from './portals/ResponderPortal';
import { wsClient } from './services/websocket';
import { fetchLatestActiveEmergency } from './services/api';
import { AgentGraphResult } from './types';

const isCommandDeskPath = (pathname: string) =>
  /^\/(command-desk|emergency-team|responder)/i.test(pathname);

export const App: React.FC = () => {
  const [currentPortal, setCurrentPortal] = useState<'public' | 'responder'>(() =>
    isCommandDeskPath(window.location.pathname) ? 'responder' : 'public'
  );
  const [citizenTab, setCitizenTab] = useState<CitizenTab>('report');
  const [responderTab, setResponderTab] = useState<ResponderTab>('overview');
  const [isResponderAuth, setIsResponderAuth] = useState<boolean>(() => {
    try {
      return sessionStorage.getItem('aeroplan_responder_auth') === '1';
    } catch {
      return false;
    }
  });
  const [showEntryGate, setShowEntryGate] = useState<boolean>(() => {
    if (isCommandDeskPath(window.location.pathname)) return false;
    try {
      return sessionStorage.getItem('aeroplan_entry_acknowledged') !== '1';
    } catch {
      return true;
    }
  });
  const [entryToken, setEntryToken] = useState('');
  const [showEntryKey, setShowEntryKey] = useState(false);
  const [entryError, setEntryError] = useState<string | null>(null);
  const [activeResult, setActiveResult] = useState<AgentGraphResult | null>(null);
  const [pendingRescueCount, setPendingRescueCount] = useState(0);

  const navigatePortal = useCallback((portal: 'public' | 'responder') => {
    setCurrentPortal(portal);
    const targetPath = portal === 'responder' ? '/command-desk' : '/';
    if (window.location.pathname !== targetPath) {
      window.history.pushState({ portal }, '', targetPath);
    }
    try {
      sessionStorage.setItem('aeroplan_entry_acknowledged', '1');
    } catch {
      // ignore storage errors
    }
    setShowEntryGate(false);
  }, []);

  const handleResponderLogin = useCallback(() => {
    setIsResponderAuth(true);
    try {
      sessionStorage.setItem('aeroplan_responder_auth', '1');
      sessionStorage.setItem('aeroplan_entry_acknowledged', '1');
    } catch {
      // ignore
    }
    setShowEntryGate(false);
    navigatePortal('responder');
  }, [navigatePortal]);

  const handleResponderLogout = useCallback(() => {
    setIsResponderAuth(false);
    try {
      sessionStorage.removeItem('aeroplan_responder_auth');
    } catch {
      // ignore
    }
  }, []);

  const handleEntryTeamSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = entryToken.trim();
    if (cleaned === 'RESPONDER-77' || cleaned.toUpperCase() === 'COMMANDER') {
      setEntryError(null);
      setEntryToken('');
      handleResponderLogin();
    } else {
      setEntryError('Invalid Emergency Team access key. Use RESPONDER-77.');
    }
  };

  useEffect(() => {
    const onPopState = () => {
      setCurrentPortal(isCommandDeskPath(window.location.pathname) ? 'responder' : 'public');
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const syncLatestActive = useCallback(async () => {
    const latest = await fetchLatestActiveEmergency();
    if (latest?.emergency?.is_true_emergency && latest.emergency.emergency_type !== 'none') {
      setActiveResult((prev) => {
        if (prev?.emergency?.incident_id === latest.emergency.incident_id) {
          return { ...latest, ...prev, emergency: latest.emergency };
        }
        return latest;
      });
    }
  }, []);

  // Only auto-hydrate past DB incidents on Command Desk; Citizen Portal starts clean until a live incident occurs
  useEffect(() => {
    if (currentPortal === 'responder') {
      void syncLatestActive();
    }
  }, [syncLatestActive, currentPortal, isResponderAuth]);

  useEffect(() => {
    wsClient.connect();

    // Listen for live incident updates pushed from backend WebSockets across all tabs
    const unsubIncident = wsClient.on('incident_update', (data) => {
      if (!data) return;
      // Ignore non-emergency false-alarm pings on the citizen map
      if (!data.emergency?.is_true_emergency && data.event_type === 'false_alarm') {
        return;
      }
      setActiveResult((prev) => {
        const nextEmergency = data.emergency?.emergency_type ? data.emergency : prev?.emergency;
        if (!nextEmergency || !nextEmergency.is_true_emergency || nextEmergency.emergency_type === 'none') {
          return prev;
        }
        return {
          ...(prev || {}),
          emergency: nextEmergency,
          reasoning_chain: data.reasoning_chain || prev?.reasoning_chain || [],
          agent_logs: data.agent_logs || prev?.agent_logs || [],
          alerts_dispatched: prev?.alerts_dispatched || [],
          primary_route: data.primary_route || prev?.primary_route,
          routing_modes: data.routing_modes || prev?.routing_modes,
          danger_zones: data.danger_zones || prev?.danger_zones,
          scenarios: data.scenarios || prev?.scenarios,
          routes: data.routes || prev?.routes || [],
          weather: data.weather || prev?.weather,
          reassessment_triggers: data.reassessment?.triggers || prev?.reassessment_triggers || [],
          needs_reassessment: data.reassessment?.needs_reassessment ?? prev?.needs_reassessment ?? false,
          suppressed_jitter: data.reassessment?.suppressed_jitter || prev?.suppressed_jitter,
          reassessment_summary: data.reassessment?.summary || prev?.reassessment_summary,
          verification_status: data.verification_status || data.emergency?.verification_status || prev?.verification_status,
        };
      });
    });

    // Listen for dynamic reassessment notifications
    const unsubReassess = wsClient.on('route_reassessment', (data) => {
      if (!data) return;
      const recalcRoutes = data.recalculated_routes || {};
      setActiveResult((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          primary_route: recalcRoutes.primary_route || prev.primary_route,
          routes: recalcRoutes.routes || prev.routes,
          reassessment_triggers: data.triggers || prev.reassessment_triggers,
          reassessment_summary: recalcRoutes.summary || prev.reassessment_summary,
          suppressed_jitter: recalcRoutes.suppressed_jitter || prev.suppressed_jitter,
          needs_reassessment: true,
        };
      });
    });

    return () => {
      unsubIncident();
      unsubReassess();
    };
  }, []);

  return (
    <div className="min-h-screen flex flex-col font-sans text-slate-900 selection:bg-blue-700 selection:text-white">
      <Navbar
        currentPortal={currentPortal}
        onSelectPortal={navigatePortal}
        isResponderAuth={isResponderAuth}
        onLogoutResponder={handleResponderLogout}
        citizenTab={citizenTab}
        onSelectCitizenTab={(tab) => setCitizenTab(tab)}
        responderTab={responderTab}
        onSelectResponderTab={(tab) => setResponderTab(tab)}
        pendingRescueCount={pendingRescueCount}
      />

      {/* Initial Entry Gate: Full-bleed Command Backdrop + Emergency Team Login & Citizen Portal Launch */}
      {showEntryGate && (
        <div className="fixed inset-0 z-[100] overflow-y-auto bg-[#040812]">
          {/* Full-bleed Aerial Operations Background Image */}
          <div
            aria-hidden="true"
            className="fixed inset-0 bg-cover bg-center scale-[1.02]"
            style={{ backgroundImage: "url('/images/command-center-bg.jpg')" }}
          />
          <div
            aria-hidden="true"
            className="fixed inset-0 bg-gradient-to-br from-[#030712]/88 via-[#071124]/80 to-[#0B1933]/88 backdrop-blur-[2px]"
          />
          <div
            aria-hidden="true"
            className="fixed inset-0 bg-[radial-gradient(circle_at_top_right,rgba(56,189,248,0.16),transparent_45%),radial-gradient(circle_at_bottom_left,rgba(37,99,235,0.18),transparent_45%)] pointer-events-none"
          />

          <div className="relative z-10 min-h-full flex flex-col items-center justify-center p-4 sm:p-6 lg:p-8">
            {/* Top Brand & Telemetry Pill */}
            <div className="max-w-4xl w-full flex flex-wrap items-center justify-between gap-3 mb-4 px-1">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-sky-500 to-blue-700 text-white flex items-center justify-center shadow-lg shadow-blue-950/50 border border-white/20">
                  <Shield className="w-4 h-4" />
                </div>
                <div>
                  <span className="text-sm font-bold tracking-tight text-white block leading-none">AeroPlanAI</span>
                  <span className="text-[10px] font-mono uppercase tracking-widest text-sky-300/90">
                    Autonomous Disaster Intelligence
                  </span>
                </div>
              </div>
              <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/10 backdrop-blur-md border border-white/15 text-[11px] font-mono text-slate-200">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                <span>14-AGENT PIPELINE &amp; LIVE CAMERA READY</span>
              </div>
            </div>

            {/* Split Glassmorphic Entry Card */}
            <div className="max-w-4xl w-full rounded-3xl border border-white/15 shadow-[0_28px_80px_rgba(2,6,23,0.8)] overflow-hidden grid grid-cols-1 md:grid-cols-12 bg-slate-950/60 backdrop-blur-xl">
              {/* Left: Emergency Team Login */}
              <div className="md:col-span-7 p-7 sm:p-9 space-y-5 bg-white/95 backdrop-blur-md text-slate-900">
                <div className="flex items-center gap-3.5">
                  <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-[#0F172A] to-[#1E3A8A] text-sky-400 flex items-center justify-center shadow-md shrink-0">
                    <Lock className="w-5 h-5" />
                  </div>
                  <div>
                    <span className="text-[10px] font-mono font-bold uppercase tracking-wider text-blue-700 block">
                      Separate Command Page · /command-desk
                    </span>
                    <h2 className="text-xl font-bold tracking-tight text-slate-900">
                      Emergency Team Login
                    </h2>
                  </div>
                </div>

                <p className="text-xs text-slate-600 leading-relaxed">
                  Authenticate to enter the <strong>Operations Command Desk</strong> for real-time hazard escalations, Citizen SOS triage, automated responder dispatch, and turn-by-turn scene navigation.
                </p>

                <form onSubmit={handleEntryTeamSubmit} className="space-y-4">
                  <div>
                    <div className="flex items-center justify-between mb-1.5">
                      <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Emergency Team Access Key
                      </label>
                      <button
                        type="button"
                        onClick={() => {
                          setEntryToken('RESPONDER-77');
                          setEntryError(null);
                        }}
                        className="text-[10px] font-mono font-semibold text-blue-700 hover:text-blue-800 bg-blue-50 hover:bg-blue-100 border border-blue-200 px-2 py-0.5 rounded-md transition-colors"
                      >
                        Fill Demo Key
                      </button>
                    </div>
                    <div className="relative">
                      <input
                        type={showEntryKey ? 'text' : 'password'}
                        placeholder="Enter access key (RESPONDER-77)"
                        value={entryToken}
                        onChange={(e) => setEntryToken(e.target.value)}
                        className="w-full p-3.5 pr-11 rounded-xl bg-slate-50 border border-slate-200 text-slate-900 font-mono text-xs focus:bg-white focus:border-[#1D4ED8] focus:ring-2 focus:ring-blue-500/15 outline-none transition-all"
                        autoFocus
                      />
                      <button
                        type="button"
                        onClick={() => setShowEntryKey((prev) => !prev)}
                        aria-label={showEntryKey ? 'Hide access key' : 'Show access key'}
                        className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 p-1 rounded-md transition-colors"
                      >
                        {showEntryKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                      </button>
                    </div>
                  </div>

                  {entryError && (
                    <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 border-l-[3px] border-l-rose-600 text-rose-700 text-xs font-medium">
                      {entryError}
                    </div>
                  )}

                  <button
                    type="submit"
                    className="w-full py-3.5 px-4 rounded-xl bg-gradient-to-r from-[#0F172A] via-slate-800 to-[#1E3A8A] hover:from-slate-800 hover:to-[#1D4ED8] text-white font-semibold text-xs uppercase tracking-wider shadow-md flex items-center justify-center gap-2 transition-all"
                  >
                    <Unlock className="w-3.5 h-3.5" />
                    <span>Login to Emergency Team Dashboard</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>

                  <div className="flex items-center justify-between pt-1 text-[11px] text-slate-500 font-mono">
                    <span>
                      Access Key: <code className="px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200 text-slate-800">RESPONDER-77</code>
                    </span>
                    <span className="text-emerald-700 font-sans font-semibold flex items-center gap-1">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Role Protected
                    </span>
                  </div>
                </form>
              </div>

              {/* Right: Citizen / First Page Live Monitor */}
              <div className="md:col-span-5 p-7 sm:p-9 bg-gradient-to-br from-[#070E1D]/90 via-[#0C1830]/88 to-[#112447]/92 text-white border-t md:border-t-0 md:border-l border-white/10 flex flex-col justify-between gap-6">
                <div className="space-y-4">
                  <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/15 border border-emerald-400/30 text-[10px] font-mono font-semibold text-emerald-300">
                    <Radio className="w-3 h-3 animate-pulse" />
                    <span>FIRST PAGE · LIVE CAMERA</span>
                  </div>
                  <div className="space-y-1.5">
                    <h3 className="text-lg font-bold tracking-tight text-white">
                      Citizen Safety &amp; Live Detection Portal
                    </h3>
                    <p className="text-xs text-slate-300 leading-relaxed">
                      Launch the always-on optical camera monitor. Every verified fire, smoke, flood, or SOS incident escalates immediately to the Emergency Team dashboard.
                    </p>
                  </div>

                  <div className="space-y-2.5 pt-1 text-xs text-slate-200">
                    <div className="flex items-start gap-2.5 p-2.5 rounded-xl bg-white/5 border border-white/10">
                      <Camera className="w-4 h-4 text-sky-400 shrink-0 mt-0.5" />
                      <div>
                        <p className="font-semibold text-white">Always-On Live Detection</p>
                        <p className="text-[11px] text-slate-300">Continuous YOLOv11 visual hazard scan.</p>
                      </div>
                    </div>
                    <div className="flex items-start gap-2.5 p-2.5 rounded-xl bg-white/5 border border-white/10">
                      <Activity className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                      <div>
                        <p className="font-semibold text-white">Auto Verification &amp; Sync</p>
                        <p className="text-[11px] text-slate-300">Cross-checks telemetry &amp; pushes to Command Desk.</p>
                      </div>
                    </div>
                  </div>
                </div>

                <div className="space-y-2.5">
                  <button
                    type="button"
                    onClick={() => navigatePortal('public')}
                    className="w-full py-3.5 px-4 rounded-xl bg-gradient-to-r from-blue-600 to-sky-500 hover:from-blue-500 hover:to-sky-400 text-white font-semibold text-xs flex items-center justify-center gap-2 shadow-lg shadow-blue-950/40 transition-all"
                  >
                    <Camera className="w-3.5 h-3.5" />
                    <span>Continue to Citizen Portal</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                  <a
                    href="/command-desk"
                    target="_blank"
                    rel="noopener noreferrer"
                    onClick={() => {
                      try {
                        sessionStorage.setItem('aeroplan_entry_acknowledged', '1');
                      } catch {
                        // ignore
                      }
                      setShowEntryGate(false);
                    }}
                    className="w-full py-2.5 px-4 rounded-xl bg-white/10 hover:bg-white/15 border border-white/15 text-slate-100 font-semibold text-xs flex items-center justify-center gap-1.5 transition-colors"
                  >
                    <Shield className="w-3.5 h-3.5 text-sky-400" />
                    <span>Open Command Desk in New Tab</span>
                    <ExternalLink className="w-3 h-3 text-slate-300" />
                  </a>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      <main className="flex-1 pb-12">
        {currentPortal === 'public' ? (
          <PublicPortal
            activeTab={citizenTab}
            onChangeTab={(t) => setCitizenTab(t)}
            activeResult={activeResult}
            setActiveResult={setActiveResult}
            onIncidentAnalyzed={(res) => setActiveResult(res)}
          />
        ) : (
          <ResponderPortal
            isAuthenticated={isResponderAuth}
            onLogin={handleResponderLogin}
            activeResult={activeResult}
            onSyncActiveResult={setActiveResult}
            activeTab={responderTab}
            onChangeTab={(t) => setResponderTab(t)}
            onPendingRescueCountChange={(count) => setPendingRescueCount(count)}
          />
        )}
      </main>

      <footer className="py-4 border-t border-slate-200/80 bg-white/85 backdrop-blur-sm text-slate-500">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-8 flex flex-wrap items-center justify-between gap-2 text-[11px]">
          <div className="flex items-center gap-2 font-mono">
            <span className="font-bold text-slate-900">AeroPlanAI</span>
            <span className="text-slate-300">•</span>
            <span>Autonomous Disaster Intelligence &amp; Evacuation Operations</span>
          </div>
          <span className="font-medium text-slate-600">Decision-support platform · Adhere to municipal emergency directives</span>
        </div>
      </footer>
    </div>
  );
};
