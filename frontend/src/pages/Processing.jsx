import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  FileUp,
  Languages,
  SpellCheck,
  GitCompareArrows,
  ShieldCheck,
  ClipboardCheck,
  Check,
  Loader2,
  X,
  Minus,
  Clock,
  RotateCcw,
  ArrowLeft,
} from 'lucide-react';
import api, { errorMessage } from '../services/api';
import { PageHeader, ErrorState, AiUnavailableBanner, Chip } from '../components/ui';
import { formatMs } from '../lib/format';

const AGENT_ICONS = {
  extraction: FileUp,
  language_detection: Languages,
  proofreading: SpellCheck,
  consistency: GitCompareArrows,
  comparison: GitCompareArrows,
  section_alignment: GitCompareArrows,
  discrepancy_detection: GitCompareArrows,
  verification: ShieldCheck,
  final_review: ClipboardCheck,
};

const AGENT_FALLBACK_LABELS = {
  extraction: 'Document extraction',
  language_detection: 'Language detection',
  proofreading: 'Proofreading',
  consistency: 'Consistency check',
  comparison: 'Document comparison',
  section_alignment: 'Section alignment',
  discrepancy_detection: 'Discrepancy detection',
  verification: 'Meaning verification',
  final_review: 'Final review',
};

function StatusIcon({ status }) {
  if (status === 'completed')
    return (
      <span className="flex h-9 w-9 items-center justify-center rounded-full bg-teal-600 text-white">
        <Check className="h-5 w-5" strokeWidth={3} />
      </span>
    );
  if (status === 'running')
    return (
      <span className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-600 text-white">
        <Loader2 className="h-5 w-5 animate-spin" />
      </span>
    );
  if (status === 'failed')
    return (
      <span className="flex h-9 w-9 items-center justify-center rounded-full bg-red-600 text-white">
        <X className="h-5 w-5" strokeWidth={3} />
      </span>
    );
  if (status === 'skipped')
    return (
      <span className="flex h-9 w-9 items-center justify-center rounded-full bg-slate-200 text-slate-500">
        <Minus className="h-5 w-5" strokeWidth={3} />
      </span>
    );
  return (
    <span className="flex h-9 w-9 items-center justify-center rounded-full border-2 border-line bg-white text-slate-300">
      <Clock className="h-4 w-4" />
    </span>
  );
}

const STATUS_TEXT = {
  pending: 'Waiting',
  running: 'Running…',
  completed: 'Completed',
  failed: 'Failed',
  skipped: 'Skipped',
};

export default function Processing() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [status, setStatus] = useState(null);
  const [pollError, setPollError] = useState(null);
  const [retrying, setRetrying] = useState(false);
  const navigatedRef = useRef(false);
  const failuresRef = useRef(0);

  useEffect(() => {
    let cancelled = false;
    let timer;

    const poll = async () => {
      try {
        const data = await api.status(id);
        if (cancelled) return;
        failuresRef.current = 0;
        setPollError(null);
        setStatus(data);

        if (data.status === 'completed' && !navigatedRef.current) {
          navigatedRef.current = true;
          // Route to comparison view for comparison-mode documents.
          let destination = `/review/${id}`;
          try {
            const results = await api.results(id);
            if (results.mode === 'comparison') destination = `/comparison/${id}`;
          } catch {
            /* fall through to review */
          }
          if (!cancelled) navigate(destination, { replace: true });
          return;
        }
        if (data.status === 'failed') return; // stop polling, show error state
        timer = setTimeout(poll, 1000);
      } catch (err) {
        if (cancelled) return;
        failuresRef.current += 1;
        if (failuresRef.current >= 5) {
          setPollError(errorMessage(err, 'Lost contact with the backend while processing.'));
          return;
        }
        timer = setTimeout(poll, 1500);
      }
    };

    poll();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [id, navigate]);

  const retry = async () => {
    setRetrying(true);
    setPollError(null);
    navigatedRef.current = false;
    failuresRef.current = 0;
    try {
      await api.analyze(id);
      setStatus((prev) => (prev ? { ...prev, status: 'processing', error: null } : prev));
      // Reload the page state by re-mounting the poller via navigation to self.
      navigate(0);
    } catch (err) {
      setPollError(errorMessage(err, 'Could not restart analysis.'));
      setRetrying(false);
    }
  };

  const agents = status?.agents || [];
  const failed = status?.status === 'failed';

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Analyzing your document"
        description="Each agent below reports its real status from the backend — findings and timings appear as they complete."
      />

      {status && status.ai_available === false && (
        <AiUnavailableBanner className="mb-6" />
      )}

      {pollError && !status && <ErrorState message={pollError} onRetry={() => navigate(0)} />}

      {!status && !pollError && (
        <div className="flex flex-col items-center gap-3 rounded-2xl border border-line bg-white py-16 shadow-card">
          <Loader2 className="h-8 w-8 animate-spin text-teal-600" />
          <p className="text-sm font-medium text-muted">Contacting the analysis pipeline…</p>
        </div>
      )}

      {status && (
        <div className="rounded-3xl border border-line bg-white p-5 shadow-card sm:p-7">
          <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              {status.status === 'processing' || status.status === 'uploaded' ? (
                <Loader2 className="h-5 w-5 animate-spin text-teal-600" />
              ) : failed ? (
                <X className="h-5 w-5 text-red-600" />
              ) : (
                <Check className="h-5 w-5 text-teal-600" />
              )}
              <p className="font-display text-base font-bold capitalize text-navy-900">
                {status.status === 'uploaded' ? 'Queued for analysis' : status.status}
              </p>
            </div>
            {status.processing_time_ms != null && (
              <Chip className="border-line bg-surface text-navy-700">
                <Clock className="h-3 w-3" /> Total {formatMs(status.processing_time_ms)}
              </Chip>
            )}
          </div>

          <ol className="relative space-y-1">
            {agents.map((agent, i) => {
              const Icon = AGENT_ICONS[agent.name] || ClipboardCheck;
              const isLast = i === agents.length - 1;
              return (
                <motion.li
                  key={agent.name}
                  initial={{ opacity: 0, x: -10 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ duration: 0.3, delay: i * 0.05 }}
                  className="relative flex gap-4 pb-5 last:pb-0"
                >
                  {!isLast && (
                    <span
                      aria-hidden
                      className={`absolute left-[17px] top-10 h-[calc(100%-36px)] w-0.5 ${
                        agent.status === 'completed' ? 'bg-teal-500' : 'bg-line'
                      }`}
                    />
                  )}
                  <StatusIcon status={agent.status} />
                  <div
                    className={`min-w-0 flex-1 rounded-2xl border px-4 py-3 transition ${
                      agent.status === 'running'
                        ? 'border-blue-200 bg-blue-50/60'
                        : agent.status === 'failed'
                          ? 'border-red-200 bg-red-50/60'
                          : agent.status === 'completed'
                            ? 'border-teal-100 bg-teal-50/40'
                            : 'border-line bg-surface'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="flex items-center gap-2 font-display text-[15px] font-semibold text-navy-900">
                        <Icon className="h-4 w-4 text-teal-700" />
                        {agent.label || AGENT_FALLBACK_LABELS[agent.name] || agent.name}
                      </p>
                      <span
                        className={`text-xs font-bold uppercase tracking-wide ${
                          agent.status === 'completed'
                            ? 'text-teal-700'
                            : agent.status === 'running'
                              ? 'text-blue-700'
                              : agent.status === 'failed'
                                ? 'text-red-700'
                                : 'text-muted'
                        }`}
                      >
                        {STATUS_TEXT[agent.status] || agent.status}
                      </span>
                    </div>
                    {agent.message && (
                      <p className="mt-1 text-sm leading-relaxed text-muted">{agent.message}</p>
                    )}
                    {(agent.findings_count > 0 || agent.execution_time_ms != null) && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {agent.findings_count > 0 && (
                          <Chip className="border-violet-200 bg-violet-50 text-violet-700">
                            {agent.findings_count} finding{agent.findings_count === 1 ? '' : 's'}
                          </Chip>
                        )}
                        {agent.execution_time_ms != null && (
                          <Chip className="border-line bg-white text-navy-700">
                            <Clock className="h-3 w-3" /> {formatMs(agent.execution_time_ms)}
                          </Chip>
                        )}
                      </div>
                    )}
                  </div>
                </motion.li>
              );
            })}
            {agents.length === 0 && (
              <li className="py-8 text-center text-sm text-muted">
                Waiting for the pipeline to report its first step…
              </li>
            )}
          </ol>

          {failed && (
            <div className="mt-6 rounded-2xl border border-red-200 bg-red-50 px-5 py-4">
              <p className="font-display text-[15px] font-bold text-red-900">Analysis failed</p>
              <p className="mt-1 text-sm leading-relaxed text-red-800">
                {status.error || 'The backend reported a failure without details.'}
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  onClick={retry}
                  disabled={retrying}
                  className="inline-flex items-center gap-2 rounded-xl bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-navy-700 disabled:opacity-60"
                >
                  {retrying ? <Loader2 className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />}
                  Retry analysis
                </button>
                <Link
                  to="/dashboard"
                  className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 transition hover:border-teal-500"
                >
                  <ArrowLeft className="h-4 w-4" /> Back to dashboard
                </Link>
              </div>
            </div>
          )}

          {pollError && status && !failed && (
            <p className="mt-4 text-center text-sm font-medium text-amber-700">{pollError}</p>
          )}

          {!failed && status.status !== 'completed' && (
            <p className="mt-6 text-center text-xs text-muted">
              You will be taken to the review automatically when analysis completes.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
