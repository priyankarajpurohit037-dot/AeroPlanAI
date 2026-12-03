import React from 'react';
import { AlertTriangle, ShieldCheck } from 'lucide-react';

interface DecisionNoticeProps {
  className?: string;
  variant?: 'banner' | 'card' | 'compact' | 'subtle';
  isLightMode?: boolean;
}

export const DecisionNotice: React.FC<DecisionNoticeProps> = ({
  className = '',
  variant = 'compact',
  isLightMode = false,
}) => {
  if (variant === 'subtle') {
    return (
      <div
        className={`flex items-center gap-2.5 text-xs py-2 px-3.5 rounded-lg transition-all ${
          isLightMode
            ? 'bg-white text-slate-600 border border-slate-200/90 border-l-[3px] border-l-amber-500 shadow-xs'
            : 'bg-slate-900/90 text-slate-300 border border-slate-800 border-l-[3px] border-l-amber-500'
        } ${className}`}
      >
        <AlertTriangle className="w-3.5 h-3.5 shrink-0 text-amber-500" />
        <span className="leading-snug">
          <strong className={isLightMode ? 'text-slate-900 font-semibold' : 'text-slate-100'}>Advisory Notice:</strong>{' '}
          Algorithmic corridors and danger zones are decision-support aids. Follow municipal responder directives.
        </span>
      </div>
    );
  }

  if (variant === 'compact') {
    return (
      <div
        className={`flex items-center gap-2.5 text-xs py-2 px-3.5 rounded-xl transition-all ${
          isLightMode
            ? 'bg-blue-50/80 text-slate-700 border border-blue-200/60 shadow-sm'
            : 'bg-slate-900/80 text-slate-300 border border-slate-800'
        } ${className}`}
      >
        <ShieldCheck className={`w-4 h-4 shrink-0 ${isLightMode ? 'text-blue-600' : 'text-sky-400'}`} />
        <span>
          <strong>Advisory Guidance Only:</strong> Algorithmic hazard projections support civilian safety decisions. Follow municipal first responder instructions.
        </span>
      </div>
    );
  }

  return (
    <div
      className={`rounded-xl p-3.5 text-xs transition-all ${
        isLightMode
          ? 'bg-amber-50/90 text-amber-950 border border-amber-200 shadow-sm'
          : 'bg-gradient-to-r from-amber-950/40 to-slate-950/80 border border-amber-600/30 text-slate-300'
      } ${className}`}
    >
      <div className="flex items-start gap-2.5">
        <AlertTriangle className={`w-4 h-4 mt-0.5 shrink-0 ${isLightMode ? 'text-amber-600' : 'text-amber-400'}`} />
        <div className="space-y-1">
          <div className="font-semibold uppercase tracking-wider text-[11px] flex items-center gap-1.5">
            <span className={isLightMode ? 'text-amber-900' : 'text-amber-300'}>Decision Support Advisory</span>
            <span className={`text-[10px] font-normal ${isLightMode ? 'text-amber-700' : 'text-amber-400/70'}`}>
              | Human-in-the-Loop Protocol
            </span>
          </div>
          <p className={`leading-relaxed ${isLightMode ? 'text-slate-700' : 'text-slate-300/90'}`}>
            Evacuation corridors, danger perimeters, and hazard scenario projections are algorithmic decision-support tools and do <b>NOT</b> guarantee absolute safety. Always yield to directives from on-scene first responders and municipal emergency personnel.
          </p>
          <div className={`flex items-center gap-2 text-[11px] pt-0.5 ${isLightMode ? 'text-slate-600' : 'text-slate-400'}`}>
            <ShieldCheck className={`w-3.5 h-3.5 ${isLightMode ? 'text-emerald-600' : 'text-emerald-400'}`} />
            <span>Human commander authorization is required prior to emergency unit dispatch.</span>
          </div>
        </div>
      </div>
    </div>
  );
};
