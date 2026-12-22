import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { X, FileText, Download, Play, Loader2, GitCompareArrows, FileSearch } from 'lucide-react';
import api, { errorMessage } from '../services/api';
import { EmptyState, ErrorState, Spinner, Chip } from './ui';
import { languageLabel, normalizeLanguageCode, languageFromFilename } from '../lib/format';

/**
 * Sample picker modal. "Load & analyze" downloads the sample file(s) through
 * the API, then uploads them through the normal upload endpoint and starts
 * analysis — the exact same flow as a user upload. No mock data.
 */
export default function SamplePicker({ open, onClose }) {
  const navigate = useNavigate();
  const [samples, setSamples] = useState(null);
  const [error, setError] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [busyStage, setBusyStage] = useState('');

  const load = async () => {
    setError(null);
    setSamples(null);
    try {
      const data = await api.samples();
      setSamples(data.samples || []);
    } catch (err) {
      setError(errorMessage(err, 'Could not load sample documents.'));
    }
  };

  useEffect(() => {
    if (open) load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const loadAndAnalyze = async (sample) => {
    setBusyId(sample.id);
    setError(null);
    try {
      setBusyStage('Downloading sample…');
      const files = [];
      for (const filename of sample.files || []) {
        files.push(await api.downloadSampleFile(sample.id, filename));
      }
      if (!files.length) throw new Error('This sample has no files.');
      const mode = files.length > 1 ? 'comparison' : 'single';
      const language = localStorage.getItem('bg-default-language') || 'auto';
      setBusyStage('Uploading…');
      const uploaded =
        mode === 'comparison'
          ? await api.uploadComparison(
              files,
              files.map(
                (file, i) =>
                  normalizeLanguageCode((sample.languages || [])[i]) ||
                  languageFromFilename(file.name) ||
                  'auto',
              ),
              -1,
            )
          : await api.uploadFiles(files, mode, language);
      setBusyStage('Starting analysis…');
      if (mode === 'comparison') {
        await api.compare(uploaded.document_id).catch(() => api.analyze(uploaded.document_id));
      } else {
        await api.analyze(uploaded.document_id);
      }
      onClose();
      navigate(`/processing/${uploaded.document_id}`);
    } catch (err) {
      setError(errorMessage(err, 'Could not load this sample.'));
    } finally {
      setBusyId(null);
      setBusyStage('');
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 flex items-end justify-center bg-navy-900/50 p-0 backdrop-blur-sm sm:items-center sm:p-6"
          onClick={onClose}
          role="dialog"
          aria-modal="true"
          aria-label="Try a sample document"
        >
          <motion.div
            initial={{ opacity: 0, y: 24, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 24, scale: 0.98 }}
            transition={{ duration: 0.22 }}
            className="slim-scroll max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-t-3xl bg-white p-6 shadow-lift sm:rounded-3xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-1 flex items-start justify-between gap-4">
              <div>
                <h2 className="font-display text-xl font-bold text-navy-900">Try a sample document</h2>
                <p className="mt-1 text-sm text-muted">
                  Samples are synthetic government-style documents in English, Hindi, Bengali,
                  Assamese and Telugu (తెలుగు). Loading one runs the real upload and analysis
                  pipeline.
                </p>
              </div>
              <button
                onClick={onClose}
                className="rounded-lg p-1.5 text-muted transition hover:bg-slate-100 hover:text-navy-900"
                aria-label="Close"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {error && (
              <div className="mt-4">
                <ErrorState message={error} onRetry={samples === null ? load : undefined} />
              </div>
            )}

            {!error && samples === null && <Spinner label="Loading samples…" />}

            {!error && samples !== null && samples.length === 0 && (
              <div className="mt-4">
                <EmptyState
                  icon={FileSearch}
                  title="No samples available"
                  description="The backend returned no sample documents. You can upload your own document instead."
                />
              </div>
            )}

            <div className="mt-5 space-y-3">
              {(samples || []).map((sample) => {
                const files = sample.files || [];
                const busy = busyId === sample.id;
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
                        <div className="mt-2 flex flex-wrap items-center gap-1.5">
                          <Chip
                            className={
                              files.length > 1
                                ? 'border-violet-200 bg-violet-50 text-violet-700'
                                : 'border-teal-200 bg-teal-50 text-teal-700'
                            }
                          >
                            {files.length > 1 ? (
                              <>
                                <GitCompareArrows className="h-3 w-3" /> Comparison · {files.length} files
                              </>
                            ) : (
                              <>
                                <FileText className="h-3 w-3" /> Single document
                              </>
                            )}
                          </Chip>
                          {files.map((filename, fileIndex) => {
                            const sampleLanguage =
                              normalizeLanguageCode((sample.languages || [])[fileIndex]) ||
                              languageFromFilename(filename);
                            return sampleLanguage ? (
                              <Chip key={`lang-${filename}`} className="border-teal-200 bg-teal-50 text-teal-700">
                                {languageLabel(sampleLanguage)}
                              </Chip>
                            ) : null;
                          })}
                          {files.map((filename) => (
                            <a
                              key={filename}
                              href={api.sampleDownloadUrl(sample.id, filename)}
                              download
                              className="inline-flex items-center gap-1 rounded-full border border-line bg-white px-2 py-0.5 text-[11px] font-medium text-navy-700 transition hover:border-teal-500 hover:text-teal-700"
                              title={`Download ${filename}`}
                            >
                              <Download className="h-3 w-3" /> {filename}
                            </a>
                          ))}
                        </div>
                      </div>
                      <button
                        onClick={() => loadAndAnalyze(sample)}
                        disabled={busyId !== null}
                        className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-teal-600 px-4 py-2.5 text-sm font-semibold text-white shadow-card transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                        {busy ? busyStage || 'Working…' : 'Load & analyze'}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
