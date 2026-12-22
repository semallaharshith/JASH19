import { useState } from 'react';
import {
  Check,
  X,
  ShieldCheck,
  ShieldAlert,
  ShieldQuestion,
  Loader2,
  Ban,
  ChevronDown,
} from 'lucide-react';
import { Chip } from './ui';
import { categoryMeta, severityMeta, verificationMeta, sourceLocationLabel, languageLabel } from '../lib/format';

/**
 * The three plain-language statuses shown to reviewers. Everything the
 * backend reports maps onto exactly one of these:
 *   APPROVED               -> safe    (green, "Safe to correct")
 *   REJECTED               -> blocked (red,   "Unsafe correction blocked")
 *   anything else          -> review  (amber, "Needs your review")
 * NOT_VERIFIED / missing verification is treated as "needs your review" —
 * never as safe.
 */
export function reviewStatus(finding) {
  if (finding?.verification_status === 'APPROVED') return 'safe';
  if (finding?.verification_status === 'REJECTED') return 'blocked';
  return 'review';
}

export const REVIEW_STATUS_META = {
  safe: {
    label: 'Safe to correct',
    pill: 'border-green-200 bg-green-50 text-green-700',
    dot: 'bg-green-500',
    hl: 'hl-safe',
    Icon: ShieldCheck,
  },
  review: {
    label: 'Needs your review',
    pill: 'border-amber-300 bg-amber-50 text-amber-800',
    dot: 'bg-amber-500',
    hl: 'hl-review',
    Icon: ShieldQuestion,
  },
  blocked: {
    label: 'Unsafe correction blocked',
    pill: 'border-red-300 bg-red-50 text-red-800',
    dot: 'bg-red-600',
    hl: 'hl-blocked',
    Icon: ShieldAlert,
  },
};

/**
 * Split a paragraph into plain/highlighted segments using finding offsets.
 * Falls back to locating original_text when offsets are missing or invalid,
 * and skips overlapping findings so rendering never breaks.
 */
export function buildSegments(paragraph, findings) {
  const text = paragraph.text || '';
  const spans = [];
  for (const finding of findings) {
    let start = finding.start_offset;
    let end = finding.end_offset;
    const valid =
      Number.isInteger(start) &&
      Number.isInteger(end) &&
      start >= 0 &&
      end > start &&
      end <= text.length &&
      (!finding.original_text || text.slice(start, end) === finding.original_text);
    if (!valid && finding.original_text) {
      const idx = text.indexOf(finding.original_text);
      if (idx === -1) continue;
      start = idx;
      end = idx + finding.original_text.length;
    } else if (!valid) {
      continue;
    }
    spans.push({ start, end, finding });
  }
  spans.sort((a, b) => a.start - b.start || b.end - a.end);

  const segments = [];
  let cursor = 0;
  for (const span of spans) {
    if (span.start < cursor) continue; // overlap — first span wins
    if (span.start > cursor) segments.push({ text: text.slice(cursor, span.start) });
    segments.push({ text: text.slice(span.start, span.end), finding: span.finding });
    cursor = span.end;
  }
  if (cursor < text.length) segments.push({ text: text.slice(cursor) });
  if (segments.length === 0) segments.push({ text });
  return segments;
}

export function HighlightedParagraph({ paragraph, findings, selectedId, onSelect, registerRef }) {
  const segments = buildSegments(paragraph, findings);
  const isHeading = /heading|title/i.test(paragraph.style || '');
  return (
    <p
      className={
        isHeading
          ? 'font-display text-[17px] font-bold leading-relaxed text-navy-900'
          : 'text-[15px] leading-[1.9] text-navy-800'
      }
    >
      {segments.map((segment, i) => {
        if (!segment.finding) return <span key={i}>{segment.text}</span>;
        const f = segment.finding;
        const meta = REVIEW_STATUS_META[reviewStatus(f)];
        const stateClass =
          f.user_status === 'accepted'
            ? 'hl-accepted'
            : f.user_status === 'rejected'
              ? 'hl-rejected'
              : meta.hl;
        return (
          <span
            key={i}
            ref={(el) => registerRef?.(f.error_id, el)}
            role="button"
            tabIndex={0}
            title={`${categoryMeta(f.error_type).label} — ${meta.label}. Click to see the suggestion.`}
            aria-label={`${categoryMeta(f.error_type).label}: ${f.original_text}. ${meta.label}.`}
            className={`hl ${stateClass} ${selectedId === f.error_id ? 'hl-selected' : ''}`}
            onClick={() => onSelect(f)}
            onKeyDown={(e) => e.key === 'Enter' && onSelect(f)}
          >
            {segment.text}
          </span>
        );
      })}
    </p>
  );
}

/** Three-dot legend matching the three plain-language statuses. */
export function Legend() {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      {Object.values(REVIEW_STATUS_META).map((meta) => (
        <span key={meta.label} className="flex items-center gap-1.5">
          <span className={`h-2 w-2 rounded-full ${meta.dot}`} /> {meta.label}
        </span>
      ))}
    </div>
  );
}

/**
 * Word-level diff via LCS over word/whitespace tokens.
 * Returns [{type: 'equal'|'removed'|'added', text}]. Falls back to a
 * whole-text replace for very long inputs so rendering stays fast.
 * Shown only inside "View details" now.
 */
export function wordDiff(original, proposed) {
  const a = String(original ?? '').match(/\S+|\s+/g) || [];
  const b = String(proposed ?? '').match(/\S+|\s+/g) || [];
  if (!a.length && !b.length) return [];
  if (a.length > 400 || b.length > 400) {
    return [
      ...(a.length ? [{ type: 'removed', text: a.join('') }] : []),
      ...(b.length ? [{ type: 'added', text: b.join('') }] : []),
    ];
  }
  const dp = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }
  const out = [];
  const push = (type, text) => {
    const last = out[out.length - 1];
    if (last && last.type === type) last.text += text;
    else out.push({ type, text });
  };
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) { push('equal', a[i]); i++; j++; }
    else if (dp[i + 1][j] >= dp[i][j + 1]) { push('removed', a[i]); i++; }
    else { push('added', b[j]); j++; }
  }
  while (i < a.length) push('removed', a[i++]);
  while (j < b.length) push('added', b[j++]);
  return out;
}

function DiffSide({ label, segments, side }) {
  const visible = segments.filter((seg) =>
    side === 'original' ? seg.type !== 'added' : seg.type !== 'removed',
  );
  return (
    <div
      className={`min-w-0 rounded-lg border px-2.5 py-2 ${
        side === 'original' ? 'border-red-100 bg-red-50/40' : 'border-teal-100 bg-teal-50/50'
      }`}
    >
      <p className="mb-0.5 text-[11px] font-bold uppercase tracking-wide text-muted">{label}</p>
      <p className="whitespace-pre-wrap break-words text-[13px] leading-relaxed text-navy-800">
        {visible.length === 0 && <span className="italic text-slate-400">(empty)</span>}
        {visible.map((seg, i) =>
          seg.type === 'removed' ? (
            <span key={i} className="rounded bg-red-100 px-0.5 font-medium text-red-800 line-through decoration-red-400">
              {seg.text}
            </span>
          ) : seg.type === 'added' ? (
            <span key={i} className="rounded bg-green-100 px-0.5 font-semibold text-green-800">
              {seg.text}
            </span>
          ) : (
            <span key={i}>{seg.text}</span>
          ),
        )}
      </p>
    </div>
  );
}

/** First sentence only — the one-line explanation on the simple card. */
function oneLine(text) {
  const clean = String(text || '').trim();
  if (!clean) return '';
  const match = clean.match(/^.*?[.!?](\s|$)/);
  return (match ? match[0] : clean).trim();
}

/**
 * Simple correction card: category, original -> corrected, one-line
 * explanation, Accept / Reject. Everything technical (verification status
 * and reason, severity, agent, location, protected information, word diff,
 * error ID) lives behind "View details".
 */
export function SuggestionCard({
  finding,
  selected,
  busy,
  error,
  onSelect,
  onAccept,
  onReject,
  onResolve,
  registerRef,
}) {
  const [showDetails, setShowDetails] = useState(false);
  const [confirmAccept, setConfirmAccept] = useState(false);
  const [note, setNote] = useState('');
  const status = reviewStatus(finding);
  const meta = REVIEW_STATUS_META[status];
  const StatusIcon = meta.Icon;
  const blocked = status === 'blocked';
  const needsReview = status === 'review';
  const decided = finding.user_status === 'accepted' || finding.user_status === 'rejected';
  const explanation = oneLine(finding.explanation);
  const blockedReason = oneLine(finding.verification_reason) || explanation;

  const confirmManualAccept = async () => {
    const ok = await onResolve?.(finding, 'accept', note);
    if (ok) {
      setConfirmAccept(false);
      setNote('');
    }
  };

  return (
    <article
      ref={(el) => registerRef?.(finding.error_id, el)}
      onClick={() => onSelect(finding, { scrollToDoc: true })}
      className={`cursor-pointer rounded-2xl border bg-white p-4 shadow-card transition ${
        selected ? 'border-teal-500 ring-2 ring-teal-100' : 'border-line hover:border-teal-300'
      } ${decided ? 'opacity-75' : ''}`}
    >
      {/* Category + plain-language status */}
      <div className="flex items-center justify-between gap-2">
        <p className="text-[13px] font-semibold text-navy-900">
          {categoryMeta(finding.error_type).label}
          {decided && (
            <span className="ml-2 font-medium text-muted">
              · {finding.user_status === 'accepted' ? 'Accepted by you' : 'Rejected by you'}
            </span>
          )}
        </p>
        <span
          className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${meta.pill}`}
        >
          <StatusIcon className="h-3 w-3" /> {meta.label}
        </span>
      </div>

      {/* Original -> corrected */}
      <div className="mt-3 space-y-1.5 text-[15px] leading-relaxed">
        <p className="break-words text-navy-800">
          <span className="rounded bg-red-50 px-1 font-medium text-red-800 line-through decoration-red-300">
            {finding.original_text || '(nothing)'}
          </span>
        </p>
        <p className="break-words text-navy-900">
          <span className="mr-1 text-teal-600" aria-hidden="true">→</span>
          <span className="rounded bg-green-50 px-1 font-semibold text-green-800">
            {finding.suggested_text || '(remove this)'}
          </span>
        </p>
      </div>

      {/* One-line explanation; for blocked items, why the meaning would change */}
      {blocked ? (
        <p className="mt-2.5 rounded-lg bg-red-50 px-3 py-2 text-[13px] leading-relaxed text-red-800">
          <span className="font-semibold">This would change the meaning.</span>{' '}
          {blockedReason && blockedReason !== explanation ? blockedReason : ''}
          {blockedReason && blockedReason !== explanation ? ' ' : ''}
          It cannot be accepted or exported.
        </p>
      ) : (
        explanation && <p className="mt-2 text-sm leading-relaxed text-muted">{explanation}</p>
      )}
      {needsReview && !decided && (
        <p className="mt-1.5 text-[13px] font-medium text-amber-800">
          We could not confirm this is safe automatically — please check it yourself.
        </p>
      )}

      {error && (
        <p className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[13px] font-medium text-red-800" role="alert">
          {error}
        </p>
      )}

      {/* Actions */}
      <div className="mt-3.5" onClick={(e) => e.stopPropagation()}>
        {confirmAccept ? (
          <div className="rounded-xl border border-amber-300 bg-amber-50 p-3">
            <p className="text-sm font-semibold text-amber-900">
              Accept this correction on your own responsibility?
            </p>
            <p className="mt-0.5 text-[13px] leading-relaxed text-amber-800">
              It was not confirmed safe automatically. Your decision is recorded.
            </p>
            <textarea
              value={note}
              onChange={(e) => setNote(e.target.value)}
              rows={2}
              placeholder="Optional note (why is this correct?)"
              className="mt-2.5 w-full resize-y rounded-lg border border-amber-200 bg-white px-3 py-2 text-sm text-navy-900 outline-none focus:border-amber-400"
            />
            <div className="mt-2.5 flex gap-2">
              <button
                onClick={confirmManualAccept}
                disabled={busy}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-teal-600 px-3 py-2 text-sm font-semibold text-white transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />}
                Yes, accept it
              </button>
              <button
                onClick={() => { setConfirmAccept(false); setNote(''); }}
                disabled={busy}
                className="inline-flex items-center justify-center rounded-lg border border-line bg-white px-3 py-2 text-sm font-semibold text-navy-700 transition hover:bg-slate-50 disabled:opacity-50"
              >
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <div className="flex gap-2">
            {!blocked && (
              <button
                onClick={() => (needsReview && !decided ? setConfirmAccept(true) : onAccept(finding))}
                disabled={busy || finding.user_status === 'accepted'}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-teal-600 px-3 py-2 text-sm font-semibold text-white transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />}
                Accept
              </button>
            )}
            <button
              onClick={() =>
                needsReview && !decided ? onResolve?.(finding, 'reject', '') : onReject(finding)
              }
              disabled={busy || finding.user_status === 'rejected'}
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-line bg-white px-3 py-2 text-sm font-semibold text-navy-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <X className="h-4 w-4" /> {blocked ? 'Dismiss' : 'Reject'}
            </button>
          </div>
        )}
        {blocked && (
          <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-red-700">
            <Ban className="h-3.5 w-3.5 shrink-0" />
            No Accept button — unsafe corrections stay out of the exported document.
          </p>
        )}
      </div>

      {/* Technical details, hidden by default */}
      <div onClick={(e) => e.stopPropagation()}>
        <button
          onClick={() => setShowDetails((v) => !v)}
          aria-expanded={showDetails}
          className="mt-3 inline-flex items-center gap-1 text-[13px] font-medium text-muted transition hover:text-teal-700"
        >
          View details
          <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showDetails ? 'rotate-180' : ''}`} />
        </button>
        {showDetails && (
          <div className="mt-2.5 space-y-2.5 border-t border-line pt-3 text-[13px] leading-relaxed text-muted">
            <div className="grid gap-2 sm:grid-cols-2">
              <DiffSide label="Original" segments={wordDiff(finding.original_text, finding.suggested_text)} side="original" />
              <DiffSide label="Proposed" segments={wordDiff(finding.original_text, finding.suggested_text)} side="proposed" />
            </div>
            {finding.explanation && <p>{finding.explanation}</p>}
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
              <dt className="font-semibold text-navy-700">Verification</dt>
              <dd>
                {verificationMeta(finding.verification_status).label}
                {finding.verification_reason ? ` — ${finding.verification_reason}` : ''}
              </dd>
              <dt className="font-semibold text-navy-700">Severity</dt>
              <dd>{severityMeta(finding.severity).label}</dd>
              {finding.source_agent && (
                <>
                  <dt className="font-semibold text-navy-700">Found by</dt>
                  <dd className="capitalize">{finding.source_agent.replace(/_/g, ' ')} agent</dd>
                </>
              )}
              {finding.language && (
                <>
                  <dt className="font-semibold text-navy-700">Language</dt>
                  <dd>{languageLabel(finding.language)}</dd>
                </>
              )}
              {sourceLocationLabel(finding) && (
                <>
                  <dt className="font-semibold text-navy-700">Location</dt>
                  <dd>{sourceLocationLabel(finding)}</dd>
                </>
              )}
              {(finding.protected_information || []).filter(Boolean).length > 0 && (
                <>
                  <dt className="font-semibold text-navy-700">Protected</dt>
                  <dd>{finding.protected_information.filter(Boolean).join(', ')}</dd>
                </>
              )}
              <dt className="font-semibold text-navy-700">Reference</dt>
              <dd className="break-all">{finding.error_id}</dd>
            </dl>
          </div>
        )}
      </div>
    </article>
  );
}

export function MeaningProtectionList({ items }) {
  if (!items?.length) {
    return (
      <p className="text-sm leading-relaxed text-muted">
        No corrections were blocked. Every proposed change passed the meaning-protection checks,
        or no risky corrections were proposed.
      </p>
    );
  }
  return (
    <ul className="space-y-3">
      {items.map((item, i) => {
        const meta = verificationMeta(item.decision);
        return (
          <li key={item.error_id || i} className="rounded-2xl border border-red-200 bg-red-50/50 p-4">
            <div className="flex flex-wrap items-center gap-1.5">
              <Chip className={meta.chip}>
                <ShieldAlert className="h-3 w-3" /> {meta.label}
              </Chip>
              {(item.protected_information || []).map((info) => (
                <Chip key={info} className="border-red-300 bg-white text-red-800">
                  Protected: {info}
                </Chip>
              ))}
            </div>
            {item.original_sentence && (
              <p className="mt-2.5 text-sm leading-relaxed text-navy-800">
                <span className="font-semibold">Original:</span> {item.original_sentence}
              </p>
            )}
            {item.proposed_correction && (
              <p className="mt-1 text-sm leading-relaxed text-navy-800">
                <span className="font-semibold">Blocked correction:</span> {item.proposed_correction}
              </p>
            )}
            {item.reason && <p className="mt-1.5 text-sm leading-relaxed text-red-800">{item.reason}</p>}
          </li>
        );
      })}
    </ul>
  );
}
