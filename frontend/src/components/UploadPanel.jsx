import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  UploadCloud,
  FileText,
  X,
  Loader2,
  ClipboardPaste,
  Files,
  Sparkles,
  CircleAlert,
  FileWarning,
} from 'lucide-react';
import api, { errorMessage } from '../services/api';
import { formatBytes, LANGUAGE_OPTIONS, languageLabel, detectFileLanguagePreview } from '../lib/format';
import { AiUnavailableBanner, useHealth } from './ui';

const ACCEPTED = ['.docx', '.pdf', '.txt'];

function isAccepted(file) {
  return ACCEPTED.some((ext) => file.name.toLowerCase().endsWith(ext));
}

export default function UploadPanel({ initialMode = 'single' }) {
  const navigate = useNavigate();
  const { health } = useHealth();
  const fileInputRef = useRef(null);

  const [tab, setTab] = useState('files'); // files | text
  const [files, setFiles] = useState([]);
  const [dragging, setDragging] = useState(false);
  const [text, setText] = useState('');
  const [textFilename, setTextFilename] = useState('');
  const [mode, setMode] = useState(initialMode);
  const [language, setLanguage] = useState(
    () => localStorage.getItem('bg-default-language') || 'auto',
  );
  const [previews, setPreviews] = useState({}); // filename:size -> detected preview code
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState('');
  const [error, setError] = useState(null);

  const addFiles = (incoming) => {
    const list = Array.from(incoming || []);
    const valid = list.filter(isAccepted);
    const invalid = list.filter((f) => !isAccepted(f));
    if (invalid.length) {
      setError(
        `Unsupported file type: ${invalid.map((f) => f.name).join(', ')}. Please use DOCX, PDF or TXT.`,
      );
    } else {
      setError(null);
    }
    setFiles((prev) => {
      const seen = new Set(prev.map((f) => `${f.name}:${f.size}`));
      const merged = [...prev, ...valid.filter((f) => !seen.has(`${f.name}:${f.size}`))];
      if (merged.length > 1) setMode('comparison');
      return merged;
    });
  };

  const removeFile = (index) => setFiles((prev) => prev.filter((_, i) => i !== index));

  // Client-side script-detection preview per file (backend confirms on upload).
  useEffect(() => {
    let cancelled = false;
    files.forEach((file) => {
      const key = `${file.name}:${file.size}`;
      if (previews[key] !== undefined) return;
      detectFileLanguagePreview(file).then((preview) => {
        if (!cancelled) setPreviews((prev) => ({ ...prev, [key]: preview.code }));
      });
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [files]);

  const canSubmit =
    !busy && (tab === 'files' ? files.length > 0 : text.trim().length >= 20);

  const submit = async () => {
    setError(null);
    if (tab === 'files' && mode === 'comparison' && files.length < 2) {
      setError('Comparison mode needs at least two documents. Add another file or switch to single-document mode.');
      return;
    }
    if (tab === 'text' && mode === 'comparison') {
      setError('Comparison mode needs two files. Switch to single-document mode for pasted text, or upload files.');
      return;
    }
    setBusy(true);
    try {
      setStage('Uploading…');
      const uploaded =
        tab === 'files' && mode === 'comparison'
          ? await api.uploadComparison(
              files,
              files.map(() => language),
              -1,
            )
          : tab === 'files'
            ? await api.uploadFiles(files, mode, language)
          : await api.uploadText({
              text: text.trim(),
              filename: textFilename.trim() || undefined,
              mode,
              language,
            });
      setStage('Starting analysis…');
      if (mode === 'comparison') {
        await api.compare(uploaded.document_id).catch(() => api.analyze(uploaded.document_id));
      } else {
        await api.analyze(uploaded.document_id);
      }
      navigate(`/processing/${uploaded.document_id}`);
    } catch (err) {
      setError(errorMessage(err, 'Upload failed. Please check the file and try again.'));
      setBusy(false);
      setStage('');
    }
  };

  const tabBtn = (active) =>
    `flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-semibold transition ${
      active ? 'bg-navy-900 text-white shadow-card' : 'text-muted hover:bg-slate-100 hover:text-navy-900'
    }`;

  const selectClass =
    'w-full rounded-xl border border-line bg-white px-3 py-2.5 text-sm font-medium text-navy-900 outline-none transition focus:border-teal-500 focus:ring-2 focus:ring-teal-100';

  return (
    <div className="rounded-2xl border border-line bg-white p-5 shadow-card sm:p-6">
      {health && !health.ai_available && (
        <AiUnavailableBanner message={health.message} className="mb-5" />
      )}

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-1.5 rounded-xl bg-surface p-1">
          <button className={tabBtn(tab === 'files')} onClick={() => setTab('files')}>
            <Files className="h-4 w-4" /> Upload files
          </button>
          <button className={tabBtn(tab === 'text')} onClick={() => setTab('text')}>
            <ClipboardPaste className="h-4 w-4" /> Paste text
          </button>
        </div>
        <p className="text-xs font-medium text-muted">Supported: DOCX · PDF (text-based) · TXT</p>
      </div>

      {tab === 'files' ? (
        <>
          <div
            role="button"
            tabIndex={0}
            aria-label="Drop documents here or click to browse"
            onClick={() => fileInputRef.current?.click()}
            onKeyDown={(e) => e.key === 'Enter' && fileInputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              addFiles(e.dataTransfer.files);
            }}
            className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition ${
              dragging
                ? 'border-teal-500 bg-teal-50'
                : 'border-line bg-surface hover:border-teal-400 hover:bg-teal-50/50'
            }`}
          >
            <span className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-teal-100 text-teal-700">
              <UploadCloud className="h-6 w-6" />
            </span>
            <p className="font-display text-[15px] font-semibold text-navy-900">
              Drag &amp; drop documents here
            </p>
            <p className="mt-1 text-sm text-muted">
              or <span className="font-semibold text-teal-700 underline underline-offset-2">browse files</span>{' '}
              — add two or more for cross-language comparison
            </p>
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".docx,.pdf,.txt"
              className="hidden"
              onChange={(e) => {
                addFiles(e.target.files);
                e.target.value = '';
              }}
            />
          </div>

          <p className="mt-3 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-[13px] leading-relaxed text-amber-900">
            <FileWarning className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <span>
              <span className="font-semibold">PDF:</span> text-based PDF only — scanned or
              image-only PDFs are not supported (OCR not supported). If a PDF contains no
              extractable text, the upload will fail with an error instead of analysing blank
              pages.
            </span>
          </p>

          {files.length > 0 && (
            <ul className="mt-4 space-y-2">
              {files.map((file, i) => (
                <li
                  key={`${file.name}-${i}`}
                  className="flex items-center gap-3 rounded-xl border border-line bg-surface px-3.5 py-2.5"
                >
                  <FileText className="h-5 w-5 shrink-0 text-teal-600" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-navy-900">{file.name}</p>
                    <p className="text-xs text-muted">
                      {formatBytes(file.size)}
                      {previews[`${file.name}:${file.size}`]
                        ? ` · Preview: ${languageLabel(previews[`${file.name}:${file.size}`])} (backend confirms)`
                        : ''}
                      {file.name.toLowerCase().endsWith('.pdf') &&
                        ' · PDF — must contain selectable text (no OCR)'}
                    </p>
                  </div>
                  <button
                    onClick={() => removeFile(i)}
                    className="rounded-lg p-1.5 text-muted transition hover:bg-red-50 hover:text-red-600"
                    aria-label={`Remove ${file.name}`}
                  >
                    <X className="h-4 w-4" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <div className="space-y-3">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={9}
            placeholder="Paste the document text here — English, हिन्दी, বাংলা, অসমীয়া or తెలుగు…"
            className="w-full resize-y rounded-2xl border border-line bg-surface px-4 py-3 text-[15px] leading-relaxed text-navy-900 outline-none transition placeholder:text-slate-400 focus:border-teal-500 focus:ring-2 focus:ring-teal-100"
          />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <input
              value={textFilename}
              onChange={(e) => setTextFilename(e.target.value)}
              placeholder="Document name (optional)"
              className="w-full max-w-xs rounded-xl border border-line bg-white px-3 py-2.5 text-sm outline-none transition focus:border-teal-500 focus:ring-2 focus:ring-teal-100"
            />
            <p className="text-xs text-muted">
              {text.trim() ? `${text.trim().split(/\s+/).length} words` : 'Minimum 20 characters'}
            </p>
          </div>
        </div>
      )}

      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1.5 block text-[13px] font-semibold text-navy-700">Analysis mode</span>
          <select value={mode} onChange={(e) => setMode(e.target.value)} className={selectClass}>
            <option value="single">Single document — proofread &amp; verify</option>
            <option value="comparison">Comparison — check versions against each other</option>
          </select>
        </label>
        <label className="block">
          <span className="mb-1.5 block text-[13px] font-semibold text-navy-700">Document language</span>
          <select value={language} onChange={(e) => setLanguage(e.target.value)} className={selectClass}>
            {LANGUAGE_OPTIONS.map((option) => (
              <option key={option.code} value={option.code}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && (
        <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">
          <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-medium">{error}</p>
            {/scanned|ocr|no (extractable )?text|empty|image.only/i.test(error) && (
              <p className="mt-1 leading-relaxed">
                This usually means the PDF is scanned/image-only or empty. BhashaGuard supports
                text-based PDF only (OCR not supported) — please upload the original DOCX/TXT, a
                text-based PDF, or paste the text instead.
              </p>
            )}
          </div>
        </div>
      )}

      <button
        onClick={submit}
        disabled={!canSubmit}
        className="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-teal-600 px-5 py-3 font-display text-[15px] font-bold text-white shadow-card transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:shadow-none sm:w-auto"
      >
        {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : <Sparkles className="h-5 w-5" />}
        {busy ? stage || 'Working…' : 'Analyze document'}
      </button>
    </div>
  );
}
