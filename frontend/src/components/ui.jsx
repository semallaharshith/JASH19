import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  ShieldCheck,
  Info,
  TriangleAlert,
  Loader2,
  Inbox,
  CircleAlert,
  RefreshCw,
  Download,
  FileText,
  FileClock,
  GitCompareArrows,
  FileDown,
} from 'lucide-react';
import api from '../services/api';

/* ---------- Health context ---------- */
const HealthContext = createContext({ health: null, healthError: null, refreshHealth: () => {} });

export function HealthProvider({ children }) {
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState(null);

  const refreshHealth = useCallback(async () => {
    try {
      const data = await api.health();
      setHealth(data);
      setHealthError(null);
    } catch {
      setHealth(null);
      setHealthError('Backend unreachable');
    }
  }, []);

  useEffect(() => {
    refreshHealth();
  }, [refreshHealth]);

  return (
    <HealthContext.Provider value={{ health, healthError, refreshHealth }}>
      {children}
    </HealthContext.Provider>
  );
}

export function useHealth() {
  return useContext(HealthContext);
}

export function HealthBadge() {
  const { health, healthError } = useHealth();
  if (healthError) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-red-200 bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700">
        <span className="h-1.5 w-1.5 rounded-full bg-red-500" /> Backend offline
      </span>
    );
  }
  if (!health) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-white px-2.5 py-1 text-xs font-medium text-muted">
        <Loader2 className="h-3 w-3 animate-spin" /> Checking backend…
      </span>
    );
  }
  if (!health.ai_available) {
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800"
        title={health.message || 'AI unavailable — deterministic checks only'}
      >
        <span className="h-1.5 w-1.5 rounded-full bg-amber-500" /> AI unavailable · deterministic checks only
      </span>
    );
  }
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border border-teal-200 bg-teal-50 px-2.5 py-1 text-xs font-medium text-teal-700"
      title={health.groq_model ? `Model: ${health.groq_model}` : undefined}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-teal-500" /> AI ready
      {health.groq_model ? <span className="hidden text-teal-600/80 sm:inline">· {health.groq_model}</span> : null}
    </span>
  );
}

/* ---------- Brand ---------- */
export function Logo({ dark = false, compact = false }) {
  return (
    <Link to="/" className="flex items-center gap-2.5" aria-label="BhashaGuard AI home">
      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 to-teal-700 text-white shadow-card">
        <ShieldCheck className="h-5 w-5" strokeWidth={2.2} />
      </span>
      {!compact && (
        <span className={`font-display text-lg font-bold tracking-tight ${dark ? 'text-white' : 'text-navy-900'}`}>
          BhashaGuard <span className="text-teal-600">AI</span>
        </span>
      )}
    </Link>
  );
}

/* ---------- Disclosure / AI banners ---------- */
export function DisclosureBanner({ className = '' }) {
  return (
    <div
      className={`flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-[13px] leading-relaxed text-amber-900 ${className}`}
      role="note"
    >
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
      <p>
        <span className="font-semibold">Privacy note:</span> document text is sent to an external AI
        API (Groq) for analysis. For this demo, please use synthetic, non-confidential documents only.
      </p>
    </div>
  );
}

export function AiUnavailableBanner({ message, className = '' }) {
  return (
    <div
      className={`flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-[13px] leading-relaxed text-amber-900 ${className}`}
      role="alert"
    >
      <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
      <p>
        <span className="font-semibold">AI is currently unavailable.</span>{' '}
        {message ||
          'Only deterministic checks (formatting, numbers, dates, repeated words and meaning-protection rules) will run. AI proofreading and cross-language semantic checks are skipped — no results are faked.'}
      </p>
    </div>
  );
}

/* ---------- States ---------- */
export function Spinner({ label = 'Loading…' }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-16 text-muted">
      <Loader2 className="h-7 w-7 animate-spin text-teal-600" />
      <p className="text-sm font-medium">{label}</p>
    </div>
  );
}

export function EmptyState({ icon: Icon = Inbox, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-line bg-white px-6 py-14 text-center">
      <span className="mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-teal-50 text-teal-600">
        <Icon className="h-6 w-6" />
      </span>
      <h3 className="font-display text-base font-semibold text-navy-900">{title}</h3>
      {description && <p className="mt-1.5 max-w-sm text-sm leading-relaxed text-muted">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-red-200 bg-red-50/60 px-6 py-14 text-center">
      <span className="mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-red-100 text-red-600">
        <CircleAlert className="h-6 w-6" />
      </span>
      <h3 className="font-display text-base font-semibold text-navy-900">Something went wrong</h3>
      <p className="mt-1.5 max-w-md text-sm leading-relaxed text-red-800">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-5 inline-flex items-center gap-2 rounded-lg bg-navy-900 px-4 py-2 text-sm font-semibold text-white transition hover:bg-navy-700"
        >
          <RefreshCw className="h-4 w-4" /> Try again
        </button>
      )}
    </div>
  );
}

/* ---------- Cards / chips ---------- */
export function StatCard({ icon: Icon, label, value, sub, accent = 'text-teal-600 bg-teal-50' }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="rounded-2xl border border-line bg-white p-5 shadow-card"
    >
      <div className="flex items-center justify-between">
        <p className="text-[13px] font-medium text-muted">{label}</p>
        {Icon && (
          <span className={`flex h-8 w-8 items-center justify-center rounded-lg ${accent}`}>
            <Icon className="h-4 w-4" />
          </span>
        )}
      </div>
      <p className="mt-2 font-display text-3xl font-bold tracking-tight text-navy-900">{value}</p>
      {sub && <p className="mt-1 text-xs text-muted">{sub}</p>}
    </motion.div>
  );
}

export function Chip({ className = '', children }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${className}`}
    >
      {children}
    </span>
  );
}

export function PageHeader({ title, description, actions }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="font-display text-2xl font-bold tracking-tight text-navy-900 sm:text-3xl">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm leading-relaxed text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

/* ---------- Export buttons ---------- */
const EXPORT_META = {
  docx: { label: 'Corrected DOCX', icon: FileDown },
  report: { label: 'Report', icon: FileText },
  history: { label: 'Correction history', icon: FileClock },
  discrepancy: { label: 'Comparison report', icon: GitCompareArrows },
};

export function ExportButtons({ documentId, formats = ['docx', 'report', 'history', 'discrepancy'], size = 'md' }) {
  const pad = size === 'sm' ? 'px-2.5 py-1.5 text-xs' : 'px-3.5 py-2 text-sm';
  return (
    <div className="flex flex-wrap items-center gap-2">
      {formats.map((format) => {
        const meta = EXPORT_META[format];
        if (!meta) return null;
        const Icon = meta.icon;
        return (
          <a
            key={format}
            href={api.exportUrl(documentId, format)}
            download
            className={`inline-flex items-center gap-1.5 rounded-lg border border-line bg-white font-semibold text-navy-700 shadow-card transition hover:border-teal-500 hover:text-teal-700 ${pad}`}
          >
            <Icon className="h-4 w-4 text-teal-600" />
            {meta.label}
            <Download className="h-3.5 w-3.5 text-muted" />
          </a>
        );
      })}
    </div>
  );
}
