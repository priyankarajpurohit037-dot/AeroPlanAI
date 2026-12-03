import React, { useState, useEffect } from 'react';
import {
  Shield,
  Crosshair,
  Lock,
  Unlock,
  Flame,
  MapPin,
  Navigation,
  LifeBuoy,
  Camera,
  Sliders,
  History,
  Cpu,
  Activity,
  FileText,
  ExternalLink,
} from 'lucide-react';
import { wsClient } from '../services/websocket';

export type CitizenTab = 'report' | 'map' | 'routes' | 'sos';
export type ResponderTab = 'overview' | 'cctv' | 'matrix' | 'reassessment' | 'dispatch' | 'agents';

interface NavbarProps {
  currentPortal: 'public' | 'responder';
  onSelectPortal: (portal: 'public' | 'responder') => void;
  isResponderAuth: boolean;
  onLogoutResponder: () => void;
  citizenTab: CitizenTab;
  onSelectCitizenTab: (tab: CitizenTab) => void;
  responderTab: ResponderTab;
  onSelectResponderTab: (tab: ResponderTab) => void;
  pendingRescueCount?: number;
}

export const Navbar: React.FC<NavbarProps> = ({
  currentPortal,
  onSelectPortal,
  isResponderAuth,
  onLogoutResponder,
  citizenTab,
  onSelectCitizenTab,
  responderTab,
  onSelectResponderTab,
  pendingRescueCount = 0,
}) => {
  const [wsConnected, setWsConnected] = useState(false);

  useEffect(() => {
    wsClient.connect();
    const unsub = wsClient.onConnectionChange((connected) => {
      setWsConnected(connected);
    });
    return unsub;
  }, []);

  const isPublic = currentPortal === 'public';

  return (
    <header className="sticky top-0 z-50 bg-white/90 backdrop-blur-md border-b border-slate-200/80 shadow-[0_1px_12px_-4px_rgba(15,23,42,0.06)]">
      <div className="max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        {/* LEFT: Civic Brand Identity + Telemetry Heartbeat */}
        <div className="flex items-center gap-3 shrink-0">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-[#0F172A] via-slate-800 to-[#1E3A8A] text-white flex items-center justify-center shadow-sm ring-1 ring-slate-900/10">
            <Shield className="w-4 h-4 text-sky-400" />
          </div>

          <div className="flex items-center gap-2.5">
            <div className="leading-none">
              <span className="font-bold text-[15px] tracking-tight text-slate-900 block">
                AeroPlan<span className="text-[#1D4ED8]">AI</span>
              </span>
              <span className="text-[10px] font-medium text-slate-400 tracking-wide hidden sm:block mt-0.5">
                Disaster Intelligence
              </span>
            </div>
            <span
              className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold border ${
                wsConnected
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200/80'
                  : 'bg-amber-50 text-amber-700 border-amber-200/80'
              }`}
              title={wsConnected ? 'Telemetry Gateway Connected' : 'Telemetry Gateway Reconnecting'}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  wsConnected ? 'bg-emerald-500 animate-pulse' : 'bg-amber-500 animate-pulse'
                }`}
              />
              <span className="hidden sm:inline">{wsConnected ? 'LIVE' : 'SYNC'}</span>
            </span>
          </div>
        </div>

        {/* CENTER: Segmented Navigation Tabs */}
        <nav className="flex items-center justify-center overflow-x-auto">
          {isPublic ? (
            <div className="inline-flex items-center bg-slate-100/80 p-1 rounded-xl border border-slate-200/80 gap-0.5">
              <button
                onClick={() => onSelectCitizenTab('report')}
                className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all duration-150 ease-out ${
                  citizenTab === 'report'
                    ? 'bg-white text-slate-900 shadow-sm font-semibold ring-1 ring-slate-900/5'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/50'
                }`}
              >
                <FileText className="w-3.5 h-3.5 text-[#1D4ED8]" />
                <span>Report &amp; Detect</span>
              </button>

              <button
                onClick={() => onSelectCitizenTab('map')}
                className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all duration-150 ease-out ${
                  citizenTab === 'map'
                    ? 'bg-white text-slate-900 shadow-sm font-semibold ring-1 ring-slate-900/5'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/50'
                }`}
              >
                <MapPin className="w-3.5 h-3.5 text-[#1D4ED8]" />
                <span>Hazard Map</span>
              </button>

              <button
                onClick={() => onSelectCitizenTab('routes')}
                className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all duration-150 ease-out ${
                  citizenTab === 'routes'
                    ? 'bg-white text-slate-900 shadow-sm font-semibold ring-1 ring-slate-900/5'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/50'
                }`}
              >
                <Navigation className="w-3.5 h-3.5 text-[#1D4ED8]" />
                <span>Safe Routes</span>
              </button>

              <button
                onClick={() => onSelectCitizenTab('sos')}
                className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all duration-150 ease-out ${
                  citizenTab === 'sos'
                    ? 'bg-rose-50 text-rose-700 shadow-sm font-semibold ring-1 ring-rose-200'
                    : 'text-slate-600 hover:text-rose-700 hover:bg-white/50'
                }`}
              >
                <LifeBuoy className="w-3.5 h-3.5 text-rose-600" />
                <span>Emergency SOS</span>
              </button>
            </div>
          ) : (
            <div className="inline-flex items-center bg-slate-100/80 p-1 rounded-xl border border-slate-200/80 text-xs gap-0.5">
              <button
                onClick={() => onSelectResponderTab('overview')}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg whitespace-nowrap transition-all duration-150 ease-out ${
                  responderTab === 'overview'
                    ? 'bg-white text-slate-900 font-semibold shadow-sm ring-1 ring-slate-900/5'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/50 font-medium'
                }`}
              >
                <Activity className="w-3.5 h-3.5 text-[#1D4ED8]" />
                <span>Overview</span>
              </button>

              <button
                onClick={() => onSelectResponderTab('cctv')}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg whitespace-nowrap transition-all duration-150 ease-out ${
                  responderTab === 'cctv'
                    ? 'bg-white text-slate-900 font-semibold shadow-sm ring-1 ring-slate-900/5'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/50 font-medium'
                }`}
              >
                <Camera className="w-3.5 h-3.5 text-[#1D4ED8]" />
                <span>CCTV &amp; Verify</span>
              </button>

              <button
                onClick={() => onSelectResponderTab('matrix')}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg whitespace-nowrap transition-all duration-150 ease-out ${
                  responderTab === 'matrix'
                    ? 'bg-white text-slate-900 font-semibold shadow-sm ring-1 ring-slate-900/5'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/50 font-medium'
                }`}
              >
                <Sliders className="w-3.5 h-3.5 text-[#1D4ED8]" />
                <span>Scenarios</span>
              </button>

              <button
                onClick={() => onSelectResponderTab('reassessment')}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg whitespace-nowrap transition-all duration-150 ease-out ${
                  responderTab === 'reassessment'
                    ? 'bg-white text-slate-900 font-semibold shadow-sm ring-1 ring-slate-900/5'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/50 font-medium'
                }`}
              >
                <History className="w-3.5 h-3.5 text-[#1D4ED8]" />
                <span>Reassessment</span>
              </button>

              <button
                onClick={() => onSelectResponderTab('dispatch')}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg whitespace-nowrap transition-all duration-150 ease-out ${
                  responderTab === 'dispatch'
                    ? 'bg-white text-slate-900 font-semibold shadow-sm ring-1 ring-slate-900/5'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/50 font-medium'
                }`}
              >
                <LifeBuoy className="w-3.5 h-3.5 text-rose-600" />
                <span>Triage</span>
                {pendingRescueCount > 0 && (
                  <span className="text-[10px] font-mono tabular-nums px-1.5 py-0 rounded-full bg-rose-600 text-white font-semibold ml-0.5">
                    {pendingRescueCount}
                  </span>
                )}
              </button>

              <button
                onClick={() => onSelectResponderTab('agents')}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg whitespace-nowrap transition-all duration-150 ease-out ${
                  responderTab === 'agents'
                    ? 'bg-white text-slate-900 font-semibold shadow-sm ring-1 ring-slate-900/5'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/50 font-medium'
                }`}
              >
                <Cpu className="w-3.5 h-3.5 text-[#1D4ED8]" />
                <span>14 Agents</span>
              </button>
            </div>
          )}
        </nav>

        {/* RIGHT: Refined Citizen / Command Desk Switcher */}
        <div className="flex items-center gap-2 shrink-0">
          <div className="inline-flex items-center p-1 rounded-xl border bg-slate-100/80 border-slate-200/80 gap-0.5">
            <button
              onClick={() => onSelectPortal('public')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs whitespace-nowrap transition-all duration-150 ease-out ${
                currentPortal === 'public'
                  ? 'bg-[#0F172A] text-white font-semibold shadow-sm'
                  : 'text-slate-600 hover:text-slate-900 font-medium'
              }`}
            >
              <Shield className="w-3.5 h-3.5" />
              <span>Citizen</span>
            </button>

            <button
              onClick={() => onSelectPortal('responder')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs whitespace-nowrap transition-all duration-150 ease-out ${
                currentPortal === 'responder'
                  ? 'bg-[#0F172A] text-white font-semibold shadow-sm'
                  : 'text-slate-600 hover:text-slate-900 font-medium'
              }`}
            >
              <Crosshair className="w-3.5 h-3.5" />
              <span>Command Desk</span>
              {isResponderAuth ? (
                <Unlock className="w-3 h-3 text-emerald-400 ml-0.5" />
              ) : (
                <Lock className="w-3 h-3 opacity-60 ml-0.5" />
              )}
            </button>

            <a
              href="/command-desk"
              target="_blank"
              rel="noopener noreferrer"
              title="Open Emergency Team Command Desk in a separate tab"
              className="p-1.5 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-white/80 transition-colors"
            >
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          </div>

          {isResponderAuth && currentPortal === 'responder' && (
            <button
              onClick={onLogoutResponder}
              title="Lock Command Desk"
              className="p-2 rounded-xl bg-white hover:bg-slate-100 text-slate-600 hover:text-slate-900 border border-slate-200 shadow-xs transition-colors duration-150"
            >
              <Lock className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
    </header>
  );
};
