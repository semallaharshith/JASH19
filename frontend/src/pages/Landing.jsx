import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Upload,
  FlaskConical,
  ArrowRight,
  SpellCheck,
  GitCompareArrows,
  ShieldCheck,
  Check,
  X,
  Languages,
  FileSearch,
  BadgeCheck,
  Lock,
  Eye,
} from 'lucide-react';
import { Logo, DisclosureBanner, HealthBadge, Chip } from '../components/ui';
import SamplePicker from '../components/SamplePicker';
import { categoryMeta, severityMeta, verificationMeta, LANGUAGES as LIB_LANGUAGES } from '../lib/format';

const fadeUp = {
  initial: { opacity: 0, y: 16 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, margin: '-60px' },
  transition: { duration: 0.45 },
};

/* Illustrative preview data — clearly labelled as a preview in the UI.
   Real analysis happens only after uploading a document or loading a sample. */
const PREVIEW_FINDINGS = [
  {
    id: 'p1',
    original: 'recieve',
    suggested: 'receive',
    type: 'spelling',
    severity: 'medium',
    verification: 'APPROVED',
    explanation: 'Common transposition error: “i” before “e” except after “c”.',
  },
  {
    id: 'p2',
    original: '₹50,000',
    suggested: '₹5,000 — do not apply automatically',
    type: 'cross_language',
    severity: 'critical',
    verification: 'HUMAN_REVIEW_REQUIRED',
    explanation:
      'The Hindi version of this notice states ₹5,000 while the English version states ₹50,000. A human must confirm which amount is correct.',
  },
  {
    id: 'p3',
    original: 'the the',
    suggested: 'the',
    type: 'repeated_word',
    severity: 'low',
    verification: 'APPROVED',
    explanation: 'The word “the” is repeated.',
  },
  {
    id: 'p4',
    original: 'shall not be eligble',
    suggested: 'shall not be eligible',
    type: 'spelling',
    severity: 'high',
    verification: 'APPROVED',
    explanation:
      'Spelling corrected only. The negation “shall not” is protected information and is never removed by a correction.',
  },
];

function PreviewDoc() {
  const [selectedId, setSelectedId] = useState('p2');
  const [decisions, setDecisions] = useState({});
  const selected = PREVIEW_FINDINGS.find((f) => f.id === selectedId);

  const hl = (id) => {
    const finding = PREVIEW_FINDINGS.find((f) => f.id === id);
    const decision = decisions[id];
    const base = decision === 'accepted' ? 'hl-accepted' : decision === 'rejected' ? 'hl-rejected' : categoryMeta(finding.type).hl;
    return `hl ${base} ${selectedId === id ? 'hl-selected' : ''}`;
  };

  const decide = (id, decision) =>
    setDecisions((prev) => ({ ...prev, [id]: prev[id] === decision ? undefined : decision }));

  return (
    <div className="overflow-hidden rounded-3xl border border-line bg-white shadow-lift">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-surface px-5 py-3">
        <div className="flex items-center gap-2">
          <span className="flex gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-red-300" />
            <span className="h-2.5 w-2.5 rounded-full bg-amber-300" />
            <span className="h-2.5 w-2.5 rounded-full bg-teal-400" />
          </span>
          <span className="ml-2 text-sm font-medium text-navy-700">scholarship_notice_en.docx</span>
        </div>
        <Chip className="border-amber-300 bg-amber-50 text-amber-800">
          <Eye className="h-3 w-3" /> Interactive preview — illustrative example
        </Chip>
      </div>

      <div className="grid md:grid-cols-[1.25fr_1fr]">
        <div className="px-6 py-5 text-[15px] leading-[1.85] text-navy-800">
          <p className="mb-3 font-display text-base font-bold text-navy-900">
            Notice: Merit Scholarship Scheme 2026–27
          </p>
          <p>
            Eligible students will{' '}
            <span className={hl('p1')} onClick={() => setSelectedId('p1')}>recieve</span> a one-time
            assistance of{' '}
            <span className={hl('p2')} onClick={() => setSelectedId('p2')}>₹50,000</span> under the
            scheme. Applications must be submitted to the district office before the last date
            mentioned in{' '}
            <span className={hl('p3')} onClick={() => setSelectedId('p3')}>the the</span> official
            notification. Applicants who have already received this benefit{' '}
            <span className={hl('p4')} onClick={() => setSelectedId('p4')}>shall not be eligble</span>{' '}
            to apply again.
          </p>
          <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-muted">
            <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-red-500" /> Spelling</span>
            <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-blue-500" /> Grammar</span>
            <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-orange-500" /> Formatting</span>
            <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-violet-500" /> Cross-language</span>
            <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-red-800" /> Meaning risk</span>
          </div>
        </div>

        <div className="border-t border-line bg-surface/70 px-5 py-5 md:border-l md:border-t-0">
          {selected && (
            <motion.div key={selected.id} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
              <div className="flex flex-wrap gap-1.5">
                <Chip className={categoryMeta(selected.type).chip}>{categoryMeta(selected.type).label}</Chip>
                <Chip className={severityMeta(selected.severity).chip}>{severityMeta(selected.severity).label} severity</Chip>
                <Chip className={verificationMeta(selected.verification).chip}>
                  {verificationMeta(selected.verification).label}
                </Chip>
              </div>
              <p className="mt-3.5 text-sm">
                <span className="rounded bg-red-50 px-1.5 py-0.5 font-medium text-red-800 line-through decoration-red-300">
                  {selected.original}
                </span>
                <ArrowRight className="mx-1.5 inline h-3.5 w-3.5 text-muted" />
                <span className="rounded bg-teal-50 px-1.5 py-0.5 font-semibold text-teal-800">{selected.suggested}</span>
              </p>
              <p className="mt-2.5 text-sm leading-relaxed text-muted">{selected.explanation}</p>
              <div className="mt-4 flex gap-2">
                <button
                  onClick={() => decide(selected.id, 'accepted')}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-semibold transition ${
                    decisions[selected.id] === 'accepted'
                      ? 'bg-teal-600 text-white'
                      : 'border border-teal-600 text-teal-700 hover:bg-teal-50'
                  }`}
                >
                  <Check className="h-4 w-4" /> Accept
                </button>
                <button
                  onClick={() => decide(selected.id, 'rejected')}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-semibold transition ${
                    decisions[selected.id] === 'rejected'
                      ? 'bg-navy-900 text-white'
                      : 'border border-line bg-white text-navy-700 hover:bg-slate-50'
                  }`}
                >
                  <X className="h-4 w-4" /> Reject
                </button>
              </div>
              <p className="mt-3 text-xs text-muted">
                Click any highlight to inspect it. This preview is illustrative — upload a document
                or load a sample for real analysis.
              </p>
            </motion.div>
          )}
        </div>
      </div>
    </div>
  );
}

const AGENTS = [
  {
    icon: SpellCheck,
    name: 'Proofreading Agent',
    role: 'Finds the errors',
    description:
      'Checks spelling, grammar, punctuation and sentence structure in each language, and proposes a correction with an explanation for every finding.',
    accent: 'bg-blue-50 text-blue-600',
  },
  {
    icon: GitCompareArrows,
    name: 'Consistency Agent',
    role: 'Compares the versions',
    description:
      'Aligns up to five versions — English, Hindi, Bengali, Assamese and Telugu (తెలుగు) — and flags mismatched amounts, dates, percentages, age limits and identifiers.',
    accent: 'bg-violet-50 text-violet-600',
  },
  {
    icon: ShieldCheck,
    name: 'Verification Agent',
    role: 'Protects the meaning',
    description:
      'Re-examines every proposed correction. If it would change an amount, a date, a negation or eligibility, the correction is blocked and sent to a human.',
    accent: 'bg-teal-50 text-teal-700',
  },
];

const LANGUAGE_SAMPLES = {
  en: 'Applications are invited…',
  hi: 'आवेदन आमंत्रित किए जाते हैं…',
  bn: 'আবেদন আহ্বান করা হচ্ছে…',
  as: 'আবেদন আহ্বান কৰা হৈছে…',
  te: 'దరఖాస్తులు ఆహ్వానించబడుతున్నాయి…',
};

// Derived from the shared lib constants so EN/HI/BN/AS/TE never drift.
const LANGUAGES = LIB_LANGUAGES.map((language) => ({
  code: language.short,
  name: language.name,
  native: language.native,
  sample: LANGUAGE_SAMPLES[language.code] || '',
}));

const STEPS = [
  {
    icon: Upload,
    title: 'Upload or paste',
    text: 'Add a DOCX, text-based PDF (scanned PDFs are not supported — no OCR) or TXT document — or 2 to 5 language versions for comparison. Language is auto-detected, including Telugu (తెలుగు).',
  },
  {
    icon: FileSearch,
    title: 'Three agents review',
    text: 'Proofreading, consistency and verification agents run in sequence. You watch each step live — no fake progress bars.',
  },
  {
    icon: BadgeCheck,
    title: 'You decide, then export',
    text: 'Accept or reject every suggestion. Unsafe corrections stay blocked. Export the corrected DOCX and reports.',
  },
];

export default function Landing() {
  const navigate = useNavigate();
  const [samplesOpen, setSamplesOpen] = useState(false);
  const year = useMemo(() => new Date().getFullYear(), []);

  return (
    <div className="min-h-screen bg-surface">
      {/* Nav */}
      <header className="sticky top-0 z-40 border-b border-line bg-white/85 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
          <Logo />
          <nav className="hidden items-center gap-7 text-sm font-medium text-navy-700 md:flex">
            <a href="#features" className="transition hover:text-teal-700">Features</a>
            <a href="#how-it-works" className="transition hover:text-teal-700">How it works</a>
            <a href="#languages" className="transition hover:text-teal-700">Languages</a>
          </nav>
          <div className="flex items-center gap-3">
            <span className="hidden lg:inline-flex"><HealthBadge /></span>
            <button
              onClick={() => navigate('/dashboard')}
              className="inline-flex items-center gap-1.5 rounded-xl bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white shadow-card transition hover:bg-navy-700"
            >
              Get Started <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_60%_50%_at_50%_-10%,rgba(20,184,166,0.16),transparent)]"
        />
        <div className="relative mx-auto max-w-7xl px-4 pb-14 pt-14 sm:px-6 lg:pt-20">
          <motion.div initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }} className="mx-auto max-w-3xl text-center">
            <Chip className="border-teal-200 bg-teal-50 text-teal-700">
              <Languages className="h-3.5 w-3.5" /> English · हिन्दी · বাংলা · অসমীয়া · తెలుగు
            </Chip>
            <h1 className="mt-5 font-display text-4xl font-extrabold leading-[1.12] tracking-tight text-navy-900 sm:text-5xl lg:text-6xl">
              Every word matters in{' '}
              <span className="bg-gradient-to-r from-teal-600 to-teal-500 bg-clip-text text-transparent">
                government documents.
              </span>
            </h1>
            <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-muted sm:text-lg">
              BhashaGuard AI proofreads official documents across languages, catches mismatched
              amounts and dates between versions, and blocks any “correction” that would change
              the meaning — so a typo fix never becomes a policy change.
            </p>
            <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
              <button
                onClick={() => navigate('/dashboard#upload')}
                className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-6 py-3.5 font-display text-[15px] font-bold text-white shadow-lift transition hover:bg-teal-700"
              >
                <Upload className="h-5 w-5" /> Upload Document
              </button>
              <button
                onClick={() => setSamplesOpen(true)}
                className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-6 py-3.5 font-display text-[15px] font-bold text-navy-900 shadow-card transition hover:border-teal-500 hover:text-teal-700"
              >
                <FlaskConical className="h-5 w-5 text-teal-600" /> Try Sample Document
              </button>
              <button
                onClick={() => navigate('/comparison')}
                className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-6 py-3.5 font-display text-[15px] font-bold text-navy-900 shadow-card transition hover:border-teal-500 hover:text-teal-700"
              >
                <GitCompareArrows className="h-5 w-5 text-teal-600" /> Compare Documents
              </button>
            </div>
            <p className="mt-4 flex items-center justify-center gap-1.5 text-xs text-muted">
              <Lock className="h-3.5 w-3.5" /> Corrections are suggestions only — a human reviewer
              always makes the final decision.
            </p>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 28 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, delay: 0.15 }}
            className="mx-auto mt-12 max-w-5xl"
          >
            <PreviewDoc />
          </motion.div>

          <DisclosureBanner className="mx-auto mt-8 max-w-5xl" />
        </div>
      </section>

      {/* Agents / Features */}
      <section id="features" className="border-t border-line bg-white">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:py-20">
          <motion.div {...fadeUp} className="mx-auto max-w-2xl text-center">
            <h2 className="font-display text-3xl font-bold tracking-tight text-navy-900">
              Three agents. One safe correction.
            </h2>
            <p className="mt-3 leading-relaxed text-muted">
              Most proofreaders only fix typos. BhashaGuard also checks that every language
              version says the same thing — and that no fix quietly changes what the document means.
            </p>
          </motion.div>
          <div className="mt-10 grid gap-5 md:grid-cols-3">
            {AGENTS.map((agent, i) => {
              const Icon = agent.icon;
              return (
                <motion.article
                  key={agent.name}
                  {...fadeUp}
                  transition={{ duration: 0.45, delay: i * 0.08 }}
                  className="rounded-3xl border border-line bg-surface p-6 shadow-card transition hover:shadow-lift"
                >
                  <span className={`flex h-12 w-12 items-center justify-center rounded-2xl ${agent.accent}`}>
                    <Icon className="h-6 w-6" />
                  </span>
                  <p className="mt-4 text-xs font-bold uppercase tracking-wider text-teal-600">{agent.role}</p>
                  <h3 className="mt-1 font-display text-lg font-bold text-navy-900">{agent.name}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted">{agent.description}</p>
                </motion.article>
              );
            })}
          </div>
        </div>
      </section>

      {/* How it works */}
      <section id="how-it-works" className="border-t border-line">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:py-20">
          <motion.div {...fadeUp} className="mx-auto max-w-2xl text-center">
            <h2 className="font-display text-3xl font-bold tracking-tight text-navy-900">How it works</h2>
            <p className="mt-3 leading-relaxed text-muted">
              From upload to a corrected, exportable document in three steps.
            </p>
          </motion.div>
          <div className="relative mt-10 grid gap-5 md:grid-cols-3">
            {STEPS.map((step, i) => {
              const Icon = step.icon;
              return (
                <motion.div
                  key={step.title}
                  {...fadeUp}
                  transition={{ duration: 0.45, delay: i * 0.08 }}
                  className="relative rounded-3xl border border-line bg-white p-6 shadow-card"
                >
                  <span className="absolute right-5 top-5 font-display text-4xl font-extrabold text-teal-100">
                    {i + 1}
                  </span>
                  <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-navy-900 text-white">
                    <Icon className="h-5 w-5" />
                  </span>
                  <h3 className="mt-4 font-display text-base font-bold text-navy-900">{step.title}</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-muted">{step.text}</p>
                </motion.div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Languages */}
      <section id="languages" className="border-t border-line bg-navy-900">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:py-20">
          <motion.div {...fadeUp} className="mx-auto max-w-2xl text-center">
            <h2 className="font-display text-3xl font-bold tracking-tight text-white">
              Built for India’s official languages
            </h2>
            <p className="mt-3 leading-relaxed text-slate-300">
              Proofread a single document, or compare 2 to 5 language versions side by side —
              English, Hindi, Bengali, Assamese and Telugu (తెలుగు) — to catch the ₹5,000 vs
              ₹50,000 mistakes before publication.
            </p>
          </motion.div>
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
            {LANGUAGES.map((lang, i) => (
              <motion.div
                key={lang.code}
                {...fadeUp}
                transition={{ duration: 0.45, delay: i * 0.07 }}
                className="rounded-3xl border border-white/10 bg-white/5 p-6 backdrop-blur transition hover:bg-white/10"
              >
                <span className="inline-flex rounded-lg bg-teal-500/15 px-2 py-1 text-xs font-bold tracking-wider text-teal-400">
                  {lang.code}
                </span>
                <h3 className="mt-3 font-display text-xl font-bold text-white">
                  {lang.name} <span className="text-slate-300">· {lang.native}</span>
                </h3>
                <p className="mt-2 text-sm text-slate-400">{lang.sample}</p>
              </motion.div>
            ))}
          </div>
          <motion.div {...fadeUp} className="mt-12 text-center">
            <button
              onClick={() => navigate('/dashboard#upload')}
              className="inline-flex items-center gap-2 rounded-xl bg-teal-500 px-6 py-3.5 font-display text-[15px] font-bold text-white shadow-lift transition hover:bg-teal-600"
            >
              Start reviewing <ArrowRight className="h-5 w-5" />
            </button>
          </motion.div>
        </div>
      </section>

      <footer className="border-t border-line bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-6 text-sm text-muted sm:px-6">
          <Logo compact={false} />
          <p>© {year} BhashaGuard AI · Synthetic demo documents only — see the privacy note above.</p>
          <Link to="/dashboard" className="font-semibold text-teal-700 hover:underline">
            Open dashboard
          </Link>
        </div>
      </footer>

      <SamplePicker open={samplesOpen} onClose={() => setSamplesOpen(false)} />
    </div>
  );
}
