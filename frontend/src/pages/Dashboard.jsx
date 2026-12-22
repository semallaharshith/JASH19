import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  FileText,
  FlaskConical,
  Files,
  CheckCircle2,
  SearchCheck,
  Languages,
  ArrowRight,
  GitCompareArrows,
} from 'lucide-react';
import api, { errorMessage } from '../services/api';
import UploadPanel from '../components/UploadPanel';
import SamplePicker from '../components/SamplePicker';
import { PageHeader, StatCard, Spinner, EmptyState, ErrorState, Chip, AiUnavailableBanner, useHealth } from '../components/ui';
import { formatDate, languageLabel, normalizeLanguageCode } from '../lib/format';

const STATUS_CHIP = {
  completed: 'border-teal-200 bg-teal-50 text-teal-700',
  processing: 'border-blue-200 bg-blue-50 text-blue-700',
  uploaded: 'border-slate-200 bg-slate-50 text-slate-600',
  failed: 'border-red-200 bg-red-50 text-red-700',
};

export function docDestination(doc) {
  if (doc.status === 'processing' || doc.status === 'uploaded') return `/processing/${doc.document_id}`;
  if (doc.mode === 'comparison') return `/comparison/${doc.document_id}`;
  return `/review/${doc.document_id}`;
}

export default function Dashboard() {
  const location = useLocation();
  const navigate = useNavigate();
  const { health } = useHealth();
  const uploadRef = useRef(null);
  const [documents, setDocuments] = useState(null);
  const [error, setError] = useState(null);
  const [samplesOpen, setSamplesOpen] = useState(false);

  const load = async () => {
    setError(null);
    try {
      const data = await api.history();
      setDocuments(data.documents || []);
    } catch (err) {
      setError(errorMessage(err, 'Could not load your documents.'));
      setDocuments([]);
    }
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (location.hash === '#upload') {
      uploadRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [location.hash]);

  const stats = useMemo(() => {
    const docs = documents || [];
    // Numeric count = languages actually detected across documents
    // (normalised codes; 'auto'/unknown never counted).
    const languages = new Set();
    docs.forEach((d) =>
      (d.languages || []).forEach((l) => {
        const code = normalizeLanguageCode(l);
        if (code) languages.add(code);
      }),
    );
    return {
      total: docs.length,
      completed: docs.filter((d) => d.status === 'completed').length,
      findings: docs.reduce((sum, d) => sum + (d.findings_count || 0), 0),
      languages: languages.size,
    };
  }, [documents]);

  const recent = (documents || []).slice(0, 6);

  return (
    <div>
      <PageHeader
        title="Dashboard"
        description="Upload a government document for multilingual proofreading, consistency checking and meaning protection."
        actions={
          <>
          <Link
            to="/comparison"
            className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 shadow-card transition hover:border-teal-500 hover:text-teal-700"
          >
            <GitCompareArrows className="h-4 w-4 text-teal-600" /> Compare Documents
          </Link>
          <button
            onClick={() => setSamplesOpen(true)}
            className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 shadow-card transition hover:border-teal-500 hover:text-teal-700"
          >
            <FlaskConical className="h-4 w-4 text-teal-600" /> Try Sample Document
          </button>
          </>
        }
      />

      {health && !health.ai_available && (
        <AiUnavailableBanner message={health.message} className="mb-6" />
      )}

      <div className="mb-6 grid grid-cols-2 gap-4 xl:grid-cols-4">
        <StatCard icon={Files} label="Documents analyzed" value={documents === null ? '…' : stats.total} sub="All uploads in this workspace" />
        <StatCard icon={CheckCircle2} label="Completed reviews" value={documents === null ? '…' : stats.completed} sub="Ready to accept / reject" accent="bg-blue-50 text-blue-600" />
        <StatCard icon={SearchCheck} label="Total findings" value={documents === null ? '…' : stats.findings} sub="Across all documents" accent="bg-violet-50 text-violet-600" />
        <StatCard icon={Languages} label="Languages seen" value={documents === null ? '…' : stats.languages} sub="EN · HI · BN · AS · TE — English · Hindi · Bengali · Assamese · Telugu (తెలుగు)" accent="bg-orange-50 text-orange-600" />
      </div>

      <div id="upload" ref={uploadRef} className="scroll-mt-24">
        <h2 className="mb-3 font-display text-lg font-bold text-navy-900">New document</h2>
        <UploadPanel />
      </div>

      <div className="mt-8">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-display text-lg font-bold text-navy-900">Recent documents</h2>
          <Link to="/history" className="inline-flex items-center gap-1 text-sm font-semibold text-teal-700 hover:underline">
            View all <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        {documents === null && <Spinner label="Loading recent documents…" />}
        {error && documents !== null && documents.length === 0 && (
          <ErrorState message={error} onRetry={load} />
        )}
        {documents !== null && !error && documents.length === 0 && (
          <EmptyState
            icon={FileText}
            title="No documents yet"
            description="Upload your first document above, or load a synthetic sample to see the full review flow."
            action={
              <button
                onClick={() => setSamplesOpen(true)}
                className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-4 py-2.5 text-sm font-semibold text-white shadow-card transition hover:bg-teal-700"
              >
                <FlaskConical className="h-4 w-4" /> Try a sample document
              </button>
            }
          />
        )}

        {recent.length > 0 && (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {recent.map((doc) => (
              <button
                key={doc.document_id}
                onClick={() => navigate(docDestination(doc))}
                className="rounded-2xl border border-line bg-white p-5 text-left shadow-card transition hover:-translate-y-0.5 hover:shadow-lift"
              >
                <div className="flex items-start justify-between gap-3">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-teal-50 text-teal-700">
                    {doc.mode === 'comparison' ? <GitCompareArrows className="h-5 w-5" /> : <FileText className="h-5 w-5" />}
                  </span>
                  <Chip className={STATUS_CHIP[doc.status] || STATUS_CHIP.uploaded}>
                    {(doc.status || 'uploaded').replace(/^\w/, (c) => c.toUpperCase())}
                  </Chip>
                </div>
                <p className="mt-3 truncate font-display text-[15px] font-semibold text-navy-900" title={(doc.filenames || []).join(', ')}>
                  {(doc.filenames || []).join('  ·  ') || 'Untitled document'}
                </p>
                <p className="mt-1 text-xs text-muted">{formatDate(doc.uploaded_at)}</p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {(doc.languages || []).filter(Boolean).map((lang) => (
                    <Chip key={lang} className="border-line bg-surface text-navy-700">{languageLabel(lang)}</Chip>
                  ))}
                  <Chip className="border-line bg-surface text-navy-700">
                    {doc.mode === 'comparison' ? 'Comparison' : 'Single'}
                  </Chip>
                  {typeof doc.findings_count === 'number' && (
                    <Chip className="border-violet-200 bg-violet-50 text-violet-700">
                      {doc.findings_count} finding{doc.findings_count === 1 ? '' : 's'}
                    </Chip>
                  )}
                </div>
              </button>
            ))}
          </div>
        )}
      </div>

      <SamplePicker open={samplesOpen} onClose={() => setSamplesOpen(false)} />
    </div>
  );
}
