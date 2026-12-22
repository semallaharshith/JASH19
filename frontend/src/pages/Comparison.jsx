import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  GitCompareArrows,
  TriangleAlert,
  CheckCircle2,
  FileText,
  BarChart3,
  SpellCheck,
  Upload,
  UploadCloud,
  Plus,
  X,
  RefreshCw,
  Loader2,
  Download,
  AlignLeft,
  Unlink,
  UserCheck,
  Info,
  CircleAlert,
  FlaskConical,
  Check,
  Clock,
  Minus,
  FileUp,
  Languages,
  ShieldCheck,
  ClipboardCheck,
} from 'lucide-react';
import api, { errorMessage } from '../services/api';
import {
  PageHeader,
  Spinner,
  ErrorState,
  EmptyState,
  ExportButtons,
  AiUnavailableBanner,
  Chip,
} from '../components/ui';
import {
  LANGUAGE_OPTIONS,
  languageLabel,
  normalizeLanguageCode,
  detectFileLanguagePreview,
  languageFromFilename,
  severityMeta,
  discrepancyLabel,
  formatBytes,
  formatDate,
  formatMs,
} from '../lib/format';
import { docDestination } from './Dashboard';

const MAX_DOCUMENTS = 5;
const ACCEPTED = ['.docx', '.pdf', '.txt'];
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function isAccepted(file) {
  return ACCEPTED.some((ext) => file.name.toLowerCase().endsWith(ext));
}

function validateFile(file) {
  if (!file) return 'No file selected.';
  if (!isAccepted(file)) return 'Unsupported file type. Please use DOCX, PDF or TXT.';
  if (file.size === 0) return 'This file is empty (0 bytes).';
  return null;
}

/* ------------------------------------------------------------------ */
/* Shared bits                                                         */
/* ------------------------------------------------------------------ */

const AGENT_ICONS = {
  extraction: FileUp,
  language_detection: Languages,
  proofreading: SpellCheck,
  consistency: GitCompareArrows,
  comparison: GitCompareArrows,
  section_alignment: AlignLeft,
  discrepancy_detection: TriangleAlert,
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

/** Real agent status reported by GET /documents/:id/status — never faked. */
function AgentStatusList({ status }) {
  const agents = status?.agents || [];
  if (!agents.length) {
    return (
      <p className="flex items-center gap-2 text-sm text-muted">
        <Loader2 className="h-4 w-4 animate-spin text-teal-600" />
        Waiting for the pipeline to report its first step…
      </p>
    );
  }
  return (
    <ol className="space-y-2">
      {agents.map((agent) => {
        const Icon = AGENT_ICONS[agent.name] || ClipboardCheck;
        return (
          <li
            key={agent.name}
            className={`flex items-start gap-3 rounded-xl border px-3.5 py-2.5 ${
              agent.status === 'running'
                ? 'border-blue-200 bg-blue-50/60'
                : agent.status === 'failed'
                  ? 'border-red-200 bg-red-50/60'
                  : agent.status === 'completed'
                    ? 'border-teal-100 bg-teal-50/40'
                    : 'border-line bg-surface'
            }`}
          >
            <span
              className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-white ${
                agent.status === 'completed'
                  ? 'bg-teal-600'
                  : agent.status === 'running'
                    ? 'bg-blue-600'
                    : agent.status === 'failed'
                      ? 'bg-red-600'
                      : agent.status === 'skipped'
                        ? 'bg-slate-300'
                        : 'border-2 border-line bg-white text-slate-300'
              }`}
            >
              {agent.status === 'completed' ? (
                <Check className="h-4 w-4" strokeWidth={3} />
              ) : agent.status === 'running' ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : agent.status === 'failed' ? (
                <X className="h-4 w-4" strokeWidth={3} />
              ) : agent.status === 'skipped' ? (
                <Minus className="h-4 w-4" strokeWidth={3} />
              ) : (
                <Clock className="h-3.5 w-3.5" />
              )}
            </span>
            <div className="min-w-0 flex-1">
              <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-sm font-semibold text-navy-900">
                <Icon className="h-4 w-4 text-teal-700" />
                {agent.label || AGENT_FALLBACK_LABELS[agent.name] || agent.name}
                <span className="text-[11px] font-bold uppercase tracking-wide text-muted">
                  {agent.status === 'running' ? 'Running…' : agent.status}
                </span>
                {agent.execution_time_ms != null && (
                  <span className="text-xs font-medium text-muted">{formatMs(agent.execution_time_ms)}</span>
                )}
              </p>
              {agent.message && <p className="mt-0.5 text-[13px] leading-relaxed text-muted">{agent.message}</p>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function ReferenceNote({ className = '' }) {
  return (
    <p
      className={`flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-[13px] leading-relaxed text-amber-900 ${className}`}
    >
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
      <span>
        Marking a document as the authoritative reference only anchors the alignment — it does{' '}
        <span className="font-semibold">not</span> mean that version is assumed correct. The same
        applies to any majority: where versions disagree, a human reviewer must decide which value
        is right.
      </span>
    </p>
  );
}

/* ------------------------------------------------------------------ */
/* Upload workspace (/comparison)                                      */
/* ------------------------------------------------------------------ */

let slotSeq = 0;
function makeSlot(file = null, language = 'auto') {
  slotSeq += 1;
  return {
    id: `slot-${slotSeq}`,
    file,
    language,
    // empty | checking | ready | invalid | uploading | uploaded
    status: file ? 'checking' : 'empty',
    error: null,
    preview: null, // { code, source } client-side script-detection preview
    backend: null, // per-file info returned by the upload endpoint
  };
}

function UploadCard({
  slot,
  index,
  isReference,
  canRemove,
  busy,
  onFiles,
  onRemove,
  onLanguage,
  onReference,
}) {
  const [dragging, setDragging] = useState(false);
  const inputId = `comparison-file-${slot.id}`;
  const { file } = slot;
  const previewCode = slot.backend?.detected_language || slot.preview?.code;
  const statusMeta = {
    empty: null,
    checking: { label: 'Checking file…', chip: 'border-blue-200 bg-blue-50 text-blue-700' },
    ready: { label: 'Ready to compare', chip: 'border-teal-200 bg-teal-50 text-teal-700' },
    invalid: { label: 'Needs attention', chip: 'border-red-200 bg-red-50 text-red-700' },
    uploading: { label: 'Uploading…', chip: 'border-blue-200 bg-blue-50 text-blue-700' },
    uploaded: { label: 'Uploaded', chip: 'border-teal-200 bg-teal-50 text-teal-700' },
  }[slot.status];

  return (
    <article
      onDragOver={(e) => {
        e.preventDefault();
        if (!busy) setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        if (!busy) onFiles(slot.id, e.dataTransfer.files);
      }}
      className={`flex flex-col rounded-3xl border bg-white p-5 shadow-card transition ${
        dragging ? 'border-teal-500 ring-2 ring-teal-100' : isReference ? 'border-teal-400 ring-1 ring-teal-100' : 'border-line'
      }`}
    >
      <div className="mb-4 flex items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-display text-[15px] font-bold text-navy-900">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-navy-900 text-xs font-bold text-white">
            {index + 1}
          </span>
          Document {index + 1}
        </h3>
        {canRemove && (
          <button
            type="button"
            onClick={() => onRemove(slot.id)}
            disabled={busy}
            className="rounded-lg p-1.5 text-muted transition hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
            aria-label={`Remove document card ${index + 1}`}
            title="Remove this card"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {!file ? (
        <label
          htmlFor={inputId}
          className={`flex flex-1 cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-4 py-9 text-center transition ${
            dragging ? 'border-teal-500 bg-teal-50' : 'border-line bg-surface hover:border-teal-400 hover:bg-teal-50/50'
          } ${busy ? 'pointer-events-none opacity-60' : ''}`}
        >
          <span className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-teal-100 text-teal-700">
            <UploadCloud className="h-5 w-5" />
          </span>
          <span className="font-display text-sm font-semibold text-navy-900">Drag &amp; drop a document</span>
          <span className="mt-1 text-[13px] text-muted">
            or <span className="font-semibold text-teal-700 underline underline-offset-2">browse files</span> — DOCX,
            text-based PDF or TXT
          </span>
        </label>
      ) : (
        <div className="flex-1">
          <div className="flex items-start gap-3 rounded-2xl border border-line bg-surface px-4 py-3.5">
            <FileText className="mt-0.5 h-6 w-6 shrink-0 text-teal-600" />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-navy-900" title={file.name}>
                {file.name}
              </p>
              <p className="mt-0.5 text-xs text-muted">
                {formatBytes(slot.backend?.size ?? file.size)}
                {slot.backend?.paragraph_count != null && ` · ${slot.backend.paragraph_count} paragraphs`}
                {slot.backend?.word_count != null && ` · ${slot.backend.word_count} words`}
                {file.name.toLowerCase().endsWith('.pdf') && ' · PDF must contain selectable text (no OCR)'}
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                {statusMeta && (
                  <Chip className={statusMeta.chip}>
                    {(slot.status === 'checking' || slot.status === 'uploading') && (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    )}
                    {slot.status === 'ready' && <CheckCircle2 className="h-3 w-3" />}
                    {statusMeta.label}
                  </Chip>
                )}
                {slot.status === 'checking' ? (
                  <Chip className="border-line bg-white text-muted">Detecting language…</Chip>
                ) : previewCode ? (
                  <Chip className="border-teal-200 bg-white text-teal-700" >
                    {slot.backend?.detected_language ? 'Detected: ' : 'Preview: '}
                    {languageLabel(previewCode)}
                    {!slot.backend?.detected_language && slot.preview?.source === 'filename' ? ' (from filename)' : ''}
                  </Chip>
                ) : file ? (
                  <Chip className="border-line bg-white text-muted">
                    Language preview unavailable — backend will detect
                  </Chip>
                ) : null}
                {isReference && (
                  <Chip className="border-navy-900 bg-navy-900 text-white">Authoritative reference</Chip>
                )}
              </div>
              {!slot.backend && previewCode && (
                <p className="mt-1.5 text-[11px] text-muted">
                  Client-side script preview — the backend confirms the language on upload.
                </p>
              )}
            </div>
          </div>

          {slot.error && (
            <p className="mt-3 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-[13px] font-medium text-red-800" role="alert">
              <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" /> {slot.error}
            </p>
          )}

          <div className="mt-3 flex flex-wrap gap-2">
            <label
              htmlFor={inputId}
              className={`inline-flex items-center gap-1.5 rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-semibold text-navy-700 transition hover:border-teal-500 hover:text-teal-700 ${
                busy ? 'pointer-events-none opacity-50' : 'cursor-pointer'
              }`}
            >
              <RefreshCw className="h-3.5 w-3.5" /> Replace file
            </label>
            <button
              type="button"
              onClick={() => onFiles(slot.id, [])}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-semibold text-navy-700 transition hover:border-red-300 hover:text-red-700 disabled:opacity-50"
            >
              <X className="h-3.5 w-3.5" /> Remove file
            </button>
          </div>
        </div>
      )}

      <input
        id={inputId}
        type="file"
        accept=".docx,.pdf,.txt"
        className="hidden"
        disabled={busy}
        onChange={(e) => {
          onFiles(slot.id, e.target.files);
          e.target.value = '';
        }}
      />

      <label className="mt-4 block">
        <span className="mb-1.5 block text-[13px] font-semibold text-navy-700">Document language</span>
        <select
          value={slot.language}
          onChange={(e) => onLanguage(slot.id, e.target.value)}
          disabled={busy}
          className="w-full rounded-xl border border-line bg-white px-3 py-2.5 text-sm font-medium text-navy-900 outline-none transition focus:border-teal-500 focus:ring-2 focus:ring-teal-100 disabled:opacity-60"
        >
          {LANGUAGE_OPTIONS.map((option) => (
            <option key={option.code} value={option.code}>
              {option.code === 'auto' ? 'Auto' : option.label}
            </option>
          ))}
        </select>
      </label>

      <label
        className={`mt-3.5 flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-[13px] transition ${
          isReference ? 'border-teal-300 bg-teal-50/60' : 'border-line bg-surface'
        } ${!file || busy ? 'opacity-60' : 'cursor-pointer'}`}
      >
        <input
          type="radio"
          name="comparison-reference"
          checked={isReference}
          disabled={!file || busy}
          onChange={() => onReference(slot.id)}
          className="mt-0.5 h-4 w-4 shrink-0 accent-teal-600"
        />
        <span className="leading-snug text-navy-800">
          <span className="font-semibold">Authoritative reference</span>
          <span className="block text-xs text-muted">Optional anchor for alignment — not assumed correct.</span>
        </span>
      </label>
    </article>
  );
}

function PreviousComparisons() {
  const navigate = useNavigate();
  const [documents, setDocuments] = useState([]);

  useEffect(() => {
    let cancelled = false;
    api
      .history()
      .then((data) => {
        if (!cancelled) {
          setDocuments((data.documents || []).filter((d) => d.mode === 'comparison').slice(0, 6));
        }
      })
      .catch(() => {
        /* workspace stays usable even if history cannot be loaded */
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!documents.length) return null;
  return (
    <section className="mt-10">
      <h2 className="mb-3 font-display text-lg font-bold text-navy-900">Previous comparisons</h2>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {documents.map((doc) => (
          <button
            key={doc.document_id}
            onClick={() => navigate(docDestination(doc))}
            className="rounded-2xl border border-line bg-white p-5 text-left shadow-card transition hover:-translate-y-0.5 hover:shadow-lift"
          >
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-50 text-violet-600">
              <GitCompareArrows className="h-5 w-5" />
            </span>
            <p className="mt-3 truncate font-display text-[15px] font-semibold text-navy-900" title={(doc.filenames || []).join(', ')}>
              {(doc.filenames || []).join('  ·  ') || 'Untitled comparison'}
            </p>
            <p className="mt-1 text-xs text-muted">
              {formatDate(doc.uploaded_at)} · {doc.status}
            </p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {(doc.languages || []).filter(Boolean).map((lang) => (
                <Chip key={lang} className="border-line bg-surface text-navy-700">
                  {languageLabel(lang)}
                </Chip>
              ))}
              {typeof doc.findings_count === 'number' && (
                <Chip className="border-violet-200 bg-violet-50 text-violet-700">{doc.findings_count} findings</Chip>
              )}
            </div>
          </button>
        ))}
      </div>
    </section>
  );
}

function ComparisonWorkspace() {
  const navigate = useNavigate();
  const [slots, setSlots] = useState(() => [makeSlot(), makeSlot()]);
  const [referenceSlotId, setReferenceSlotId] = useState(null); // null = no reference
  const [phase, setPhase] = useState(null); // uploading | starting | processing
  const [statusData, setStatusData] = useState(null);
  const [error, setError] = useState(null);
  const [samples, setSamples] = useState([]);
  const [loadingSampleId, setLoadingSampleId] = useState(null);
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const busy = phase !== null;

  useEffect(() => {
    let cancelled = false;
    api
      .samples()
      .then((data) => {
        if (!cancelled) {
          setSamples((data.samples || []).filter((s) => (s.files || []).length >= 2));
        }
      })
      .catch(() => {
        /* samples are optional in the workspace */
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const updateSlot = useCallback((slotId, patch) => {
    setSlots((prev) => prev.map((s) => (s.id === slotId ? { ...s, ...patch } : s)));
  }, []);

  /** Validate a file for a slot and run the client-side language preview. */
  const assignFile = useCallback(
    (slotId, file, language) => {
      const validationError = validateFile(file);
      updateSlot(slotId, {
        file,
        ...(language ? { language } : {}),
        status: validationError ? 'invalid' : 'checking',
        error: validationError,
        preview: null,
        backend: null,
      });
      if (validationError) return;
      detectFileLanguagePreview(file).then((preview) => {
        if (!mountedRef.current) return;
        setSlots((prev) =>
          prev.map((s) =>
            s.id === slotId && s.file === file ? { ...s, status: 'ready', preview } : s,
          ),
        );
      });
    },
    [updateSlot],
  );

  /**
   * Files dropped/browsed on a card: the first fills that card, extras fill
   * empty cards or add new cards (up to five). An empty list clears the card.
   */
  const handleFiles = useCallback(
    (slotId, fileList) => {
      const incoming = Array.from(fileList || []);
      setError(null);
      if (!incoming.length) {
        updateSlot(slotId, { file: null, status: 'empty', error: null, preview: null, backend: null });
        if (referenceSlotId === slotId) setReferenceSlotId(null);
        return;
      }
      const queue = [...incoming];
      const next = slots.map((slot) => ({ ...slot }));
      const assignments = [];
      const target = next.find((slot) => slot.id === slotId);
      if (target && queue.length) {
        const file = queue.shift();
        Object.assign(target, { file, status: 'checking', error: null, preview: null, backend: null });
        assignments.push([target.id, file]);
      }
      for (const slot of next) {
        if (!queue.length) break;
        if (!slot.file) {
          const file = queue.shift();
          Object.assign(slot, { file, status: 'checking', error: null, preview: null, backend: null });
          assignments.push([slot.id, file]);
        }
      }
      while (queue.length && next.length < MAX_DOCUMENTS) {
        const file = queue.shift();
        const slot = makeSlot(file);
        next.push(slot);
        assignments.push([slot.id, file]);
      }
      if (queue.length) {
        setError(`Only ${MAX_DOCUMENTS} documents can be compared at once — extra files were ignored.`);
      }
      setSlots(next);
      assignments.forEach(([id, file]) => assignFile(id, file));
    },
    [assignFile, referenceSlotId, slots, updateSlot],
  );

  const addCard = () => {
    if (slots.length < MAX_DOCUMENTS) setSlots((prev) => [...prev, makeSlot()]);
  };

  const removeCard = (slotId) => {
    setSlots((prev) => (prev.length <= 1 ? prev : prev.filter((s) => s.id !== slotId)));
    if (referenceSlotId === slotId) setReferenceSlotId(null);
  };

  const loadSample = async (sample) => {
    setLoadingSampleId(sample.id);
    setError(null);
    try {
      const files = [];
      for (const filename of (sample.files || []).slice(0, MAX_DOCUMENTS)) {
        files.push(await api.downloadSampleFile(sample.id, filename));
      }
      const sampleLanguages = Array.isArray(sample.languages) ? sample.languages : [];
      const nextSlots = files.map((file, i) =>
        makeSlot(file, normalizeLanguageCode(sampleLanguages[i]) || 'auto'),
      );
      while (nextSlots.length < 2) nextSlots.push(makeSlot());
      setSlots(nextSlots);
      setReferenceSlotId(null);
      nextSlots.forEach((slot) => {
        if (slot.file) assignFile(slot.id, slot.file, slot.language);
      });
    } catch (err) {
      setError(errorMessage(err, 'Could not load this sample into the workspace.'));
    } finally {
      setLoadingSampleId(null);
    }
  };

  const validSlots = slots.filter((s) => s.file && (s.status === 'ready' || s.status === 'uploaded'));
  const blockingSlots = slots.filter((s) => s.file && s.status !== 'ready' && s.status !== 'uploaded');
  const referenceValid = !referenceSlotId || validSlots.some((s) => s.id === referenceSlotId);
  const canCompare = !busy && validSlots.length >= 2 && blockingSlots.length === 0 && referenceValid;

  const compare = async () => {
    if (!canCompare) return;
    const ordered = validSlots;
    const referenceIndex = referenceSlotId
      ? ordered.findIndex((s) => s.id === referenceSlotId)
      : -1;
    setError(null);
    setStatusData(null);
    setPhase('uploading');
    ordered.forEach((s) => updateSlot(s.id, { status: 'uploading', error: null }));
    try {
      const uploaded = await api.uploadComparison(
        ordered.map((s) => s.file),
        ordered.map((s) => s.language || 'auto'),
        referenceIndex,
      );
      if (!mountedRef.current) return;
      // Backend confirms each file's detected language / counts.
      (uploaded.files || []).forEach((backendFile, i) => {
        if (ordered[i]) updateSlot(ordered[i].id, { status: 'uploaded', backend: backendFile });
      });
      setPhase('starting');
      await api.compare(uploaded.document_id);
      setPhase('processing');
      let failures = 0;
      for (;;) {
        let status;
        try {
          status = await api.status(uploaded.document_id);
          failures = 0;
        } catch (err) {
          failures += 1;
          if (failures >= 5) throw err;
          await sleep(1500);
          continue;
        }
        if (!mountedRef.current) return;
        setStatusData(status);
        if (status.status === 'completed') break;
        if (status.status === 'failed') {
          throw new Error(status.error || 'The comparison failed on the backend.');
        }
        await sleep(1000);
      }
      navigate(`/comparison/${uploaded.document_id}`);
    } catch (err) {
      if (!mountedRef.current) return;
      setError(errorMessage(err, 'The comparison could not be completed. Please try again.'));
      ordered.forEach((s) =>
        setSlots((prev) =>
          prev.map((slot) =>
            slot.id === s.id && slot.file ? { ...slot, status: 'ready' } : slot,
          ),
        ),
      );
      setPhase(null);
    }
  };

  const phaseLabel = {
    uploading: 'Uploading documents…',
    starting: 'Starting comparison…',
    processing: 'Comparing documents — real agent status below',
  }[phase];

  return (
    <div>
      <PageHeader
        title="Document comparison"
        description="Compare 2 to 5 language versions of the same document — English, Hindi, Bengali, Assamese and Telugu (తెలుగు) — to catch mismatched amounts, dates, percentages and eligibility rules before publication."
      />

      <ReferenceNote className="mb-5" />

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {slots.map((slot, i) => (
          <UploadCard
            key={slot.id}
            slot={slot}
            index={i}
            isReference={referenceSlotId === slot.id}
            canRemove={slots.length > 1}
            busy={busy}
            onFiles={handleFiles}
            onRemove={removeCard}
            onLanguage={(slotId, language) => updateSlot(slotId, { language })}
            onReference={setReferenceSlotId}
          />
        ))}
        {slots.length < MAX_DOCUMENTS && (
          <button
            type="button"
            onClick={addCard}
            disabled={busy}
            className="flex min-h-[220px] flex-col items-center justify-center gap-2 rounded-3xl border-2 border-dashed border-line bg-white/60 px-5 py-8 text-center transition hover:border-teal-400 hover:bg-teal-50/50 disabled:opacity-50"
          >
            <span className="flex h-11 w-11 items-center justify-center rounded-full bg-teal-100 text-teal-700">
              <Plus className="h-5 w-5" />
            </span>
            <span className="font-display text-sm font-semibold text-navy-900">Add document</span>
            <span className="text-[13px] text-muted">
              {slots.length} of {MAX_DOCUMENTS} cards — compare up to five versions
            </span>
          </button>
        )}
      </div>

      <label className="mt-4 flex cursor-pointer items-start gap-2.5 rounded-2xl border border-line bg-white px-4 py-3 text-sm shadow-card">
        <input
          type="radio"
          name="comparison-reference"
          checked={referenceSlotId === null}
          disabled={busy}
          onChange={() => setReferenceSlotId(null)}
          className="mt-0.5 h-4 w-4 shrink-0 accent-teal-600"
        />
        <span className="leading-snug text-navy-800">
          <span className="font-semibold">No authoritative reference</span>
          <span className="block text-xs text-muted">
            Default. Every version is compared against the others with no version treated as the
            anchor — and none assumed correct.
          </span>
        </span>
      </label>

      {samples.length > 0 && (
        <section className="mt-6 rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6">
          <h2 className="flex items-center gap-2 font-display text-base font-bold text-navy-900">
            <FlaskConical className="h-5 w-5 text-teal-600" /> Try a comparison sample
          </h2>
          <p className="mt-1 text-sm text-muted">
            Synthetic government-style versions in English, Hindi, Bengali, Assamese and Telugu
            (తెలుగు). Loading a sample fills the cards above — then press Compare Documents.
          </p>
          <div className="mt-4 grid gap-3 lg:grid-cols-2">
            {samples.map((sample) => {
              const sampleLanguages = (sample.files || []).map(
                (filename, i) =>
                  normalizeLanguageCode((sample.languages || [])[i]) || languageFromFilename(filename),
              );
              return (
                <div key={sample.id} className="rounded-2xl border border-line bg-surface p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h3 className="font-display text-[15px] font-semibold text-navy-900">
                        {sample.title || sample.id}
                      </h3>
                      {sample.description && (
                        <p className="mt-0.5 text-sm leading-relaxed text-muted">{sample.description}</p>
                      )}
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {(sample.files || []).map((filename, i) => (
                          <Chip key={filename} className="border-line bg-white text-navy-700">
                            <FileText className="h-3 w-3" /> {filename}
                            {sampleLanguages[i] && ` · ${languageLabel(sampleLanguages[i])}`}
                          </Chip>
                        ))}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => loadSample(sample)}
                      disabled={busy || loadingSampleId !== null}
                      className="inline-flex shrink-0 items-center gap-2 rounded-xl border border-teal-600 px-3.5 py-2 text-sm font-semibold text-teal-700 transition hover:bg-teal-50 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {loadingSampleId === sample.id ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <Upload className="h-4 w-4" />
                      )}
                      Load into workspace
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {error && (
        <div className="mt-5 flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800" role="alert">
          <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" /> {error}
        </div>
      )}

      {busy && (
        <section className="mt-5 rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6" aria-live="polite">
          <h2 className="mb-4 flex items-center gap-2 font-display text-base font-bold text-navy-900">
            <Loader2 className="h-5 w-5 animate-spin text-teal-600" /> {phaseLabel}
          </h2>
          {phase === 'processing' ? (
            <AgentStatusList status={statusData} />
          ) : (
            <p className="text-sm text-muted">
              {phase === 'uploading'
                ? 'Sending the documents and their language selections to the backend…'
                : 'Asking the backend to start the comparison agents…'}
            </p>
          )}
        </section>
      )}

      {/* Compare bar */}
      <div className="sticky bottom-4 z-20 mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-white/95 px-5 py-4 shadow-lift backdrop-blur">
        <p className="text-sm text-muted">
          <span className="font-display text-base font-bold text-navy-900">{validSlots.length}</span>{' '}
          of {MAX_DOCUMENTS} documents ready
          {validSlots.length < 2 && ' — add at least two valid documents to compare'}
          {blockingSlots.length > 0 && ' — fix or remove the highlighted card(s) first'}
          {referenceSlotId && referenceValid && (
            <>
              {' '}· reference: Document {slots.findIndex((s) => s.id === referenceSlotId) + 1} (not
              assumed correct)
            </>
          )}
        </p>
        <button
          type="button"
          onClick={compare}
          disabled={!canCompare}
          className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-6 py-3 font-display text-[15px] font-bold text-white shadow-card transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:shadow-none"
        >
          {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : <GitCompareArrows className="h-5 w-5" />}
          {busy ? phaseLabel : 'Compare Documents'}
        </button>
      </div>

      <PreviousComparisons />
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Results (/comparison/:id)                                           */
/* ------------------------------------------------------------------ */

function HighlightedText({ text, needles = [] }) {
  const cleanNeedles = [...new Set(needles.filter((n) => n && String(n).trim().length >= 2).map(String))];
  if (!text) return null;
  if (!cleanNeedles.length) return <>{text}</>;

  const highlightNeedles = (sentence, keyPrefix) => {
    const lower = sentence.toLowerCase();
    const ranges = [];
    cleanNeedles.forEach((needle) => {
      const target = needle.toLowerCase();
      let from = 0;
      for (;;) {
        const at = lower.indexOf(target, from);
        if (at < 0) break;
        ranges.push([at, at + target.length]);
        from = at + target.length;
      }
    });
    if (!ranges.length) return sentence;
    ranges.sort((a, b) => a[0] - b[0]);
    const parts = [];
    let cursor = 0;
    ranges.forEach(([start, end], i) => {
      if (start < cursor) return;
      if (start > cursor) parts.push(sentence.slice(cursor, start));
      parts.push(
        <mark key={`${keyPrefix}-${i}`} className="rounded bg-red-200 px-0.5 font-semibold text-red-900">
          {sentence.slice(start, end)}
        </mark>,
      );
      cursor = end;
    });
    if (cursor < sentence.length) parts.push(sentence.slice(cursor));
    return parts;
  };

  // Highlight the whole mismatched sentence, with the differing value marked.
  const sentences = String(text).split(/(?<=[.!?।॥])\s+/);
  return (
    <>
      {sentences.map((sentence, i) => {
        const mismatched = cleanNeedles.some((needle) =>
          sentence.toLowerCase().includes(needle.toLowerCase()),
        );
        return (
          <span
            key={i}
            className={mismatched ? 'rounded bg-red-50 px-0.5 underline decoration-red-300 decoration-2 underline-offset-2' : undefined}
          >
            {highlightNeedles(sentence, i)}
            {i < sentences.length - 1 ? ' ' : ''}
          </span>
        );
      })}
    </>
  );
}

function sectionStatusMeta(status) {
  const key = String(status || '').toLowerCase();
  if (['matched', 'match', 'agree', 'agreed', 'consistent', 'same', 'ok'].includes(key)) {
    return { label: 'Matched', chip: 'border-teal-200 bg-teal-50 text-teal-700', mismatch: false };
  }
  if (key.includes('missing')) {
    return { label: 'Missing in some versions', chip: 'border-amber-300 bg-amber-50 text-amber-800', mismatch: true };
  }
  if (key.includes('additional') || key.includes('extra') || key.includes('added')) {
    return { label: 'Additional content', chip: 'border-amber-300 bg-amber-50 text-amber-800', mismatch: true };
  }
  if (key.includes('partial')) {
    return { label: 'Partially matched', chip: 'border-amber-300 bg-amber-50 text-amber-800', mismatch: true };
  }
  if (key) {
    return {
      label: key.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase()),
      chip: 'border-red-200 bg-red-50 text-red-700',
      mismatch: true,
    };
  }
  return { label: 'Compared', chip: 'border-line bg-surface text-navy-700', mismatch: false };
}

function similarityLabel(similarity) {
  if (similarity == null || Number.isNaN(Number(similarity))) return null;
  const value = Number(similarity);
  return `${Math.round(value <= 1 ? value * 100 : value)}% similar`;
}

function DiscrepancyCard({ discrepancy, documents, referenceIndex, needlesFor }) {
  const severity = severityMeta(discrepancy.severity);
  const critical = discrepancy.severity === 'critical' || discrepancy.severity === 'high';
  const values = discrepancy.values || [];
  const presentIndexes = new Set(
    values.map((v) => (v.document_index == null ? null : Number(v.document_index))).filter((i) => i != null),
  );
  const kind = String(discrepancy.kind || '');
  const showMissingDocs =
    kind.includes('missing') || kind.includes('additional') || discrepancy.missing_documents;
  const missingDocs = showMissingDocs
    ? documents
        .map((doc, i) => ({ doc, i }))
        .filter(({ i }) => !presentIndexes.has(i))
    : [];
  const recommendation =
    discrepancy.recommendation || discrepancy.human_review || discrepancy.recommended_action;

  return (
    <article
      className={`rounded-2xl border bg-white p-5 shadow-card ${
        critical ? 'border-red-300 ring-1 ring-red-100' : 'border-line'
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className={`flex h-8 w-8 items-center justify-center rounded-lg ${critical ? 'bg-red-100 text-red-700' : 'bg-amber-50 text-amber-700'}`}>
          <TriangleAlert className="h-4 w-4" />
        </span>
        <h3 className="font-display text-[15px] font-bold text-navy-900">{discrepancyLabel(discrepancy.kind)}</h3>
        <Chip className={severity.chip}>{severity.label} severity</Chip>
        {discrepancy.section_id != null && (
          <Chip className="border-line bg-surface text-navy-700">Section {discrepancy.section_id}</Chip>
        )}
      </div>
      {discrepancy.explanation && (
        <p className="mt-2.5 text-sm leading-relaxed text-muted">{discrepancy.explanation}</p>
      )}
      <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {values.map((value, i) => {
          const docIndex = value.document_index == null ? i : Number(value.document_index);
          const isMissing =
            value.value == null || value.value === '' || value.missing === true;
          return (
            <div
              key={i}
              className={`rounded-xl border px-4 py-3 ${
                isMissing
                  ? 'border-dashed border-amber-300 bg-amber-50/60'
                  : critical
                    ? 'border-red-200 bg-red-50/60'
                    : 'border-line bg-surface'
              }`}
            >
              <p className="flex flex-wrap items-center gap-1.5 text-xs font-semibold text-muted">
                <FileText className="h-3.5 w-3.5" />
                {value.filename || documents[docIndex]?.filename || `Document ${docIndex + 1}`}
                {(value.language || documents[docIndex]?.language || documents[docIndex]?.detected_language) && (
                  <Chip className="border-line bg-white text-navy-700">
                    {languageLabel(value.language || documents[docIndex]?.language || documents[docIndex]?.detected_language)}
                  </Chip>
                )}
                {docIndex === referenceIndex && (
                  <Chip className="border-navy-900 bg-navy-900 text-white">Reference</Chip>
                )}
              </p>
              <p className={`mt-1.5 font-display text-xl font-bold ${isMissing ? 'text-amber-800' : critical ? 'text-red-800' : 'text-navy-900'}`}>
                {isMissing ? 'Missing / not stated' : value.value}
              </p>
              {value.passage && (
                <p className="mt-1.5 text-[13px] leading-relaxed text-muted">
                  “<HighlightedText text={value.passage} needles={needlesFor(docIndex, value.paragraph_id)} />”
                </p>
              )}
              {value.paragraph_id != null && (
                <p className="mt-1 text-[11px] font-medium text-slate-400">Paragraph ID {value.paragraph_id}</p>
              )}
            </div>
          );
        })}
        {missingDocs.map(({ doc, i }) => (
          <div key={`missing-${i}`} className="rounded-xl border border-dashed border-amber-300 bg-amber-50/60 px-4 py-3">
            <p className="flex flex-wrap items-center gap-1.5 text-xs font-semibold text-muted">
              <Unlink className="h-3.5 w-3.5 text-amber-600" />
              {doc.filename || `Document ${i + 1}`}
              <Chip className="border-line bg-white text-navy-700">
                {languageLabel(doc.language || doc.detected_language)}
              </Chip>
              {i === referenceIndex && <Chip className="border-navy-900 bg-navy-900 text-white">Reference</Chip>}
            </p>
            <p className="mt-1.5 font-display text-xl font-bold text-amber-800">Missing / not stated</p>
            <p className="mt-1.5 text-[13px] leading-relaxed text-muted">
              No matching value was found in this version.
            </p>
          </div>
        ))}
      </div>
      <p className="mt-4 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-[13px] leading-relaxed text-amber-900">
        <UserCheck className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
        <span>
          <span className="font-semibold">Human review recommended.</span>{' '}
          {recommendation ||
            'Verify this against the source records and decide which value is right — do not assume the reference version or any majority is correct.'}
        </span>
      </p>
    </article>
  );
}

/** Legacy alignment payloads (pre matched_sections) — unmatched list only. */
function legacyUnmatched(alignment, documents) {
  const unmatched = alignment?.unmatched;
  const normalise = (item, sideKey) => {
    if (item == null) return null;
    if (typeof item === 'string') return { text: item, filename: sideKey };
    const docIndex = item.document_index ?? item.doc_index ?? item.document;
    return {
      text: item.text || item.passage || item.content || item.heading || item.title || '',
      filename:
        item.filename ||
        (typeof docIndex === 'number' ? documents[docIndex]?.filename : null) ||
        (sideKey ? String(sideKey).replace(/_/g, ' ') : null),
      language: item.language,
      kind: item.kind || item.type,
    };
  };
  if (Array.isArray(unmatched)) return unmatched.map((i) => normalise(i)).filter(Boolean);
  if (unmatched && typeof unmatched === 'object') {
    return Object.entries(unmatched).flatMap(([side, items]) =>
      Array.isArray(items)
        ? items.map((i) => normalise(i, side)).filter(Boolean)
        : [normalise(items, side)].filter(Boolean),
    );
  }
  return [];
}

function ComparisonResults({ id }) {
  const navigate = useNavigate();
  const [results, setResults] = useState(null);
  const [error, setError] = useState(null);
  const [severityFilter, setSeverityFilter] = useState('all');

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
      setError(errorMessage(err, 'Could not load the comparison.'));
    }
  }, [id, navigate]);

  useEffect(() => {
    load();
  }, [load]);

  const comparison = results?.comparison || {};
  const documents = useMemo(() => results?.documents || [], [results]);
  const matchedSections = useMemo(
    () => comparison.matched_sections || results?.matched_sections || [],
    [comparison, results],
  );
  const referenceIndex = Number(results?.reference_index ?? comparison.reference_index ?? -1);
  const stats = comparison.stats || results?.stats || {};

  const discrepancies = useMemo(() => {
    const order = { critical: 0, high: 1, medium: 2, low: 3 };
    const raw = comparison.discrepancies || results?.discrepancies || [];
    return [...raw].sort((a, b) => (order[a.severity] ?? 4) - (order[b.severity] ?? 4));
  }, [comparison, results]);

  const visibleDiscrepancies =
    severityFilter === 'all'
      ? discrepancies
      : discrepancies.filter((d) => d.severity === severityFilter);

  /** Differing values/passages per document+paragraph, for highlighting. */
  const needlesFor = useCallback(
    (documentIndex, paragraphId, text) => {
      const specific = [];
      const docLevel = [];
      discrepancies.forEach((d) => {
        (d.values || []).forEach((v) => {
          if (v.document_index == null || Number(v.document_index) !== documentIndex) return;
          const needles = [];
          if (v.value != null && String(v.value).trim()) needles.push(String(v.value));
          if (v.passage && v.passage.length <= 160) needles.push(v.passage);
          docLevel.push(...needles);
          if (
            paragraphId == null ||
            v.paragraph_id == null ||
            String(v.paragraph_id) === String(paragraphId)
          ) {
            specific.push(...needles);
          }
        });
      });
      if (specific.length || !text) return specific;
      const lower = String(text).toLowerCase();
      return docLevel.filter((needle) => lower.includes(needle.toLowerCase()));
    },
    [discrepancies],
  );

  if (!results && !error) return <Spinner label="Loading comparison…" />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  const criticalCount = discrepancies.filter((d) => d.severity === 'critical').length;
  const highCount = discrepancies.filter((d) => d.severity === 'high').length;
  const languageCodes = [
    ...new Set(
      documents
        .map((d) => normalizeLanguageCode(d.language) || normalizeLanguageCode(d.detected_language))
        .filter(Boolean),
    ),
  ];
  const statCount = (value, fallback) =>
    typeof value === 'number' ? value : Array.isArray(value) ? value.length : fallback;
  const matchedCount = statCount(
    stats.matched_sections ?? stats.matched_section_count,
    matchedSections.length,
  );
  const missingFromSections = matchedSections.flatMap((section) => {
    const present = new Set(
      (section.entries || []).map((e) => Number(e.document_index)),
    );
    return documents
      .map((doc, i) => ({ doc, i, section }))
      .filter(({ i }) => !present.has(i));
  });
  const legacyMissing = matchedSections.length ? [] : legacyUnmatched(results.alignment, documents);
  const missingCount = statCount(
    stats.missing_sections ?? stats.missing_count,
    missingFromSections.length + legacyMissing.length,
  );
  const columnStyle = {
    gridTemplateColumns: `repeat(${Math.max(documents.length, 1)}, minmax(260px, 1fr))`,
  };

  const docHeader = (doc, i) => (
    <div className="min-w-0">
      <div className="flex flex-wrap items-center gap-1.5">
        <FileText className="h-4 w-4 shrink-0 text-teal-700" />
        <span className="truncate font-display text-[15px] font-semibold text-navy-900" title={doc?.filename}>
          {doc?.filename || `Document ${i + 1}`}
        </span>
        {i === referenceIndex && (
          <Chip className="border-navy-900 bg-navy-900 text-white">Authoritative reference</Chip>
        )}
      </div>
      <div className="mt-1.5 flex flex-wrap gap-1.5">
        <Chip className="border-teal-200 bg-teal-50 text-teal-700">
          {languageLabel(doc?.language || doc?.detected_language)}
        </Chip>
        {doc?.detected_language &&
          normalizeLanguageCode(doc.detected_language) !== normalizeLanguageCode(doc.language) &&
          doc?.language && (
            <Chip className="border-line bg-surface text-navy-700">
              Detected: {languageLabel(doc.detected_language)}
            </Chip>
          )}
        {doc?.paragraph_count != null && (
          <Chip className="border-line bg-surface text-navy-700">{doc.paragraph_count} paragraphs</Chip>
        )}
        {doc?.word_count != null && (
          <Chip className="border-line bg-surface text-navy-700">{doc.word_count} words</Chip>
        )}
      </div>
    </div>
  );

  const missingCell = (doc, i) => (
    <div className="flex h-full flex-col justify-center rounded-xl border border-dashed border-amber-300 bg-amber-50/60 px-4 py-3">
      <p className="flex items-center gap-1.5 text-[13px] font-semibold text-amber-800">
        <Unlink className="h-3.5 w-3.5" /> Missing in this document
      </p>
      <p className="mt-1 text-xs leading-relaxed text-muted">
        {doc?.filename || `Document ${i + 1}`} has no matching section here — content may have been
        dropped, or added only in the other version(s).
      </p>
    </div>
  );

  return (
    <div>
      <PageHeader
        title="Document comparison"
        description={documents.map((d) => d.filename).join('  ·  ')}
        actions={
          <>
            <Link
              to="/comparison"
              className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 shadow-card transition hover:border-teal-500 hover:text-teal-700"
            >
              <GitCompareArrows className="h-4 w-4 text-teal-600" /> New comparison
            </Link>
            <Link
              to={`/review/${id}`}
              className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 shadow-card transition hover:border-teal-500 hover:text-teal-700"
            >
              <SpellCheck className="h-4 w-4 text-teal-600" /> Review corrections
            </Link>
            <a
              href={api.exportUrl(id, 'discrepancy')}
              download
              className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-4 py-2.5 text-sm font-semibold text-white shadow-card transition hover:bg-teal-700"
            >
              <Download className="h-4 w-4" /> Download comparison report
            </a>
            <Link
              to={`/report/${id}`}
              className="inline-flex items-center gap-2 rounded-xl bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white shadow-card transition hover:bg-navy-700"
            >
              <BarChart3 className="h-4 w-4" /> View report
            </Link>
          </>
        }
      />

      {results.ai_available === false && (
        <AiUnavailableBanner message={results.ai_message} className="mb-5" />
      )}

      {referenceIndex >= 0 && documents[referenceIndex] ? (
        <p className="mb-5 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-[13px] leading-relaxed text-amber-900">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <span>
            <span className="font-semibold">{documents[referenceIndex].filename}</span> was marked
            as the authoritative reference to anchor the alignment. That does not mean it is assumed
            correct — every disagreement below still needs a human decision.
          </span>
        </p>
      ) : (
        <ReferenceNote className="mb-5" />
      )}

      {/* Summary strip */}
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-6">
        {[
          { label: 'Documents compared', value: documents.length },
          { label: 'Matched sections', value: matchedCount },
          { label: 'Discrepancies', value: discrepancies.length },
          {
            label: 'Critical / high',
            value: `${criticalCount} / ${highCount}`,
            alert: criticalCount > 0,
          },
          { label: 'Missing / additional', value: missingCount, alert: missingCount > 0 },
          {
            label: 'Languages compared',
            value: languageCodes.length,
            sub: languageCodes.map((c) => languageLabel(c)).join(' · '),
          },
        ].map((card) => (
          <div
            key={card.label}
            className={`rounded-2xl border p-4 shadow-card ${card.alert ? 'border-red-300 bg-red-50' : 'border-line bg-white'}`}
          >
            <p className={`font-display text-2xl font-bold ${card.alert ? 'text-red-800' : 'text-navy-900'}`}>
              {card.value}
            </p>
            <p className="mt-0.5 text-xs font-medium uppercase tracking-wide text-muted">{card.label}</p>
            {card.sub && <p className="mt-1 text-xs leading-relaxed text-muted">{card.sub}</p>}
          </div>
        ))}
      </div>

      {/* Discrepancies */}
      <section className="mb-8">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-display text-lg font-bold text-navy-900">Discrepancies between versions</h2>
          {discrepancies.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {['all', 'critical', 'high', 'medium', 'low'].map((severity) => {
                const count =
                  severity === 'all'
                    ? discrepancies.length
                    : discrepancies.filter((d) => d.severity === severity).length;
                if (severity !== 'all' && count === 0) return null;
                return (
                  <button
                    key={severity}
                    type="button"
                    onClick={() => setSeverityFilter(severity)}
                    className={`rounded-full border px-3 py-1 text-xs font-semibold capitalize transition ${
                      severityFilter === severity
                        ? 'border-navy-900 bg-navy-900 text-white'
                        : 'border-line bg-white text-navy-700 hover:border-teal-500 hover:text-teal-700'
                    }`}
                  >
                    {severity} · {count}
                  </button>
                );
              })}
            </div>
          )}
        </div>
        {discrepancies.length === 0 ? (
          <EmptyState
            icon={CheckCircle2}
            title="No discrepancies found"
            description="The versions agree on every amount, date, percentage and identifier the consistency agent could check. A human should still give the documents a final read before publication."
          />
        ) : visibleDiscrepancies.length === 0 ? (
          <p className="rounded-2xl border border-line bg-white px-5 py-8 text-center text-sm text-muted shadow-card">
            No {severityFilter} discrepancies in this comparison.
          </p>
        ) : (
          <div className="space-y-4">
            {visibleDiscrepancies.map((d, i) => (
              <DiscrepancyCard
                key={d.discrepancy_id || i}
                discrepancy={d}
                documents={documents}
                referenceIndex={referenceIndex}
                needlesFor={needlesFor}
              />
            ))}
          </div>
        )}
      </section>

      {/* Missing / additional content */}
      {(missingFromSections.length > 0 || legacyMissing.length > 0) && (
        <section className="mb-8 rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6">
          <h2 className="flex items-center gap-2 font-display text-lg font-bold text-navy-900">
            <Unlink className="h-5 w-5 text-amber-600" /> Missing / additional content
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-muted">
            Sections present in some versions but not others. Check whether content was dropped in
            translation or added to only one version — neither is assumed correct.
          </p>
          <ul className="mt-4 space-y-2.5">
            {missingFromSections.map(({ doc, i, section }, index) => (
              <li key={`section-${index}`} className="rounded-xl border border-amber-200 bg-amber-50/60 px-4 py-3 text-sm">
                <span className="font-semibold text-amber-900">
                  Section {section.section_id ?? '—'} is missing in {doc.filename || `Document ${i + 1}`}
                </span>{' '}
                <Chip className="border-line bg-white text-navy-700">
                  {languageLabel(doc.language || doc.detected_language)}
                </Chip>
                <span className="mt-1 block text-[13px] leading-relaxed text-muted">
                  Present in:{' '}
                  {(section.entries || [])
                    .map((e) => e.filename || documents[e.document_index]?.filename || `Document ${(e.document_index ?? 0) + 1}`)
                    .join(' · ') || 'other version(s)'}
                </span>
              </li>
            ))}
            {legacyMissing.map((item, i) => (
              <li key={`legacy-${i}`} className="rounded-xl border border-amber-200 bg-amber-50/60 px-4 py-3">
                <p className="flex flex-wrap items-center gap-1.5 text-xs font-semibold text-amber-900">
                  <Unlink className="h-3.5 w-3.5" />
                  {item.filename || 'Unmatched section'}
                  {item.language && (
                    <Chip className="border-line bg-white text-navy-700">{languageLabel(item.language)}</Chip>
                  )}
                  {item.kind && (
                    <Chip className="border-amber-300 bg-white capitalize text-amber-800">
                      {String(item.kind).replace(/_/g, ' ')}
                    </Chip>
                  )}
                </p>
                {item.text && <p className="mt-1.5 text-sm leading-relaxed text-navy-800">“{item.text}”</p>}
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Matched sections, one column per document (scrolls for 3–5) */}
      <section className="rounded-3xl border border-line bg-white shadow-card">
        <div className="border-b border-line px-5 py-4 sm:px-6">
          <h2 className="flex items-center gap-2 font-display text-lg font-bold text-navy-900">
            <AlignLeft className="h-5 w-5 text-teal-600" /> Matched sections side by side
          </h2>
          <p className="mt-1 text-sm text-muted">
            {documents.length > 2
              ? 'Scroll sideways to see all versions. Mismatched sentences and differing values are highlighted.'
              : 'Mismatched sentences and differing values are highlighted.'}
          </p>
        </div>
        {documents.length < 2 ? (
          <p className="px-5 py-8 text-center text-sm text-muted">
            This analysis contains a single document, so there is nothing to compare side by side.
          </p>
        ) : (
          <div className="slim-scroll overflow-x-auto">
            <div style={{ minWidth: documents.length > 2 ? documents.length * 280 : undefined }}>
              <div className="grid gap-0 border-b border-line" style={columnStyle}>
                {documents.map((doc, i) => (
                  <div key={i} className={`px-5 py-4 ${i > 0 ? 'border-l border-line' : ''}`}>
                    {docHeader(doc, i)}
                  </div>
                ))}
              </div>

              {matchedSections.length > 0 ? (
                <div className="slim-scroll max-h-[820px] overflow-y-auto">
                  {matchedSections.map((section, sectionIndex) => {
                    const meta = sectionStatusMeta(section.status);
                    const similarity = similarityLabel(section.similarity);
                    const entriesByDoc = new Map(
                      (section.entries || []).map((entry, i) => [
                        entry.document_index == null ? i : Number(entry.document_index),
                        entry,
                      ]),
                    );
                    return (
                      <div
                        key={section.section_id ?? sectionIndex}
                        className={`border-b border-line/70 last:border-0 ${sectionIndex % 2 ? 'bg-surface/60' : ''}`}
                      >
                        <div className="flex flex-wrap items-center gap-2 px-5 pt-4">
                          <span className="font-display text-sm font-bold text-navy-900">
                            Section {section.section_id ?? sectionIndex + 1}
                          </span>
                          <Chip className={meta.chip}>{meta.label}</Chip>
                          {similarity && (
                            <Chip className="border-line bg-white text-navy-700">{similarity}</Chip>
                          )}
                        </div>
                        <div className="grid" style={columnStyle}>
                          {documents.map((doc, i) => {
                            const entry = entriesByDoc.get(i);
                            return (
                              <div key={i} className={`px-5 py-3.5 ${i > 0 ? 'border-l border-line/60' : ''}`}>
                                {entry ? (
                                  <div
                                    className={`h-full rounded-xl px-3.5 py-3 ${
                                      meta.mismatch ? 'border border-red-100 bg-red-50/40' : 'bg-transparent'
                                    }`}
                                  >
                                    <p className="mb-1.5 flex flex-wrap items-center gap-1.5 text-[11px] font-semibold text-muted">
                                      {entry.filename || doc.filename}
                                      <Chip className="border-line bg-white text-navy-700">
                                        {languageLabel(entry.language || doc.language || doc.detected_language)}
                                      </Chip>
                                      {entry.paragraph_id != null && <span>Paragraph ID {entry.paragraph_id}</span>}
                                    </p>
                                    <p className="text-[14.5px] leading-relaxed text-navy-800">
                                      <HighlightedText
                                        text={entry.text || ''}
                                        needles={needlesFor(i, entry.paragraph_id, entry.text)}
                                      />
                                    </p>
                                  </div>
                                ) : (
                                  missingCell(doc, i)
                                )}
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                /* Fallback for older results without matched_sections:
                   align paragraphs by position across every document. */
                <div className="slim-scroll max-h-[720px] overflow-y-auto">
                  {Array.from(
                    { length: Math.max(...documents.map((d) => d.paragraphs?.length || 0), 0) },
                    (_, row) => (
                      <div key={row} className={`grid ${row % 2 ? 'bg-surface/60' : ''}`} style={columnStyle}>
                        {documents.map((doc, i) => {
                          const paragraph = doc.paragraphs?.[row];
                          return (
                            <div
                              key={i}
                              className={`flex gap-3 px-5 py-3.5 ${i > 0 ? 'border-l border-line/60' : ''}`}
                            >
                              <span className="mt-0.5 shrink-0 text-xs font-bold text-slate-300">{row + 1}</span>
                              {paragraph ? (
                                <p className="text-[14.5px] leading-relaxed text-navy-800">
                                  <HighlightedText
                                    text={paragraph.text || ''}
                                    needles={needlesFor(i, paragraph.paragraph_id, paragraph.text)}
                                  />
                                </p>
                              ) : (
                                <div className="flex-1">{missingCell(doc, i)}</div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    ),
                  )}
                  {documents.every((d) => !(d.paragraphs || []).length) && (
                    <p className="px-5 py-8 text-center text-sm text-muted">No paragraph text was extracted.</p>
                  )}
                </div>
              )}
            </div>
          </div>
        )}
      </section>

      <section className="mt-5 rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6">
        <h2 className="font-display text-lg font-bold text-navy-900">Export</h2>
        <p className="mb-4 mt-1 text-sm text-muted">
          Download the comparison (discrepancy) report or the full analysis report for this
          comparison.
        </p>
        <ExportButtons documentId={id} />
      </section>
    </div>
  );
}

export default function Comparison() {
  const { id } = useParams();
  if (!id) return <ComparisonWorkspace />;
  return <ComparisonResults id={id} />;
}
