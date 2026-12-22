// Language constants live in ./languages (English, Hindi, Bengali, Assamese,
// Telugu (తెలుగు)) and are re-exported here for existing imports.
export {
  LANGUAGES,
  LANGUAGE_CODES,
  LANGUAGE_OPTIONS,
  LANGUAGE_LABELS,
  languageLabel,
  languageShort,
  normalizeLanguageCode,
  detectLanguageFromText,
  detectFileLanguagePreview,
  languageFromFilename,
} from './languages';

export const CATEGORY_META = {
  spelling: { label: 'Spelling', hl: 'hl-spelling', chip: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  grammar: { label: 'Grammar', hl: 'hl-grammar', chip: 'bg-blue-50 text-blue-700 border-blue-200', dot: 'bg-blue-500' },
  punctuation: { label: 'Punctuation', hl: 'hl-grammar', chip: 'bg-blue-50 text-blue-700 border-blue-200', dot: 'bg-blue-500' },
  sentence_structure: { label: 'Sentence structure', hl: 'hl-grammar', chip: 'bg-blue-50 text-blue-700 border-blue-200', dot: 'bg-blue-500' },
  repeated_word: { label: 'Repeated word', hl: 'hl-grammar', chip: 'bg-blue-50 text-blue-700 border-blue-200', dot: 'bg-blue-500' },
  formatting: { label: 'Formatting', hl: 'hl-formatting', chip: 'bg-orange-50 text-orange-700 border-orange-200', dot: 'bg-orange-500' },
  numerical_consistency: { label: 'Numerical consistency', hl: 'hl-cross', chip: 'bg-violet-50 text-violet-700 border-violet-200', dot: 'bg-violet-500' },
  cross_language: { label: 'Cross-language', hl: 'hl-cross', chip: 'bg-violet-50 text-violet-700 border-violet-200', dot: 'bg-violet-500' },
  meaning_risk: { label: 'Meaning risk', hl: 'hl-meaning', chip: 'bg-red-100 text-red-900 border-red-300', dot: 'bg-red-800' },
};

export function categoryMeta(errorType) {
  return (
    CATEGORY_META[errorType] || {
      label: (errorType || 'Finding').replace(/_/g, ' '),
      hl: 'hl-grammar',
      chip: 'bg-slate-50 text-slate-700 border-slate-200',
      dot: 'bg-slate-400',
    }
  );
}

export const SEVERITY_META = {
  low: { label: 'Low', chip: 'bg-slate-50 text-slate-600 border-slate-200' },
  medium: { label: 'Medium', chip: 'bg-amber-50 text-amber-700 border-amber-200' },
  high: { label: 'High', chip: 'bg-orange-50 text-orange-700 border-orange-300' },
  critical: { label: 'Critical', chip: 'bg-red-600 text-white border-red-600' },
};

export function severityMeta(severity) {
  return SEVERITY_META[severity] || SEVERITY_META.low;
}

export const VERIFICATION_META = {
  APPROVED: { label: 'Approved — verified safe', chip: 'bg-teal-50 text-teal-700 border-teal-200' },
  REJECTED: { label: 'Rejected — blocked by Meaning Protection', chip: 'bg-red-50 text-red-800 border-red-300' },
  HUMAN_REVIEW_REQUIRED: { label: 'Human review required', chip: 'bg-amber-50 text-amber-800 border-amber-300' },
  NOT_VERIFIED: { label: 'Not verified', chip: 'bg-slate-50 text-slate-600 border-slate-200' },
};

export function verificationMeta(status) {
  return VERIFICATION_META[status] || VERIFICATION_META.NOT_VERIFIED;
}

export function formatMs(ms) {
  if (ms == null || Number.isNaN(ms)) return '—';
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}

export function formatBytes(bytes) {
  if (bytes == null) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatDate(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export const DISCREPANCY_LABELS = {
  amount: 'Amount mismatch',
  date: 'Date mismatch',
  percentage: 'Percentage mismatch',
  age_limit: 'Age limit mismatch',
  identifier: 'Identifier mismatch',
  missing_information: 'Missing information',
  missing_section: 'Missing section',
  missing_value: 'Missing value',
  additional_information: 'Additional information',
  additional_section: 'Additional section',
  contradiction: 'Contradiction',
  negation: 'Negation mismatch',
  eligibility: 'Eligibility mismatch',
  number: 'Number mismatch',
  quantity: 'Quantity mismatch',
  duration: 'Duration mismatch',
  deadline: 'Deadline mismatch',
  name: 'Name mismatch',
  place: 'Place mismatch',
  section_mismatch: 'Section mismatch',
  value_mismatch: 'Value mismatch',
  text_mismatch: 'Text mismatch',
};

export function discrepancyLabel(kind) {
  return DISCREPANCY_LABELS[kind] || (kind || 'Discrepancy').replace(/_/g, ' ');
}

/**
 * Human label for a finding's source_location
 * {kind, paragraph_id, table_index, row_index, cell_index,
 *  cell_paragraph_index, page_number, label}.
 * Prefers the backend-provided label; falls back to constructing one.
 */
export function sourceLocationLabel(finding) {
  const loc = finding?.source_location;
  if (loc?.label) return loc.label;
  if (!loc) {
    return finding?.paragraph_id != null ? `Paragraph ID ${finding.paragraph_id}` : null;
  }
  const parts = [];
  if (loc.page_number != null) parts.push(`Page ${loc.page_number}`);
  const kind = String(loc.kind || '').toLowerCase();
  if (kind.includes('table') || loc.table_index != null) {
    if (loc.table_index != null) parts.push(`Table ${loc.table_index + 1}`);
    if (loc.row_index != null) parts.push(`Row ${loc.row_index + 1}`);
    if (loc.cell_index != null) parts.push(`Cell ${loc.cell_index + 1}`);
    if (loc.cell_paragraph_index != null)
      parts.push(`Cell paragraph ${loc.cell_paragraph_index + 1}`);
  } else if (loc.paragraph_id != null) {
    parts.push(`Paragraph ID ${loc.paragraph_id}`);
  } else if (kind) {
    parts.push(kind.replace(/_/g, ' '));
  }
  return parts.length ? parts.join(' · ') : null;
}
