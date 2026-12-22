import { useCallback, useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import {
  FlaskConical,
  RefreshCw,
  Database,
  Info,
  Clock,
  UserCheck,
  TriangleAlert,
  KeyRound,
  Languages,
  LayoutGrid,
  ListChecks,
} from 'lucide-react';
import api, { errorMessage } from '../services/api';
import { PageHeader, Spinner, ErrorState, EmptyState, Chip } from '../components/ui';
import { languageLabel, formatDate, formatMs } from '../lib/format';

/* ---------- Normalisation helpers (tolerant of pending/partial shapes) ---------- */

const STRATEGY_META = {
  deterministic: {
    label: 'Deterministic only',
    description: 'Rule-based checks, no LLM calls.',
    bar: 'bg-teal-500',
    dot: 'bg-teal-500',
    chip: 'border-teal-200 bg-teal-50 text-teal-700',
  },
  groq_only: {
    label: 'Groq only',
    description: 'LLM judgement without deterministic guardrails.',
    bar: 'bg-violet-500',
    dot: 'bg-violet-500',
    chip: 'border-violet-200 bg-violet-50 text-violet-700',
  },
  hybrid: {
    label: 'Hybrid (deterministic + Groq)',
    description: 'Deterministic checks first, Groq verification on top.',
    bar: 'bg-navy-900',
    dot: 'bg-navy-900',
    chip: 'border-slate-300 bg-slate-100 text-navy-800',
  },
};

function strategyMeta(key) {
  return (
    STRATEGY_META[key] || {
      label: String(key).replace(/_/g, ' '),
      description: '',
      bar: 'bg-slate-400',
      dot: 'bg-slate-400',
      chip: 'border-line bg-surface text-navy-700',
    }
  );
}

/** 0–1 fractions and 0–100 percentages both become a 0–100 number (or null). */
function pct(value) {
  if (value == null || Number.isNaN(Number(value))) return null;
  const n = Number(value);
  return n <= 1 ? n * 100 : n;
}

function pctLabel(value, digits = 1) {
  const p = pct(value);
  return p == null ? '—' : `${p.toFixed(digits)}%`;
}

function isCompleted(strategy) {
  if (!strategy || typeof strategy !== 'object') return false;
  const status = String(strategy.status || '').toLowerCase();
  if (['pending', 'not_run', 'not-run', 'skipped', 'unavailable', 'failed', 'error'].includes(status))
    return false;
  return Boolean(strategy.metrics && typeof strategy.metrics === 'object');
}

function isPending(strategy) {
  if (!strategy || typeof strategy !== 'object') return true;
  const status = String(strategy.status || '').toLowerCase();
  return !isCompleted(strategy) || ['pending', 'not_run', 'not-run'].includes(status);
}

/** per_language / per_category / by_* may be {key: {...}|count} or [{...}]. */
function entriesOf(value, keyField) {
  if (!value) return [];
  if (Array.isArray(value)) {
    return value.map((item, i) =>
      item && typeof item === 'object'
        ? { key: item[keyField] ?? item.name ?? item.key ?? String(i), ...item }
        : { key: String(i), value: item },
    );
  }
  if (typeof value === 'object') {
    return Object.entries(value).map(([key, v]) =>
      v && typeof v === 'object' ? { key, ...v } : { key, value: v, total: v },
    );
  }
  return [];
}

function countOf(value) {
  if (value == null) return null;
  if (Array.isArray(value)) return value.length;
  if (typeof value === 'number') return value;
  if (typeof value === 'object') return value.count ?? value.total ?? null;
  return null;
}

function listOf(value) {
  return Array.isArray(value) ? value : [];
}

function caseLabel(item) {
  if (item == null) return '';
  if (typeof item === 'string') return item;
  return (
    item.case_id ||
    item.id ||
    item.title ||
    item.reason ||
    item.error ||
    item.message ||
    JSON.stringify(item)
  );
}

/* ---------- Small visual pieces ---------- */

function Bar({ value, className = 'bg-teal-500', height = 'h-2.5' }) {
  const p = pct(value);
  return (
    <div className={`${height} w-full overflow-hidden rounded-full bg-slate-100`}>
      <motion.div
        initial={{ width: 0 }}
        animate={{ width: `${Math.min(100, Math.max(0, p ?? 0))}%` }}
        transition={{ duration: 0.5, ease: 'easeOut' }}
        className={`h-full rounded-full ${className}`}
      />
    </div>
  );
}

function Section({ icon: Icon, title, description, children, action }) {
  return (
    <section className="rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 font-display text-lg font-bold text-navy-900">
            {Icon && <Icon className="h-5 w-5 text-teal-600" />} {title}
          </h2>
          {description && <p className="mt-1 text-sm leading-relaxed text-muted">{description}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

function PendingCard({ strategyKey, strategy }) {
  const meta = strategyMeta(strategyKey);
  const message =
    strategy?.message || strategy?.reason || strategy?.detail || null;
  return (
    <div className="rounded-2xl border border-dashed border-amber-300 bg-amber-50/60 p-5">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`h-2.5 w-2.5 rounded-full ${meta.dot}`} />
        <h3 className="font-display text-[15px] font-bold text-navy-900">{meta.label}</h3>
        <Chip className="border-amber-300 bg-white text-amber-800">
          <Clock className="h-3 w-3" /> Pending - needs GROQ_API_KEY
        </Chip>
      </div>
      <p className="mt-2 text-sm leading-relaxed text-amber-900">
        {message ||
          'This strategy has not been run yet, so there are no results to show. No numbers are estimated or faked.'}
      </p>
      <p className="mt-1.5 flex items-start gap-1.5 text-[13px] leading-relaxed text-muted">
        <KeyRound className="mt-0.5 h-3.5 w-3.5 shrink-0" />
        Set <code className="rounded bg-white px-1 py-0.5 font-mono text-xs">GROQ_API_KEY</code> in
        the backend environment, rerun the benchmark, then refresh this page.
      </p>
    </div>
  );
}

const METRIC_ROWS = [
  ['accuracy', 'Accuracy'],
  ['precision', 'Precision'],
  ['recall', 'Recall'],
  ['f1', 'F1 score'],
];

function StrategyComparison({ strategies }) {
  const completed = strategies.filter(([, s]) => isCompleted(s));
  if (!completed.length) return null;
  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-x-5 gap-y-1.5 text-[13px] font-medium text-navy-700">
        {completed.map(([key]) => (
          <span key={key} className="flex items-center gap-1.5">
            <span className={`h-2.5 w-2.5 rounded-full ${strategyMeta(key).dot}`} />
            {strategyMeta(key).label}
          </span>
        ))}
      </div>
      <div className="space-y-5">
        {METRIC_ROWS.map(([metric, label]) => (
          <div key={metric}>
            <p className="mb-1.5 text-[13px] font-bold uppercase tracking-wide text-muted">{label}</p>
            <div className="space-y-1.5">
              {completed.map(([key, strategy]) => (
                <div key={key} className="flex items-center gap-3">
                  <span className="w-28 shrink-0 truncate text-[13px] font-medium text-navy-700 sm:w-40">
                    {strategyMeta(key).label}
                  </span>
                  <Bar value={strategy.metrics?.[metric]} className={strategyMeta(key).bar} />
                  <span className="w-16 shrink-0 text-right font-display text-sm font-bold text-navy-900">
                    {pctLabel(strategy.metrics?.[metric])}
                  </span>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      {/* Full metrics table */}
      <div className="slim-scroll mt-6 overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead>
            <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
              <th className="px-3 py-2.5 font-semibold">Strategy</th>
              <th className="px-3 py-2.5 font-semibold">Accuracy</th>
              <th className="px-3 py-2.5 font-semibold">Precision</th>
              <th className="px-3 py-2.5 font-semibold">Recall</th>
              <th className="px-3 py-2.5 font-semibold">F1</th>
              <th className="px-3 py-2.5 font-semibold">Missed unsafe</th>
              <th className="px-3 py-2.5 font-semibold">Blocked safe</th>
              <th className="px-3 py-2.5 font-semibold">Human review</th>
              <th className="px-3 py-2.5 font-semibold">Avg time</th>
            </tr>
          </thead>
          <tbody>
            {completed.map(([key, strategy]) => {
              const m = strategy.metrics || {};
              return (
                <tr key={key} className="border-b border-line/60 last:border-0">
                  <td className="px-3 py-2.5 font-semibold text-navy-900">
                    <span className={`mr-2 inline-block h-2 w-2 rounded-full ${strategyMeta(key).dot}`} />
                    {strategyMeta(key).label}
                  </td>
                  <td className="px-3 py-2.5">{pctLabel(m.accuracy)}</td>
                  <td className="px-3 py-2.5">{pctLabel(m.precision)}</td>
                  <td className="px-3 py-2.5">{pctLabel(m.recall)}</td>
                  <td className="px-3 py-2.5">{pctLabel(m.f1)}</td>
                  <td className="px-3 py-2.5">{m.missed_unsafe ?? '—'}</td>
                  <td className="px-3 py-2.5">{m.blocked_safe ?? '—'}</td>
                  <td className="px-3 py-2.5">{pctLabel(m.human_review_rate)}</td>
                  <td className="px-3 py-2.5">{formatMs(m.avg_processing_time_ms)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs leading-relaxed text-muted">
        “Missed unsafe” = unsafe corrections the strategy let through. “Blocked safe” = safe
        corrections it stopped. “Human review” = share of cases sent to a person instead of being
        decided automatically.
      </p>
    </div>
  );
}

function ConfusionMatrix({ strategy }) {
  const cm = strategy.confusion_matrix || strategy.metrics || {};
  const cells = [
    { key: 'tp', label: 'True positive', value: cm.tp, tone: 'bg-teal-600 text-white', sub: 'text-teal-100' },
    { key: 'fn', label: 'False negative', value: cm.fn, tone: 'bg-red-100 text-red-900', sub: 'text-red-700' },
    { key: 'fp', label: 'False positive', value: cm.fp, tone: 'bg-amber-100 text-amber-900', sub: 'text-amber-700' },
    { key: 'tn', label: 'True negative', value: cm.tn, tone: 'bg-slate-100 text-navy-900', sub: 'text-muted' },
  ];
  if (cells.every((c) => c.value == null))
    return <p className="text-sm text-muted">No confusion matrix was reported for this strategy.</p>;
  return (
    <div className="max-w-md">
      <div className="mb-1.5 grid grid-cols-[auto_1fr_1fr] items-center gap-1.5 text-center text-[11px] font-bold uppercase tracking-wide text-muted">
        <span className="w-20" />
        <span>Predicted positive</span>
        <span>Predicted negative</span>
      </div>
      {[0, 1].map((row) => (
        <div key={row} className="mb-1.5 grid grid-cols-[auto_1fr_1fr] items-stretch gap-1.5">
          <span className="flex w-20 items-center text-[11px] font-bold uppercase tracking-wide text-muted">
            {row === 0 ? 'Actual positive' : 'Actual negative'}
          </span>
          {cells.slice(row * 2, row * 2 + 2).map((cell) => (
            <div key={cell.key} className={`rounded-xl px-3 py-4 text-center ${cell.tone}`}>
              <p className="font-display text-2xl font-bold leading-none">{cell.value ?? '—'}</p>
              <p className={`mt-1 text-[11px] font-semibold uppercase tracking-wide ${cell.sub}`}>
                {cell.label} ({cell.key.toUpperCase()})
              </p>
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}

function BreakdownBars({ entries, labelFor, barClass }) {
  if (!entries.length) return <p className="text-sm text-muted">Not reported for this strategy.</p>;
  return (
    <div className="space-y-3">
      {entries.map((entry) => {
        const accuracy = entry.accuracy ?? entry.value;
        const total = entry.total ?? entry.count ?? entry.cases;
        return (
          <div key={entry.key} className="flex items-center gap-3">
            <span className="w-36 shrink-0 truncate text-sm font-medium text-navy-700" title={labelFor(entry.key)}>
              {labelFor(entry.key)}
            </span>
            <Bar value={accuracy} className={barClass} />
            <span className="w-24 shrink-0 text-right text-sm">
              <span className="font-display font-bold text-navy-900">{pctLabel(accuracy)}</span>
              {total != null && <span className="text-muted"> · n={total}</span>}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function CategoryTable({ entries }) {
  if (!entries.length) return <p className="text-sm text-muted">Not reported for this strategy.</p>;
  const has = (field) => entries.some((e) => e[field] != null);
  return (
    <div className="slim-scroll overflow-x-auto">
      <table className="w-full min-w-[520px] text-left text-sm">
        <thead>
          <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
            <th className="px-3 py-2.5 font-semibold">Category</th>
            <th className="px-3 py-2.5 font-semibold">Accuracy</th>
            {has('precision') && <th className="px-3 py-2.5 font-semibold">Precision</th>}
            {has('recall') && <th className="px-3 py-2.5 font-semibold">Recall</th>}
            {has('f1') && <th className="px-3 py-2.5 font-semibold">F1</th>}
            {has('human_review_rate') && <th className="px-3 py-2.5 font-semibold">Human review</th>}
            <th className="px-3 py-2.5 font-semibold">Cases</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => (
            <tr key={entry.key} className="border-b border-line/60 last:border-0">
              <td className="px-3 py-2.5 font-medium capitalize text-navy-900">
                {String(entry.key).replace(/_/g, ' ')}
              </td>
              <td className="px-3 py-2.5">
                <div className="flex items-center gap-2">
                  <div className="w-24"><Bar value={entry.accuracy ?? entry.value} height="h-2" /></div>
                  <span className="font-semibold">{pctLabel(entry.accuracy ?? entry.value)}</span>
                </div>
              </td>
              {has('precision') && <td className="px-3 py-2.5">{pctLabel(entry.precision)}</td>}
              {has('recall') && <td className="px-3 py-2.5">{pctLabel(entry.recall)}</td>}
              {has('f1') && <td className="px-3 py-2.5">{pctLabel(entry.f1)}</td>}
              {has('human_review_rate') && (
                <td className="px-3 py-2.5">{pctLabel(entry.human_review_rate)}</td>
              )}
              <td className="px-3 py-2.5">{entry.total ?? entry.count ?? entry.cases ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CountList({ title, value, tone }) {
  const count = countOf(value);
  const items = listOf(value);
  return (
    <div className={`rounded-2xl border p-4 ${tone}`}>
      <p className="font-display text-2xl font-bold leading-none">{count ?? '—'}</p>
      <p className="mt-1 text-xs font-semibold uppercase tracking-wide opacity-80">{title}</p>
      {items.length > 0 && (
        <details className="mt-2.5">
          <summary className="cursor-pointer text-[13px] font-semibold">Show cases</summary>
          <ul className="mt-1.5 max-h-40 space-y-1 overflow-y-auto text-[13px] leading-relaxed">
            {items.slice(0, 50).map((item, i) => (
              <li key={i} className="break-words">· {caseLabel(item)}</li>
            ))}
            {items.length > 50 && <li>…and {items.length - 50} more</li>}
          </ul>
        </details>
      )}
    </div>
  );
}

/* ---------- Page ---------- */

export default function Evaluation() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedKey, setSelectedKey] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await api.benchmarkResults());
    } catch (err) {
      setError(errorMessage(err, 'Could not load benchmark results.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const strategies = useMemo(() => {
    const raw = data?.strategies;
    if (!raw || typeof raw !== 'object') return [];
    const order = ['deterministic', 'groq_only', 'hybrid'];
    return Object.entries(raw).sort(
      (a, b) => (order.indexOf(a[0]) + 99) % 99 - ((order.indexOf(b[0]) + 99) % 99),
    );
  }, [data]);

  const completed = strategies.filter(([, s]) => isCompleted(s));
  const pending = strategies.filter(([, s]) => isPending(s));
  const selected =
    completed.find(([key]) => key === selectedKey) || completed[0] || null;

  const dataset = data?.dataset || {};
  const byLanguage = entriesOf(dataset.by_language, 'language');
  const byCategory = entriesOf(dataset.by_category, 'category');
  const notes = listOf(data?.notes).filter(Boolean);

  const refreshButton = (
    <button
      onClick={load}
      disabled={loading}
      className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 shadow-card transition hover:border-teal-500 hover:text-teal-700 disabled:opacity-50"
    >
      <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /> Refresh results
    </button>
  );

  const rerunNote = (
    <Section icon={Info} title="Methodology & how to rerun">
      {notes.length > 0 ? (
        <ul className="mb-4 space-y-1.5 text-sm leading-relaxed text-muted">
          {notes.map((note, i) => (
            <li key={i} className="flex gap-2">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-teal-500" />
              <span>{String(note)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mb-4 text-sm leading-relaxed text-muted">
          Each strategy is run over the same labelled benchmark cases (safe corrections that should
          be approved and unsafe ones that should be blocked or sent for human review), so the
          numbers above are directly comparable.
        </p>
      )}
      <div className="rounded-xl bg-surface px-4 py-3 text-sm leading-relaxed text-navy-700">
        <p className="font-semibold text-navy-900">To rerun the benchmark</p>
        <ol className="mt-1.5 list-decimal space-y-1 pl-5">
          <li>
            For the Groq and hybrid strategies, set{' '}
            <code className="rounded bg-white px-1 py-0.5 font-mono text-xs">GROQ_API_KEY</code> in
            the backend environment (see the project README / run guide for the exact benchmark
            command).
          </li>
          <li>Run the backend benchmark so it regenerates the results served by this page.</li>
          <li>Come back here and press “Refresh results”.</li>
        </ol>
        <p className="mt-2 text-[13px] text-muted">
          Strategies that have not run are shown as pending — their metrics are never estimated.
        </p>
      </div>
    </Section>
  );

  if (loading && !data) {
    return (
      <div>
        <PageHeader title="Evaluation dashboard" description="Benchmark results for BhashaGuard’s verification strategies." />
        <Spinner label="Loading benchmark results…" />
      </div>
    );
  }

  if (error && !data) {
    return (
      <div>
        <PageHeader title="Evaluation dashboard" description="Benchmark results for BhashaGuard’s verification strategies." actions={refreshButton} />
        <ErrorState message={error} onRetry={load} />
      </div>
    );
  }

  const nothingRun = strategies.length === 0 || completed.length === 0;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Evaluation dashboard"
        description={
          data?.generated_at
            ? `Benchmark generated ${formatDate(data.generated_at)}. Deterministic, Groq-only and hybrid verification compared on the same labelled cases.`
            : 'Deterministic, Groq-only and hybrid verification compared on the same labelled cases.'
        }
        actions={refreshButton}
      />

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800" role="alert">
          Refresh failed: {error} Showing the last loaded results.
        </div>
      )}

      {/* Dataset summary */}
      <Section
        icon={Database}
        title="Benchmark dataset"
        description="Labelled cases every strategy is judged on, across English, Hindi, Bengali, Assamese and Telugu (తెలుగు) where reported by the benchmark."
      >
        {dataset.total == null && !byLanguage.length && !byCategory.length ? (
          <p className="text-sm text-muted">Dataset summary has not been reported yet.</p>
        ) : (
          <div className="grid gap-5 md:grid-cols-3">
            <div className="rounded-2xl bg-surface p-4 text-center">
              <p className="font-display text-3xl font-bold text-navy-900">{dataset.total ?? '—'}</p>
              <p className="mt-1 text-xs font-semibold uppercase tracking-wide text-muted">Total cases</p>
            </div>
            <div>
              <p className="mb-2 text-[13px] font-bold uppercase tracking-wide text-muted">By language</p>
              <div className="flex flex-wrap gap-1.5">
                {byLanguage.length ? (
                  byLanguage.map((entry) => (
                    <Chip key={entry.key} className="border-teal-200 bg-teal-50 text-teal-700">
                      {languageLabel(entry.key)} · {entry.total ?? entry.count ?? entry.value ?? '—'}
                    </Chip>
                  ))
                ) : (
                  <span className="text-sm text-muted">Not reported</span>
                )}
              </div>
            </div>
            <div>
              <p className="mb-2 text-[13px] font-bold uppercase tracking-wide text-muted">By category</p>
              <div className="flex flex-wrap gap-1.5">
                {byCategory.length ? (
                  byCategory.map((entry) => (
                    <Chip key={entry.key} className="border-line bg-surface capitalize text-navy-700">
                      {String(entry.key).replace(/_/g, ' ')} · {entry.total ?? entry.count ?? entry.value ?? '—'}
                    </Chip>
                  ))
                ) : (
                  <span className="text-sm text-muted">Not reported</span>
                )}
              </div>
            </div>
          </div>
        )}
      </Section>

      {nothingRun ? (
        <EmptyState
          icon={FlaskConical}
          title="No benchmark results yet"
          description="No strategy has completed a run. The deterministic strategy needs no API key; Groq-only and hybrid are Pending - needs GROQ_API_KEY. Rerun the backend benchmark, then refresh."
          action={refreshButton}
        />
      ) : (
        <Section
          icon={FlaskConical}
          title="Strategy comparison"
          description="Accuracy, precision, recall and F1 on the same cases. Higher is better."
        >
          <StrategyComparison strategies={strategies} />
        </Section>
      )}

      {pending.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2">
          {pending.map(([key, strategy]) => (
            <PendingCard key={key} strategyKey={key} strategy={strategy} />
          ))}
        </div>
      )}

      {selected && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold text-navy-700">Detail for:</span>
            {completed.map(([key]) => (
              <button
                key={key}
                onClick={() => setSelectedKey(key)}
                className={`rounded-lg px-3 py-1.5 text-[13px] font-semibold transition ${
                  selected[0] === key
                    ? 'bg-navy-900 text-white'
                    : 'border border-line bg-white text-navy-700 hover:border-teal-400'
                }`}
              >
                {strategyMeta(key).label}
              </button>
            ))}
          </div>

          <div className="grid items-start gap-5 xl:grid-cols-2">
            <Section
              icon={LayoutGrid}
              title={`Confusion matrix — ${strategyMeta(selected[0]).label}`}
              description="Where the strategy agreed or disagreed with the labelled truth."
            >
              <ConfusionMatrix strategy={selected[1]} />
              <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
                <CountList title="Abstentions" value={selected[1].abstentions} tone="border-amber-200 bg-amber-50 text-amber-900" />
                <CountList title="Failures" value={selected[1].failures} tone="border-red-200 bg-red-50 text-red-900" />
                <div className="rounded-2xl border border-line bg-surface p-4 text-navy-900">
                  <p className="flex items-center gap-1.5 font-display text-2xl font-bold leading-none">
                    <UserCheck className="h-5 w-5 text-amber-600" />
                    {pctLabel(selected[1].metrics?.human_review_rate)}
                  </p>
                  <p className="mt-1 text-xs font-semibold uppercase tracking-wide text-muted">Human-review rate</p>
                </div>
                <div className="rounded-2xl border border-line bg-surface p-4 text-navy-900">
                  <p className="font-display text-2xl font-bold leading-none">
                    {countOf(selected[1].cases) ?? dataset.total ?? '—'}
                  </p>
                  <p className="mt-1 text-xs font-semibold uppercase tracking-wide text-muted">Cases evaluated</p>
                </div>
              </div>
              {(countOf(selected[1].failures) ?? 0) > 0 && (
                <p className="mt-3 flex items-start gap-1.5 text-[13px] leading-relaxed text-red-800">
                  <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />
                  Failures are cases the strategy could not process (for example an API error) —
                  they are counted separately, not hidden inside the accuracy.
                </p>
              )}
            </Section>

            <div className="space-y-5">
              <Section
                icon={Languages}
                title={`Language-wise accuracy — ${strategyMeta(selected[0]).label}`}
              >
                <BreakdownBars
                  entries={entriesOf(selected[1].per_language, 'language')}
                  labelFor={(key) => languageLabel(key)}
                  barClass={strategyMeta(selected[0]).bar}
                />
              </Section>
              <Section
                icon={ListChecks}
                title={`Category-wise performance — ${strategyMeta(selected[0]).label}`}
              >
                <CategoryTable entries={entriesOf(selected[1].per_category, 'category')} />
              </Section>
            </div>
          </div>
        </>
      )}

      {rerunNote}
    </div>
  );
}
