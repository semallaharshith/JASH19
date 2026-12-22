import axios from 'axios';

// All requests go through the Vite dev proxy: /api -> http://localhost:8000
const client = axios.create({ baseURL: '/api', timeout: 120000 });

/** Extract a human-readable message from an API error ({detail: str}). */
export function errorMessage(err, fallback = 'Something went wrong. Please try again.') {
  const detail = err?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail.map((d) => d?.msg || JSON.stringify(d)).join('; ');
  }
  if (err?.code === 'ECONNABORTED') return 'The request timed out. The backend may still be working.';
  if (!err?.response) return 'Cannot reach the BhashaGuard backend. Is it running on port 8000?';
  return fallback;
}

/** HTTP status of an API error, or null when the request never reached the backend. */
export function errorStatus(err) {
  return err?.response?.status ?? null;
}

export const api = {
  health: () => client.get('/health').then((r) => r.data),

  uploadFiles: (files, mode, language) => {
    const form = new FormData();
    files.forEach((f) => form.append('files', f));
    form.append('mode', mode);
    form.append('language', language);
    return client
      .post('/documents/upload', form, { headers: { 'Content-Type': 'multipart/form-data' } })
      .then((r) => r.data);
  },

  /**
   * Document Comparison upload: 2–5 files with a per-file language array
   * (parallel to `files`; auto/en/hi/bn/as/te) and an optional authoritative
   * reference index (-1 = none). The reference is only an alignment anchor —
   * it is not assumed to be correct.
   */
  uploadComparison: (files, languages, referenceIndex = -1) => {
    const form = new FormData();
    files.forEach((f) => form.append('files', f));
    form.append('mode', 'comparison');
    form.append('languages', JSON.stringify(languages));
    form.append('reference_index', String(referenceIndex ?? -1));
    return client
      .post('/documents/upload', form, { headers: { 'Content-Type': 'multipart/form-data' } })
      .then((r) => r.data);
  },

  uploadText: ({ text, filename, mode, language }) =>
    client.post('/documents/upload-text', { text, filename, mode, language }).then((r) => r.data),

  analyze: (documentId) =>
    client.post('/documents/analyze', { document_id: documentId }).then((r) => r.data),

  compare: (documentId) =>
    client.post('/documents/compare', { document_id: documentId }).then((r) => r.data),

  status: (documentId) => client.get(`/documents/${documentId}/status`).then((r) => r.data),

  results: (documentId) => client.get(`/documents/${documentId}/results`).then((r) => r.data),

  accept: (documentId, errorIds) =>
    client
      .post(`/documents/${documentId}/accept`, { error_ids: errorIds })
      .then((r) => r.data),

  reject: (documentId, errorIds) =>
    client
      .post(`/documents/${documentId}/reject`, { error_ids: errorIds })
      .then((r) => r.data),

  /** Manually resolve a HUMAN_REVIEW_REQUIRED finding. decision: "accept" | "reject". */
  resolve: (documentId, errorId, decision, note) =>
    client
      .post(`/documents/${documentId}/resolve`, {
        error_id: errorId,
        decision,
        ...(note?.trim() ? { note: note.trim() } : {}),
      })
      .then((r) => r.data),

  benchmarkResults: () => client.get('/benchmark/results').then((r) => r.data),

  undo: (documentId) => client.post(`/documents/${documentId}/undo`, {}).then((r) => r.data),

  reset: (documentId) => client.post(`/documents/${documentId}/reset`, {}).then((r) => r.data),

  report: (documentId) => client.get(`/documents/${documentId}/report`).then((r) => r.data),

  history: () => client.get('/documents/history').then((r) => r.data),

  deleteDocument: (documentId) =>
    client.delete(`/documents/${documentId}`).then((r) => r.data),

  testUnsafe: (originalSentence, proposedCorrection) =>
    client
      .post('/verification/test-unsafe', {
        original_sentence: originalSentence,
        proposed_correction: proposedCorrection,
      })
      .then((r) => r.data),

  samples: () => client.get('/samples').then((r) => r.data),

  sampleDownloadUrl: (sampleId, filename) =>
    `/api/samples/${encodeURIComponent(sampleId)}/download/${encodeURIComponent(filename)}`,

  /** Download a sample file as a File object so it can go through the normal upload flow. */
  downloadSampleFile: async (sampleId, filename) => {
    const res = await client.get(
      `/samples/${encodeURIComponent(sampleId)}/download/${encodeURIComponent(filename)}`,
      { responseType: 'blob' },
    );
    return new File([res.data], filename, {
      type: res.headers['content-type'] || 'application/octet-stream',
    });
  },

  exportUrl: (documentId, format) =>
    `/api/documents/${encodeURIComponent(documentId)}/export?format=${format}`,
};

export default api;
