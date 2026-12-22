/**
 * Shared language constants for BhashaGuard AI.
 *
 * Supported document languages: English, Hindi, Bengali, Assamese and
 * Telugu (తెలుగు). Every dropdown, badge, filter and label in the app should
 * derive from these constants so a language is never missing from one page.
 */

export const LANGUAGES = [
  { code: 'en', short: 'EN', name: 'English', native: 'English', label: 'English' },
  { code: 'hi', short: 'HI', name: 'Hindi', native: 'हिन्दी', label: 'Hindi · हिन्दी' },
  { code: 'bn', short: 'BN', name: 'Bengali', native: 'বাংলা', label: 'Bengali · বাংলা' },
  { code: 'as', short: 'AS', name: 'Assamese', native: 'অসমীয়া', label: 'Assamese · অসমীয়া' },
  { code: 'te', short: 'TE', name: 'Telugu', native: 'తెలుగు', label: 'Telugu (తెలుగు)' },
];

export const LANGUAGE_CODES = LANGUAGES.map((l) => l.code);

/** Options for language dropdowns, including auto-detection. */
export const LANGUAGE_OPTIONS = [
  { code: 'auto', short: 'AUTO', name: 'Auto-detect', native: '', label: 'Auto-detect' },
  ...LANGUAGES,
];

export const LANGUAGE_LABELS = {
  auto: 'Auto-detect',
  en: 'English',
  hi: 'Hindi · हिन्दी',
  bn: 'Bengali · বাংলা',
  as: 'Assamese · অসমীয়া',
  te: 'Telugu (తెలుగు)',
  english: 'English',
  hindi: 'Hindi · हिन्दी',
  bengali: 'Bengali · বাংলা',
  assamese: 'Assamese · অসমীয়া',
  telugu: 'Telugu (తెలుగు)',
};

const NAME_TO_CODE = {
  en: 'en',
  english: 'en',
  hi: 'hi',
  hindi: 'hi',
  bn: 'bn',
  bengali: 'bn',
  bangla: 'bn',
  as: 'as',
  assamese: 'as',
  te: 'te',
  telugu: 'te',
};

/**
 * Normalise a backend/user language value ("Telugu", "te", "TE", …) to a
 * supported code. Returns null for auto/unknown/empty values so callers can
 * count only languages that were actually detected.
 */
export function normalizeLanguageCode(value) {
  if (!value) return null;
  return NAME_TO_CODE[String(value).trim().toLowerCase()] || null;
}

export function languageLabel(code) {
  if (!code) return 'Unknown';
  return LANGUAGE_LABELS[String(code).trim().toLowerCase()] || code;
}

export function languageShort(code) {
  const normalized = normalizeLanguageCode(code);
  return LANGUAGES.find((l) => l.code === normalized)?.short || null;
}

/**
 * Client-side script detection used only as an upload *preview* — the
 * backend detection is authoritative and confirms/overrides this.
 *
 * Scripts: Latin → English, Devanagari (U+0900–U+097F) → Hindi,
 * Bengali block (U+0980–U+09FF) → Bengali, or Assamese when Assamese-only
 * letters ৰ (U+09F0) / ৱ (U+09F1) appear, Telugu (U+0C00–U+0C7F) → Telugu.
 */
export function detectLanguageFromText(text) {
  if (!text) return { code: null, counts: {}, share: 0 };
  const counts = { en: 0, hi: 0, bn: 0, as: 0, te: 0 };
  let assameseOnly = 0;
  for (const ch of String(text)) {
    const cp = ch.codePointAt(0);
    if ((cp >= 0x41 && cp <= 0x5a) || (cp >= 0x61 && cp <= 0x7a)) counts.en += 1;
    else if (cp >= 0x0900 && cp <= 0x097f) counts.hi += 1;
    else if (cp >= 0x0980 && cp <= 0x09ff) {
      counts.bn += 1;
      if (cp === 0x09f0 || cp === 0x09f1) assameseOnly += 1;
    } else if (cp >= 0x0c00 && cp <= 0x0c7f) counts.te += 1;
  }
  if (assameseOnly > 0) {
    counts.as = counts.bn;
    counts.bn = 0;
  }
  const total = Object.values(counts).reduce((sum, n) => sum + n, 0);
  if (total < 2) return { code: null, counts, share: 0 };
  const [code, best] = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
  return { code: best >= 2 ? code : null, counts, share: best / total };
}

/** Weak preview hint from a filename such as `notice_te.docx` / `notice-telugu.pdf`. */
export function languageFromFilename(filename) {
  if (!filename) return null;
  const name = String(filename);
  if (/తెలుగు/.test(name)) return 'te';
  if (/हिन्दी|हिंदी/.test(name)) return 'hi';
  if (/অসমীয়া/.test(name)) return 'as';
  if (/বাংলা/.test(name)) return 'bn';
  const tokens = name
    .replace(/\.[^.]+$/, '')
    .toLowerCase()
    .split(/[^a-z]+/)
    .filter(Boolean);
  for (const token of tokens) {
    const code = NAME_TO_CODE[token];
    // Two-letter codes only count as a suffix-style token (e.g. notice_te),
    // which the tokenisation already guarantees; names count anywhere.
    if (code && (token.length > 2 || tokens[tokens.length - 1] === token)) return code;
  }
  return null;
}

/** Extract word/document.xml text from a DOCX (zip) in the browser. */
async function extractDocxText(file) {
  const buffer = await file.arrayBuffer();
  const view = new DataView(buffer);
  const bytes = new Uint8Array(buffer);

  // Locate the End Of Central Directory record, then walk the central
  // directory to find word/document.xml (robust to data descriptors).
  let eocd = -1;
  for (let i = bytes.length - 22; i >= Math.max(0, bytes.length - 65557); i -= 1) {
    if (view.getUint32(i, true) === 0x06054b50) {
      eocd = i;
      break;
    }
  }
  if (eocd < 0) return null;
  const entryCount = view.getUint16(eocd + 10, true);
  let offset = view.getUint32(eocd + 16, true);
  const decoder = new TextDecoder('utf-8');
  for (let entry = 0; entry < entryCount; entry += 1) {
    if (view.getUint32(offset, true) !== 0x02014b50) break;
    const method = view.getUint16(offset + 10, true);
    const compressedSize = view.getUint32(offset + 20, true);
    const nameLength = view.getUint16(offset + 28, true);
    const extraLength = view.getUint16(offset + 30, true);
    const commentLength = view.getUint16(offset + 32, true);
    const localOffset = view.getUint32(offset + 42, true);
    const name = decoder.decode(bytes.subarray(offset + 46, offset + 46 + nameLength));
    if (name === 'word/document.xml') {
      const localNameLength = view.getUint16(localOffset + 26, true);
      const localExtraLength = view.getUint16(localOffset + 28, true);
      const dataStart = localOffset + 30 + localNameLength + localExtraLength;
      const compressed = bytes.subarray(dataStart, dataStart + compressedSize);
      let xml;
      if (method === 0) {
        xml = decoder.decode(compressed);
      } else if (method === 8 && typeof DecompressionStream !== 'undefined') {
        const stream = new Blob([compressed])
          .stream()
          .pipeThrough(new DecompressionStream('deflate-raw'));
        xml = await new Response(stream).text();
      } else {
        return null;
      }
      return xml
        .replace(/<[^>]+>/g, ' ')
        .replace(/&amp;/g, '&')
        .replace(/&lt;/g, '<')
        .replace(/&gt;/g, '>')
        .replace(/&quot;/g, '"')
        .replace(/&apos;/g, "'");
    }
    offset += 46 + nameLength + extraLength + commentLength;
  }
  return null;
}

/**
 * Best-effort language preview for an uploaded file, before the backend
 * confirms it. Returns { code, source } where source is 'content',
 * 'filename', or null when no preview could be determined.
 */
export async function detectFileLanguagePreview(file) {
  if (!file) return { code: null, source: null };
  const lower = file.name.toLowerCase();
  try {
    if (lower.endsWith('.txt')) {
      const text = await file.slice(0, 262144).text();
      const { code } = detectLanguageFromText(text);
      if (code) return { code, source: 'content' };
    } else if (lower.endsWith('.docx')) {
      const text = await extractDocxText(file);
      const { code } = detectLanguageFromText(text || '');
      if (code) return { code, source: 'content' };
    } else if (lower.endsWith('.pdf')) {
      // Text streams are usually compressed; only trust a non-Latin script
      // found in the raw bytes, otherwise fall back to the filename hint.
      const buffer = await file.slice(0, 1048576).arrayBuffer();
      const raw = new TextDecoder('utf-8', { fatal: false }).decode(buffer);
      const { code } = detectLanguageFromText(raw);
      if (code && code !== 'en') return { code, source: 'content' };
    }
  } catch {
    /* preview only — fall through to the filename hint */
  }
  const fromName = languageFromFilename(file.name);
  return fromName ? { code: fromName, source: 'filename' } : { code: null, source: null };
}
