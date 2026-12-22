import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  FileText,
  SpellCheck,
  Type,
  AlignLeft,
  Languages,
  ShieldAlert,
  CheckCircle2,
  Clock,
  Hourglass,
  XCircle,
  GitCompareArrows,
  ArrowRight,
} from 'lucide-react';
import api, { errorMessage } from '../services/api';
import { PageHeader, Spinner, ErrorState, EmptyState, ExportButtons, StatCard, Chip } from '../components/ui';
import { MeaningProtectionList } from '../components/review';
import {
  categoryMeta,
  severityMeta,
  verificationMeta,
  discrepancyLabel,
  languageLabel,
  normalizeLanguageCode,
  formatMs,
  formatDate,
} from '../lib/format';

export default function Report() {
  const { id } = useParams();
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setReport(await api.report(id));
    } catch (err) {
      setError(errorMessage(err, 'Could not load the report.'));
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  if (!report && !error) return <Spinner label="Generating report…" />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  const stats = report.stats || {};
  const findings = report.findings || [];
  const discrepancies = report.discrepancies || [];
  const blocked = report.meaning_protection || [];

  const cards = [
    { icon: FileText, label: 'Total words', value: stats.total_words ?? '—', sub: `${stats.total_paragraphs ?? '—'} paragraphs` },
    { icon: SpellCheck, label: 'Total findings', value: stats.total_findings ?? findings.length, sub: 'Across all agents', accent: 'bg-violet-50 text-violet-600' },
    { icon: Type, label: 'Spelling errors', value: stats.spelling_errors ?? '—', accent: 'bg-red-50 text-red-600' },
    { icon: AlignLeft, label: 'Grammar errors', value: stats.grammar_errors ?? '—', accent: 'bg-blue-50 text-blue-600' },
    { icon: FileText, label: 'Formatting issues', value: stats.formatting_issues ?? '—', accent: 'bg-orange-50 text-orange-600' },
    { icon: Languages, label: 'Cross-language discrepancies', value: stats.cross_language_discrepancies ?? discrepancies.length, accent: 'bg-violet-50 text-violet-600' },
    { icon: ShieldAlert, label: 'Unsafe corrections blocked', value: stats.unsafe_corrections_blocked ?? blocked.length, sub: 'Meaning protection', accent: 'bg-red-50 text-red-700' },
    { icon: CheckCircle2, label: 'Accepted corrections', value: stats.accepted_corrections ?? '—', accent: 'bg-teal-50 text-teal-700' },
    { icon: Hourglass, label: 'Pending corrections', value: stats.pending_corrections ?? '—', accent: 'bg-amber-50 text-amber-600' },
    { icon: XCircle, label: 'Rejected corrections', value: stats.rejected_corrections ?? '—', accent: 'bg-slate-100 text-slate-600' },
    { icon: Clock, label: 'Processing time', value: formatMs(stats.processing_time_ms), accent: 'bg-blue-50 text-blue-600' },
    {
      icon: Languages,
      label: 'Detected languages',
      value:
        [...new Set((stats.detected_languages || []).map(normalizeLanguageCode).filter(Boolean))]
          .length || '—',
      sub:
        (stats.detected_languages || []).map((l) => languageLabel(l)).join(' · ') || undefined,
      accent: 'bg-teal-50 text-teal-700',
    },
  ];

  return (
    <div>
      <PageHeader
        title="Analysis report"
        description={
          report.generated_at
            ? `Generated ${formatDate(report.generated_at)} · Document ${id}`
            : `Document ${id}`
        }
        actions={
          <>
            <Link
              to={`/review/${id}`}
              className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 shadow-card transition hover:border-teal-500 hover:text-teal-700"
            >
              <SpellCheck className="h-4 w-4 text-teal-600" /> Review corrections
            </Link>
            <Link
              to={`/comparison/${id}`}
              className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 shadow-card transition hover:border-violet-400 hover:text-violet-700"
            >
              <GitCompareArrows className="h-4 w-4 text-violet-600" /> Comparison
            </Link>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-4">
        {cards.map((card) => (
          <StatCard key={card.label} {...card} />
        ))}
      </div>

      <section className="mt-6 rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6">
        <h2 className="font-display text-lg font-bold text-navy-900">Export</h2>
        <p className="mb-4 mt-1 text-sm text-muted">
          Corrected DOCX (accepted corrections only), full report, correction history and
          discrepancy report.
        </p>
        <ExportButtons documentId={id} />
      </section>

      {discrepancies.length > 0 && (
        <section className="mt-6 rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-lg font-bold text-navy-900">
              Cross-language discrepancies ({discrepancies.length})
            </h2>
            <Link to={`/comparison/${id}`} className="inline-flex items-center gap-1 text-sm font-semibold text-teal-700 hover:underline">
              Open comparison <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <ul className="space-y-3">
            {discrepancies.map((d) => (
              <li key={d.discrepancy_id} className="rounded-2xl border border-line bg-surface px-4 py-3">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-display text-sm font-bold text-navy-900">{discrepancyLabel(d.kind)}</span>
                  <Chip className={severityMeta(d.severity).chip}>{severityMeta(d.severity).label}</Chip>
                  {(d.values || []).map((v, i) => (
                    <Chip key={i} className="border-line bg-white text-navy-700">
                      {v.filename}
                      {v.language ? ` · ${languageLabel(v.language)}` : ''}:{' '}
                      <span className="font-bold">{v.value ?? 'Missing / not stated'}</span>
                    </Chip>
                  ))}
                </div>
                {d.explanation && <p className="mt-1.5 text-sm leading-relaxed text-muted">{d.explanation}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="mt-6 rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6">
        <h2 className="flex items-center gap-2 font-display text-lg font-bold text-navy-900">
          <ShieldAlert className="h-5 w-5 text-red-700" /> Meaning Protection — blocked corrections ({blocked.length})
        </h2>
        <div className="mt-4">
          <MeaningProtectionList items={blocked} />
        </div>
      </section>

      <section className="mt-6 rounded-3xl border border-line bg-white shadow-card">
        <h2 className="px-5 pt-5 font-display text-lg font-bold text-navy-900 sm:px-6">
          All findings ({findings.length})
        </h2>
        {findings.length === 0 ? (
          <div className="p-5 sm:p-6">
            <EmptyState
              icon={CheckCircle2}
              title="No findings"
              description="This analysis produced no correction suggestions."
            />
          </div>
        ) : (
          <div className="slim-scroll mt-4 overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead>
                <tr className="border-y border-line bg-surface text-xs uppercase tracking-wide text-muted">
                  <th className="px-5 py-3 font-semibold">Category</th>
                  <th className="px-3 py-3 font-semibold">Original</th>
                  <th className="px-3 py-3 font-semibold">Suggested</th>
                  <th className="px-3 py-3 font-semibold">Severity</th>
                  <th className="px-3 py-3 font-semibold">Verification</th>
                  <th className="px-5 py-3 font-semibold">Your decision</th>
                </tr>
              </thead>
              <tbody>
                {findings.map((f) => (
                  <tr key={f.error_id} className="border-b border-line/70 last:border-0 hover:bg-surface/70">
                    <td className="px-5 py-3">
                      <Chip className={categoryMeta(f.error_type).chip}>{categoryMeta(f.error_type).label}</Chip>
                    </td>
                    <td className="max-w-[220px] px-3 py-3">
                      <span className="text-red-800 line-through decoration-red-300">{f.original_text}</span>
                      {f.explanation && <p className="mt-0.5 line-clamp-2 text-xs text-muted">{f.explanation}</p>}
                    </td>
                    <td className="max-w-[220px] px-3 py-3 font-medium text-teal-800">{f.suggested_text}</td>
                    <td className="px-3 py-3">
                      <Chip className={severityMeta(f.severity).chip}>{severityMeta(f.severity).label}</Chip>
                    </td>
                    <td className="px-3 py-3">
                      <Chip className={verificationMeta(f.verification_status).chip}>
                        {verificationMeta(f.verification_status).label}
                      </Chip>
                    </td>
                    <td className="px-5 py-3">
                      <Chip
                        className={
                          f.user_status === 'accepted'
                            ? 'border-green-200 bg-green-50 text-green-700'
                            : f.user_status === 'rejected'
                              ? 'border-slate-300 bg-slate-100 text-slate-600'
                              : 'border-amber-200 bg-amber-50 text-amber-700'
                        }
                      >
                        {(f.user_status || 'pending').replace(/^\w/, (c) => c.toUpperCase())}
                      </Chip>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
