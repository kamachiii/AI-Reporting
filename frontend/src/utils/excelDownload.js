export const XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

function safeFilename(value) {
  const basename = (String(value || '').split(/[\\/]/).pop() ?? '')
    .replace(/\p{Cc}/gu, '').replace(/[:*?"<>|]/g, '_')
    .replace(/^[.\s]+|[.\s]+$/g, '');
  if (!basename) return '';
  let name = basename.replace(/\.xlsx$/i, '').slice(0, 160);
  if (/^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(name)) name = `Laporan_${name}`;
  return `${name}.xlsx`;
}

export function excelFilename(disposition, branchCode) {
  const fallback = safeFilename(`Laporan_${branchCode || 'cabang'}`);
  if (typeof disposition !== 'string') return fallback;
  const encoded = /(?:^|;)\s*filename\*\s*=\s*(?:"([^"]*)"|([^;]*))/i.exec(disposition);
  if (encoded) {
    const value = (encoded[1] ?? encoded[2]).trim();
    const parts = /^UTF-8'[^']*'(.*)$/i.exec(value);
    if (parts) {
      try {
        const name = safeFilename(decodeURIComponent(parts[1]));
        if (name) return name;
      } catch { /* Header malformed: use the plain filename or local fallback. */ }
    }
  }
  const plain = /(?:^|;)\s*filename\s*=\s*(?:"([^"]*)"|([^;]*))/i.exec(disposition);
  return safeFilename(plain ? (plain[1] ?? plain[2]).trim() : '') || fallback;
}

export function downloadExcel(response, branchCode, env = globalThis) {
  const headers = response.headers;
  const disposition = headers?.get?.('content-disposition') ?? headers?.['content-disposition'];
  const filename = excelFilename(disposition, branchCode);
  // Preserve XLSX bytes and explicitly identify the file for browser/OS handling.
  const blob = response.data instanceof Blob && response.data.type === XLSX_MIME
    ? response.data : new Blob([response.data], { type: XLSX_MIME });
  const url = env.URL.createObjectURL(blob);
  let link;
  try {
    link = env.document.createElement('a');
    link.href = url;
    link.download = filename;
    env.document.body.appendChild(link);
    link.click();
  } finally {
    link?.remove();
    // Immediate revocation can race browser download registration. Release later.
    env.setTimeout(() => env.URL.revokeObjectURL(url), 60_000);
  }
  return filename;
}
