import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  Undo2,
  CheckCheck,
  Download,
  PartyPopper,
  Loader2,
  CheckCircle2,
  CircleAlert,
  X,
  ChevronDown,
} from 'lucide-react';
import api, { errorMessage, errorStatus } from '../services/api';
import {
  PageHeader,
  Spinner,
  ErrorState,
  EmptyState,
  ExportButtons,
  AiUnavailableBanner,
} from '../components/ui';
import {
  HighlightedParagraph,
  Legend,
  SuggestionCard,
  MeaningProtectionList,
  reviewStatus,
} from '../components/review';
import { languageLabel } from '../lib/format';

/**
 * Simple proofreading review (redesigned after judge feedback that the old
 * page looked too complex):
 *   - three numbers only: total issues / safe corrections / meaning risks
 *   - four filters: All issues / Safe corrections / Needs review / Blocked
 *   - document left (60%), clean correction list right (40%)
 *   - bulk: accept all safe, undo last action, download corrected document
 * Technical detail stays available per-card ("View details"), in the
 * Advanced details section below, and on the Analysis Report page.
 * All actions call the real backend; unsafe corrections have no Accept
 * button here and are also refused by the backend (HTTP 409).
 */

const FILTERS = [
  ['all', 'All issues'],
  ['safe', 'Safe corrections'],
  ['review', 'Needs review'],
  ['blocked', 'Blocked'],
];

/**
 * Bulk-accept candidates: pending + verified APPROVED only, with
 * conflicting corrections removed (same document/paragraph overlapping
 * spans, or exact duplicates) so one click never applies two corrections
 * to the same text. Blocked / needs-review findings are never included.
 */
function safeBulkCandidates(findings) {
  const approved = findings.filter(
    (f) => f.user_status === 'pending' && f.verification_status === 'APPROVED',
  );
  const taken = [];
  const seen = new Set();
  return approved.filter((f) => {
    const dupKey = `${f.document_index ?? 0}|${f.paragraph_id}|${f.original_text}|${f.suggested_text}`;
    if (seen.has(dupKey)) return false;
    seen.add(dupKey);
    const hasSpan = Number.isInteger(f.start_offset) && Number.isInteger(f.end_offset);
    if (hasSpan) {
      const clash = taken.some(
        (t) =>
          t.doc === (f.document_index ?? 0) &&
          t.para === f.paragraph_id &&
          f.start_offset < t.end &&
          t.start < f.end_offset,
      );
      if (clash) return false;
      taken.push({
        doc: f.document_index ?? 0,
        para: f.paragraph_id,
        start: f.start_offset,
        end: f.end_offset,
      });
    }
    return true;
  });
}

export default function Review() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [results, setResults] = useState(null);
  const [error, setError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [activeDoc, setActiveDoc] = useState(0);
  const [filter, setFilter] = useState('all');
  const [busyIds, setBusyIds] = useState(new Set());
  const [bulkBusy, setBulkBusy] = useState(false);
  const [cardErrors, setCardErrors] = useState({});
  const [toast, setToast] = useState(null);
  const toastTimer = useRef(null);
  const highlightRefs = useRef(new Map());
  const cardRefs = useRef(new Map());

  const showToast = useCallback((kind, message) => {
    setToast({ kind, message });
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(null), 6000);
  }, []);

  const setCardError = useCallback((errorId, message) => {
    setCardErrors((prev) => {
      const next = { ...prev };
      if (message) next[errorId] = message;
      else delete next[errorId];
      return next;
    });
  }, []);

  const load = useCallback(async () => {
    setError(null);
    try {
      const data = await api.results(id);
      if (data.status === 'processing' || data.status === 'uploaded') {
        navigate(`/processing/${id}`, { replace: true });
        return;
      }
      setResults(data);
    } catch (err) {
      setError(errorMessage(err, 'Could not load the review results.'));
    }
  }, [id, navigate]);

  useEffect(() => {
    load();
  }, [load]);

  /** Silent resync after an action; never blanks the page on failure. */
  const refresh = useCallback(async () => {
    try {
      const data = await api.results(id);
      if (data.status !== 'processing' && data.status !== 'uploaded') setResults(data);
    } catch {
      /* keep current state; the action result already updated the UI */
    }
  }, [id]);

  const findings = useMemo(() => results?.findings || [], [results]);

  const counts = useMemo(
    () => ({
      all: findings.length,
      safe: findings.filter((f) => reviewStatus(f) === 'safe').length,
      review: findings.filter((f) => reviewStatus(f) === 'review').length,
      blocked: findings.filter((f) => reviewStatus(f) === 'blocked').length,
    }),
    [findings],
  );

  const visibleFindings = useMemo(
    () => (filter === 'all' ? findings : findings.filter((f) => reviewStatus(f) === filter)),
    [findings, filter],
  );

  const bulkCandidates = useMemo(() => safeBulkCandidates(findings), [findings]);
  const acceptedCount = findings.filter((f) => f.user_status === 'accepted').length;

  const scrollTo = (map, errorId) => {
    map.current.get(errorId)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };

  /** Click in the document -> focus its card (clearing the filter if needed). */
  const selectFromDocument = (finding) => {
    setSelectedId(finding.error_id);
    if (filter !== 'all' && reviewStatus(finding) !== filter) setFilter('all');
    setTimeout(() => scrollTo(cardRefs, finding.error_id), 80);
  };

  /** Click a card -> scroll to and highlight the text in the document. */
  const selectFromCard = (finding) => {
    setSelectedId(finding.error_id);
    if (typeof finding.document_index === 'number') setActiveDoc(finding.document_index);
    setTimeout(() => scrollTo(highlightRefs, finding.error_id), 80);
  };

  const withBusy = async (errorId, fn) => {
    setBusyIds((prev) => new Set(prev).add(errorId));
    try {
      return await fn();
    } finally {
      setBusyIds((prev) => {
        const next = new Set(prev);
        next.delete(errorId);
        return next;
      });
    }
  };

  const conflictMessage = (err, finding) => {
    const detail = errorMessage(err, '');
    if (reviewStatus(finding) === 'blocked')
      return detail || 'Unsafe correction blocked — it cannot be accepted or exported.';
    if (reviewStatus(finding) === 'review')
      return detail || 'This correction needs your own review before it can be accepted.';
    return detail || 'This action conflicts with the correction’s current status.';
  };

  const applyDecision = async (finding, decision) => {
    setActionError(null);
    setCardError(finding.error_id, null);
    await withBusy(finding.error_id, async () => {
      try {
        const res =
          decision === 'accepted'
            ? await api.accept(id, [finding.error_id])
            : await api.reject(id, [finding.error_id]);
        setResults((prev) => ({
          ...prev,
          stats: res.stats || prev.stats,
          findings: prev.findings.map((f) =>
            f.error_id === finding.error_id ? { ...f, user_status: decision } : f,
          ),
        }));
        showToast('success', decision === 'accepted' ? 'Correction accepted.' : 'Suggestion rejected.');
      } catch (err) {
        const message =
          errorStatus(err) === 409
            ? conflictMessage(err, finding)
            : errorMessage(err, 'Could not save your decision. Please try again.');
        setCardError(finding.error_id, message);
        showToast('error', message);
        if (errorStatus(err) === 409) refresh();
      }
    });
  };

  /** Manual resolution of a "Needs your review" finding. Returns true on success. */
  const resolveFinding = async (finding, decision, note) => {
    setActionError(null);
    setCardError(finding.error_id, null);
    return withBusy(finding.error_id, async () => {
      try {
        const res = await api.resolve(id, finding.error_id, decision, note);
        const userStatus = decision === 'accept' ? 'accepted' : 'rejected';
        setResults((prev) => ({
          ...prev,
          stats: res?.stats || prev.stats,
          findings: prev.findings.map((f) =>
            f.error_id === finding.error_id
              ? { ...f, ...(res?.finding || {}), user_status: res?.finding?.user_status || userStatus }
              : f,
          ),
        }));
        showToast(
          'success',
          decision === 'accept'
            ? 'Accepted by you — it will be included in the downloaded document.'
            : 'Rejected by you — it will not be applied.',
        );
        refresh();
        return true;
      } catch (err) {
        const message =
          errorStatus(err) === 409
            ? conflictMessage(err, finding)
            : errorMessage(err, 'Could not save your decision. Please try again.');
        setCardError(finding.error_id, message);
        showToast('error', message);
        if (errorStatus(err) === 409) refresh();
        return false;
      }
    });
  };

  const bulkAccept = async () => {
    if (!bulkCandidates.length) return;
    setBulkBusy(true);
    setActionError(null);
    try {
      const ids = bulkCandidates.map((f) => f.error_id);
      const res = await api.accept(id, ids);
      const idSet = new Set(ids);
      setResults((prev) => ({
        ...prev,
        stats: res.stats || prev.stats,
        findings: prev.findings.map((f) =>
          idSet.has(f.error_id) ? { ...f, user_status: 'accepted' } : f,
        ),
      }));
      showToast('success', `Accepted ${res.updated ?? ids.length} safe correction(s).`);
    } catch (err) {
      const message =
        errorStatus(err) === 409
          ? errorMessage(err, 'Some corrections could not be accepted. The list has been refreshed.')
          : errorMessage(err, 'Accepting all safe corrections failed.');
      setActionError(message);
      showToast('error', message);
      if (errorStatus(err) === 409) refresh();
    } finally {
      setBulkBusy(false);
    }
  };

  const undo = async () => {
    setActionError(null);
    try {
      await api.undo(id);
      await load();
      showToast('success', 'Last action undone.');
    } catch (err) {
      setActionError(errorMessage(err, 'Undo failed.'));
    }
  };

  const reset = async () => {
    if (!window.confirm('Reset all accept/reject decisions for this document?')) return;
    setActionError(null);
    try {
      await api.reset(id);
      await load();
    } catch (err) {
      setActionError(errorMessage(err, 'Reset failed.'));
    }
  };

  if (!results && !error) return <Spinner label="Loading review…" />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  const documents = results.documents || [];
  const doc = documents[activeDoc] || documents[0];

  const summary = [
    ['Total issues', counts.all, 'text-navy-900'],
    ['Safe corrections', counts.safe, 'text-green-700'],
    ['Meaning risks', counts.blocked, 'text-red-700'],
  ];

  return (
    <div>
      <PageHeader
        title="Review corrections"
        description="Click a highlighted mistake to see its suggestion. Accept the corrections you agree with, then download the corrected document."
      />

      {results.ai_available === false && (
        <AiUnavailableBanner message={results.ai_message} className="mb-5" />
      )}
      {actionError && (
        <div className="mb-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800" role="alert">
          {actionError}
        </div>
      )}

      {/* Three numbers, nothing else */}
      <div className="mb-5 grid grid-cols-3 gap-3">
        {summary.map(([label, value, colour]) => (
          <div key={label} className="rounded-2xl border border-line bg-white px-4 py-4 text-center shadow-card">
            <p className={`font-display text-3xl font-bold leading-none ${colour}`}>{value}</p>
            <p className="mt-1.5 text-[13px] font-medium text-muted">{label}</p>
          </div>
        ))}
      </div>

      {findings.length === 0 ? (
        <EmptyState
          icon={PartyPopper}
          title="No issues found — this document looks clean"
          description={
            results.ai_available === false
              ? 'Basic checks found nothing to fix. AI proofreading was unavailable for this run, so consider checking again when AI is back.'
              : 'No spelling, grammar, formatting or consistency issues were found.'
          }
          action={
            <a
              href={api.exportUrl(id, 'docx')}
              download
              className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-700"
            >
              <Download className="h-4 w-4" /> Download document
            </a>
          }
        />
      ) : (
        <>
          {/* Four simple filters + bulk actions */}
          <div className="mb-5 flex flex-wrap items-center gap-2">
            <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter corrections">
              {FILTERS.map(([value, label]) => (
                <button
                  key={value}
                  role="tab"
                  aria-selected={filter === value}
                  onClick={() => setFilter(value)}
                  className={`rounded-full px-3.5 py-2 text-sm font-semibold transition ${
                    filter === value
                      ? 'bg-navy-900 text-white'
                      : 'border border-line bg-white text-navy-700 hover:border-teal-500 hover:text-teal-700'
                  }`}
                >
                  {label} ({counts[value]})
                </button>
              ))}
            </div>
            <div className="ml-auto flex flex-wrap gap-2">
              <button
                onClick={bulkAccept}
                disabled={bulkBusy || bulkCandidates.length === 0}
                title="Accepts only verified safe corrections that do not conflict with each other. Blocked and needs-review items are never included."
                className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 px-3.5 py-2 text-sm font-semibold text-white transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {bulkBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCheck className="h-4 w-4" />}
                Accept all safe corrections ({bulkCandidates.length})
              </button>
              <button
                onClick={undo}
                className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-white px-3.5 py-2 text-sm font-semibold text-navy-700 shadow-card transition hover:border-teal-500 hover:text-teal-700"
              >
                <Undo2 className="h-4 w-4" /> Undo last action
              </button>
              <a
                href={api.exportUrl(id, 'docx')}
                download
                title={`Applies only the ${acceptedCount} correction(s) you accepted`}
                className="inline-flex items-center gap-1.5 rounded-xl bg-navy-900 px-3.5 py-2 text-sm font-semibold text-white shadow-card transition hover:bg-navy-700"
              >
                <Download className="h-4 w-4" /> Download corrected document
              </a>
            </div>
          </div>

          {/* Document 60% · corrections 40% */}
          <div className="grid items-start gap-5 lg:grid-cols-[3fr_2fr]">
            <section className="rounded-3xl border border-line bg-white shadow-card lg:sticky lg:top-24">
              <div className="border-b border-line px-6 py-4">
                {documents.length > 1 ? (
                  <div className="mb-2.5 flex flex-wrap gap-1.5">
                    {documents.map((d, i) => (
                      <button
                        key={i}
                        onClick={() => setActiveDoc(i)}
                        className={`rounded-lg px-3 py-1.5 text-[13px] font-semibold transition ${
                          activeDoc === i
                            ? 'bg-navy-900 text-white'
                            : 'bg-surface text-navy-700 hover:bg-slate-100'
                        }`}
                      >
                        {d.filename} · {languageLabel(d.language || d.detected_language)}
                      </button>
                    ))}
                  </div>
                ) : (
                  <p className="mb-2.5 font-display text-[15px] font-semibold text-navy-900">
                    {doc?.filename}
                    <span className="ml-2 text-[13px] font-medium text-muted">
                      {languageLabel(doc?.language || doc?.detected_language)}
                    </span>
                  </p>
                )}
                <Legend />
              </div>
              <div className="slim-scroll max-h-[calc(100vh-340px)] space-y-4 overflow-y-auto px-6 py-5">
                {(doc?.paragraphs || []).length === 0 && (
                  <p className="text-sm text-muted">No text was extracted from this document.</p>
                )}
                {(doc?.paragraphs || []).map((paragraph) => (
                  <HighlightedParagraph
                    key={paragraph.paragraph_id}
                    paragraph={paragraph}
                    findings={findings.filter(
                      (f) =>
                        (f.document_index ?? 0) === activeDoc &&
                        f.paragraph_id === paragraph.paragraph_id,
                    )}
                    selectedId={selectedId}
                    onSelect={selectFromDocument}
                    registerRef={(errorId, el) => {
                      if (el) highlightRefs.current.set(errorId, el);
                      else highlightRefs.current.delete(errorId);
                    }}
                  />
                ))}
              </div>
            </section>

            <section aria-label="Suggested corrections">
              {visibleFindings.length === 0 ? (
                <EmptyState
                  title="Nothing here"
                  description="There are no corrections in this group. Try another filter above."
                />
              ) : (
                <div className="space-y-3">
                  {visibleFindings.map((finding) => (
                    <SuggestionCard
                      key={finding.error_id}
                      finding={finding}
                      selected={selectedId === finding.error_id}
                      busy={busyIds.has(finding.error_id)}
                      error={cardErrors[finding.error_id]}
                      onSelect={selectFromCard}
                      onAccept={(f) => applyDecision(f, 'accepted')}
                      onReject={(f) => applyDecision(f, 'rejected')}
                      onResolve={resolveFinding}
                      registerRef={(errorId, el) => {
                        if (el) cardRefs.current.set(errorId, el);
                        else cardRefs.current.delete(errorId);
                      }}
                    />
                  ))}
                </div>
              )}
            </section>
          </div>
        </>
      )}

      {/* Everything technical, tucked away for evaluators */}
      <details className="group mt-8 rounded-3xl border border-line bg-white shadow-card">
        <summary className="flex cursor-pointer list-none items-center justify-between px-6 py-4 font-display text-[15px] font-semibold text-navy-900 [&::-webkit-details-marker]:hidden">
          Advanced details
          <ChevronDown className="h-4 w-4 text-muted transition-transform group-open:rotate-180" />
        </summary>
        <div className="space-y-6 border-t border-line px-6 py-5">
          <div>
            <h3 className="mb-1 font-display text-sm font-bold text-navy-900">Meaning Protection</h3>
            <p className="mb-3 text-sm leading-relaxed text-muted">
              Corrections blocked because they could change amounts, dates, negations,
              eligibility or other protected information.
            </p>
            <MeaningProtectionList items={results.meaning_protection || []} />
          </div>
          <div>
            <h3 className="mb-3 font-display text-sm font-bold text-navy-900">Reports &amp; exports</h3>
            <div className="flex flex-wrap items-center gap-2">
              <ExportButtons documentId={id} />
              <Link
                to={`/report/${id}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-white px-3.5 py-2 text-sm font-semibold text-navy-700 shadow-card transition hover:border-teal-500 hover:text-teal-700"
              >
                Analysis report
              </Link>
              {results.mode === 'comparison' && (
                <Link
                  to={`/comparison/${id}`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-white px-3.5 py-2 text-sm font-semibold text-navy-700 shadow-card transition hover:border-teal-500 hover:text-teal-700"
                >
                  Comparison view
                </Link>
              )}
              <button
                onClick={reset}
                className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-white px-3.5 py-2 text-sm font-semibold text-navy-700 shadow-card transition hover:border-red-300 hover:text-red-700"
              >
                Reset all decisions
              </button>
            </div>
            <p className="mt-2.5 text-[13px] text-muted">
              The corrected document applies only the {acceptedCount} correction(s) you accepted.
              Blocked corrections can never be exported.
            </p>
          </div>
        </div>
      </details>

      {toast && (
        <div
          role={toast.kind === 'error' ? 'alert' : 'status'}
          className={`fixed bottom-5 left-1/2 z-50 flex w-[calc(100%-2rem)] max-w-md -translate-x-1/2 items-start gap-2.5 rounded-2xl border px-4 py-3 text-sm font-medium shadow-lift ${
            toast.kind === 'error'
              ? 'border-red-200 bg-red-50 text-red-800'
              : 'border-teal-200 bg-teal-50 text-teal-900'
          }`}
        >
          {toast.kind === 'error' ? (
            <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" />
          ) : (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" />
          )}
          <p className="flex-1 leading-relaxed">{toast.message}</p>
          <button
            onClick={() => setToast(null)}
            aria-label="Dismiss notification"
            className="rounded p-0.5 opacity-70 transition hover:opacity-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}
    </div>
  );
}
