import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  History as HistoryIcon,
  Trash2,
  Download,
  Search,
  FileText,
  GitCompareArrows,
  Loader2,
  Upload,
} from 'lucide-react';
import api, { errorMessage } from '../services/api';
import { PageHeader, Spinner, ErrorState, EmptyState, Chip } from '../components/ui';
import { formatDate, languageLabel, LANGUAGES, normalizeLanguageCode } from '../lib/format';
import { docDestination } from './Dashboard';

const STATUS_CHIP = {
  completed: 'border-teal-200 bg-teal-50 text-teal-700',
  processing: 'border-blue-200 bg-blue-50 text-blue-700',
  uploaded: 'border-slate-200 bg-slate-50 text-slate-600',
  failed: 'border-red-200 bg-red-50 text-red-700',
};

export default function History() {
  const navigate = useNavigate();
  const [documents, setDocuments] = useState(null);
  const [error, setError] = useState(null);
  const [search, setSearch] = useState('');
  const [modeFilter, setModeFilter] = useState('all');
  const [languageFilter, setLanguageFilter] = useState('all');
  const [deletingId, setDeletingId] = useState(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const data = await api.history();
      setDocuments(data.documents || []);
    } catch (err) {
      setError(errorMessage(err, 'Could not load review history.'));
      setDocuments([]);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const visible = useMemo(
    () =>
      (documents || []).filter((doc) => {
        if (modeFilter !== 'all' && doc.mode !== modeFilter) return false;
        if (
          languageFilter !== 'all' &&
          !(doc.languages || []).some((l) => normalizeLanguageCode(l) === languageFilter)
        )
          return false;
        if (search.trim()) {
          const q = search.trim().toLowerCase();
          if (!(doc.filenames || []).join(' ').toLowerCase().includes(q)) return false;
        }
        return true;
      }),
    [documents, search, modeFilter, languageFilter],
  );

  const remove = async (doc) => {
    const name = (doc.filenames || []).join(', ') || doc.document_id;
    if (!window.confirm(`Delete “${name}” and its analysis permanently?`)) return;
    setDeletingId(doc.document_id);
    try {
      await api.deleteDocument(doc.document_id);
      setDocuments((prev) => (prev || []).filter((d) => d.document_id !== doc.document_id));
    } catch (err) {
      setError(errorMessage(err, 'Could not delete this document.'));
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Review history"
        description="Every document analyzed in this workspace. Open a review, download exports, or delete an analysis."
      />

      <div className="mb-5 flex flex-wrap items-center gap-2">
        <label className="relative min-w-[220px] flex-1 sm:max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by filename…"
            className="w-full rounded-xl border border-line bg-white py-2.5 pl-9 pr-3 text-sm shadow-card outline-none focus:border-teal-500"
          />
        </label>
        <select
          value={modeFilter}
          onChange={(e) => setModeFilter(e.target.value)}
          className="rounded-xl border border-line bg-white px-3 py-2.5 text-sm font-medium shadow-card outline-none focus:border-teal-500"
        >
          <option value="all">All modes</option>
          <option value="single">Single document</option>
          <option value="comparison">Comparison</option>
        </select>
        <select
          value={languageFilter}
          onChange={(e) => setLanguageFilter(e.target.value)}
          aria-label="Filter by language"
          className="rounded-xl border border-line bg-white px-3 py-2.5 text-sm font-medium shadow-card outline-none focus:border-teal-500"
        >
          <option value="all">All languages</option>
          {LANGUAGES.map((language) => (
            <option key={language.code} value={language.code}>
              {language.label}
            </option>
          ))}
        </select>
      </div>

      {documents === null && <Spinner label="Loading history…" />}
      {error && documents !== null && documents.length === 0 && <ErrorState message={error} onRetry={load} />}
      {error && documents !== null && documents.length > 0 && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800" role="alert">
          {error}
        </div>
      )}

      {documents !== null && !error && documents.length === 0 && (
        <EmptyState
          icon={HistoryIcon}
          title="No documents analyzed yet"
          description="Your analyzed documents will appear here with their findings, status and exports."
          action={
            <Link
              to="/dashboard#upload"
              className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-4 py-2.5 text-sm font-semibold text-white shadow-card transition hover:bg-teal-700"
            >
              <Upload className="h-4 w-4" /> Upload a document
            </Link>
          }
        />
      )}

      {documents !== null && documents.length > 0 && visible.length === 0 && (
        <EmptyState
          icon={Search}
          title="No documents match"
          description="Try a different filename search or mode filter."
        />
      )}

      {visible.length > 0 && (
        <div className="overflow-hidden rounded-3xl border border-line bg-white shadow-card">
          <div className="slim-scroll overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-sm">
              <thead>
                <tr className="border-b border-line bg-surface text-xs uppercase tracking-wide text-muted">
                  <th className="px-5 py-3.5 font-semibold">Document</th>
                  <th className="px-3 py-3.5 font-semibold">Uploaded</th>
                  <th className="px-3 py-3.5 font-semibold">Languages</th>
                  <th className="px-3 py-3.5 font-semibold">Mode</th>
                  <th className="px-3 py-3.5 font-semibold">Findings</th>
                  <th className="px-3 py-3.5 font-semibold">Status</th>
                  <th className="px-5 py-3.5 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((doc) => (
                  <tr key={doc.document_id} className="border-b border-line/70 last:border-0 hover:bg-surface/70">
                    <td className="max-w-[300px] px-5 py-3.5">
                      <button
                        onClick={() => navigate(docDestination(doc))}
                        className="flex items-center gap-2.5 text-left font-medium text-navy-900 hover:text-teal-700"
                        title={(doc.filenames || []).join(', ')}
                      >
                        {doc.mode === 'comparison' ? (
                          <GitCompareArrows className="h-4 w-4 shrink-0 text-violet-600" />
                        ) : (
                          <FileText className="h-4 w-4 shrink-0 text-teal-600" />
                        )}
                        <span className="truncate">{(doc.filenames || []).join('  ·  ') || 'Untitled'}</span>
                      </button>
                    </td>
                    <td className="whitespace-nowrap px-3 py-3.5 text-muted">{formatDate(doc.uploaded_at)}</td>
                    <td className="px-3 py-3.5">
                      <div className="flex flex-wrap gap-1">
                        {(doc.languages || []).filter(Boolean).map((lang) => (
                          <Chip key={lang} className="border-line bg-surface text-navy-700">{languageLabel(lang)}</Chip>
                        ))}
                        {!(doc.languages || []).filter(Boolean).length && <span className="text-muted">—</span>}
                      </div>
                    </td>
                    <td className="px-3 py-3.5 capitalize text-navy-700">{doc.mode || 'single'}</td>
                    <td className="px-3 py-3.5 font-semibold text-navy-900">{doc.findings_count ?? '—'}</td>
                    <td className="px-3 py-3.5">
                      <Chip className={STATUS_CHIP[doc.status] || STATUS_CHIP.uploaded}>
                        {(doc.status || 'uploaded').replace(/^\w/, (c) => c.toUpperCase())}
                      </Chip>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          onClick={() => navigate(docDestination(doc))}
                          className="rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-teal-700"
                        >
                          {doc.status === 'completed' ? 'Open review' : 'Open'}
                        </button>
                        <a
                          href={api.exportUrl(doc.document_id, 'docx')}
                          download
                          title="Download corrected DOCX"
                          className="rounded-lg border border-line bg-white p-1.5 text-navy-700 transition hover:border-teal-500 hover:text-teal-700"
                        >
                          <Download className="h-4 w-4" />
                        </a>
                        <button
                          onClick={() => remove(doc)}
                          disabled={deletingId === doc.document_id}
                          title="Delete document"
                          className="rounded-lg border border-line bg-white p-1.5 text-navy-700 transition hover:border-red-300 hover:text-red-700 disabled:opacity-50"
                        >
                          {deletingId === doc.document_id ? (
                            <Loader2 className="h-4 w-4 animate-spin" />
                          ) : (
                            <Trash2 className="h-4 w-4" />
                          )}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
