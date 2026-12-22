import { useState } from 'react';
import {
  Server,
  Cpu,
  Languages,
  RefreshCw,
  ShieldCheck,
  ShieldAlert,
  Loader2,
  FlaskConical,
  Check,
} from 'lucide-react';
import api, { errorMessage } from '../services/api';
import { PageHeader, Chip, AiUnavailableBanner, DisclosureBanner, useHealth } from '../components/ui';
import { LANGUAGE_OPTIONS, verificationMeta } from '../lib/format';

function Row({ label, children }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line/70 py-3 last:border-0">
      <span className="text-sm font-medium text-muted">{label}</span>
      <span className="text-sm font-semibold text-navy-900">{children}</span>
    </div>
  );
}

export default function Settings() {
  const { health, healthError, refreshHealth } = useHealth();
  const [refreshing, setRefreshing] = useState(false);
  const [defaultLanguage, setDefaultLanguage] = useState(
    () => localStorage.getItem('bg-default-language') || 'auto',
  );
  const [saved, setSaved] = useState(false);

  const [original, setOriginal] = useState(
    'Applicants shall not be eligible if their annual income exceeds ₹2,50,000.',
  );
  const [proposed, setProposed] = useState(
    'Applicants shall be eligible if their annual income exceeds ₹25,000.',
  );
  const [testResult, setTestResult] = useState(null);
  const [testError, setTestError] = useState(null);
  const [testing, setTesting] = useState(false);

  const refresh = async () => {
    setRefreshing(true);
    await refreshHealth();
    setRefreshing(false);
  };

  const saveLanguage = (value) => {
    setDefaultLanguage(value);
    localStorage.setItem('bg-default-language', value);
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  };

  const runTest = async () => {
    setTesting(true);
    setTestError(null);
    setTestResult(null);
    try {
      setTestResult(await api.testUnsafe(original.trim(), proposed.trim()));
    } catch (err) {
      setTestError(errorMessage(err, 'The verification test failed.'));
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Settings"
        description="Backend status, AI availability and your default document language. API keys are configured on the backend only — never in this frontend."
      />

      {health && !health.ai_available && <AiUnavailableBanner message={health.message} className="mb-5" />}

      <section className="rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6">
        <div className="mb-2 flex items-center justify-between gap-3">
          <h2 className="flex items-center gap-2 font-display text-lg font-bold text-navy-900">
            <Server className="h-5 w-5 text-teal-700" /> Backend &amp; AI status
          </h2>
          <button
            onClick={refresh}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-semibold text-navy-700 transition hover:border-teal-500 hover:text-teal-700 disabled:opacity-60"
          >
            {refreshing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            Refresh
          </button>
        </div>

        {healthError && !health && (
          <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800">
            Backend unreachable. Start the backend on port 8000, then refresh.
          </p>
        )}
        {!health && !healthError && (
          <p className="flex items-center gap-2 py-4 text-sm text-muted">
            <Loader2 className="h-4 w-4 animate-spin" /> Checking backend health…
          </p>
        )}
        {health && (
          <div>
            <Row label="Backend status">
              <Chip className={health.status === 'ok' ? 'border-teal-200 bg-teal-50 text-teal-700' : 'border-amber-200 bg-amber-50 text-amber-800'}>
                {health.status || 'unknown'}
              </Chip>
            </Row>
            <Row label="AI analysis">
              <Chip className={health.ai_available ? 'border-teal-200 bg-teal-50 text-teal-700' : 'border-amber-300 bg-amber-50 text-amber-800'}>
                {health.ai_available ? 'Available' : 'Unavailable — deterministic checks only'}
              </Chip>
            </Row>
            <Row label="AI provider configured">
              {health.groq_configured ? 'Yes (Groq)' : 'No — set GROQ_API_KEY on the backend'}
            </Row>
            <Row label="Model">
              <span className="inline-flex items-center gap-1.5">
                <Cpu className="h-4 w-4 text-muted" /> {health.groq_model || '—'}
              </span>
            </Row>
            {health.message && <Row label="Backend message">{health.message}</Row>}
          </div>
        )}
      </section>

      <section className="mt-5 rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6">
        <h2 className="flex items-center gap-2 font-display text-lg font-bold text-navy-900">
          <Languages className="h-5 w-5 text-teal-700" /> Default document language
        </h2>
        <p className="mb-4 mt-1 text-sm leading-relaxed text-muted">
          Pre-selected on the upload form and when loading sample documents. Supported:
          English, Hindi, Bengali, Assamese and Telugu (తెలుగు). Auto-detect is recommended for
          mixed-language documents.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={defaultLanguage}
            onChange={(e) => saveLanguage(e.target.value)}
            className="rounded-xl border border-line bg-white px-3 py-2.5 text-sm font-medium text-navy-900 outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-100"
          >
            {LANGUAGE_OPTIONS.map((option) => (
              <option key={option.code} value={option.code}>{option.label}</option>
            ))}
          </select>
          {saved && (
            <span className="inline-flex items-center gap-1 text-sm font-semibold text-teal-700">
              <Check className="h-4 w-4" /> Saved
            </span>
          )}
        </div>
      </section>

      <section className="mt-5 rounded-3xl border border-line bg-white p-5 shadow-card sm:p-6">
        <h2 className="flex items-center gap-2 font-display text-lg font-bold text-navy-900">
          <FlaskConical className="h-5 w-5 text-teal-700" /> Test meaning protection
        </h2>
        <p className="mb-4 mt-1 text-sm leading-relaxed text-muted">
          Try the real verification logic: propose a “correction” and see whether BhashaGuard
          approves it or blocks it for changing protected information. Deterministic checks always
          run; AI verification is added when available.
        </p>
        <div className="space-y-3">
          <label className="block">
            <span className="mb-1.5 block text-[13px] font-semibold text-navy-700">Original sentence</span>
            <textarea
              value={original}
              onChange={(e) => setOriginal(e.target.value)}
              rows={2}
              className="w-full resize-y rounded-xl border border-line bg-surface px-3.5 py-2.5 text-sm leading-relaxed outline-none focus:border-teal-500 focus:bg-white"
            />
          </label>
          <label className="block">
            <span className="mb-1.5 block text-[13px] font-semibold text-navy-700">Proposed correction</span>
            <textarea
              value={proposed}
              onChange={(e) => setProposed(e.target.value)}
              rows={2}
              className="w-full resize-y rounded-xl border border-line bg-surface px-3.5 py-2.5 text-sm leading-relaxed outline-none focus:border-teal-500 focus:bg-white"
            />
          </label>
          <button
            onClick={runTest}
            disabled={testing || !original.trim() || !proposed.trim()}
            className="inline-flex items-center gap-2 rounded-xl bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-navy-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            {testing ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}
            Run verification test
          </button>

          {testError && (
            <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800" role="alert">
              {testError}
            </p>
          )}
          {testResult && (
            <div
              className={`rounded-2xl border p-4 ${
                testResult.decision === 'APPROVED'
                  ? 'border-teal-200 bg-teal-50/60'
                  : 'border-red-200 bg-red-50/60'
              }`}
            >
              <div className="flex flex-wrap items-center gap-1.5">
                <Chip className={verificationMeta(testResult.decision).chip}>
                  {testResult.decision === 'APPROVED' ? <ShieldCheck className="h-3 w-3" /> : <ShieldAlert className="h-3 w-3" />}
                  {verificationMeta(testResult.decision).label}
                </Chip>
                {(testResult.protected_information || []).map((info) => (
                  <Chip key={info} className="border-red-300 bg-white text-red-800">Protected: {info}</Chip>
                ))}
                <Chip className="border-line bg-white text-navy-700">
                  AI {testResult.ai_available ? 'used' : 'not available — deterministic only'}
                </Chip>
              </div>
              {testResult.reason && (
                <p className="mt-2.5 text-sm leading-relaxed text-navy-800">{testResult.reason}</p>
              )}
            </div>
          )}
        </div>
      </section>

      <DisclosureBanner className="mt-5" />
    </div>
  );
}
