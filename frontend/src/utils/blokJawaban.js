// Jawaban beberapa blok. Fungsi murni agar bisa diuji tanpa DOM.
import { validatedTabs } from './validatedTabs.js';

const BOILERPLATE = [
  /^query (final )?(sudah )?lolos verifi/i,
  /^hasil yang dipilih tersedia pada tabel/i,
  /^menampilkan pratinjau \d+ baris/i,
];

/** Kalimat ringkasan yang hanya penanda teknis tidak ditampilkan sebagai narasi. */
export function ringkasanBermakna(teks) {
  const bersih = String(teks || '').trim();
  return bersih && !BOILERPLATE.some((pola) => pola.test(bersih)) ? bersih : '';
}

/**
 * Pembuka jawaban beberapa laporan datang sebagai satu kalimat yang dipisah " • " per laporan.
 * Dipecah menjadi kepala dan butir agar terbaca sebagai daftar; isinya tidak diubah.
 */
export function pecahRingkasan(teks) {
  const bersih = String(teks || '').trim();
  const bagian = bersih.split(/\s+•\s+/).map((b) => b.trim()).filter(Boolean);
  if (bagian.length < 2) return { kepala: bersih, butir: [] };
  // Kepala hanya bila bagian pertama berbentuk "Kepala: Judul laporan: isi".
  const kepala = bagian[0].match(/^([^:]{3,60}):\s+(?=[^:]+:\s)/);
  if (kepala) bagian[0] = bagian[0].slice(kepala[0].length);
  return { kepala: kepala ? `${kepala[1]}:` : '', butir: bagian };
}

/** True bila respons membawa daftar blok yang layak ditampilkan berurutan. */
export function punyaBlok(answer) {
  return Boolean(
    answer && answer.is_multi_block && Array.isArray(answer.blocks)
    && answer.blocks.length > 1
    && answer.blocks.every((b) => b && typeof b === 'object' && (
      (b.type === 'finding' || b.type === 'hypothesis') ? Array.isArray(b.items) : (Array.isArray(b.columns) && Array.isArray(b.rows)))),
  );
}

/** Baris bukti temuan per blok hasil: {idBlok: Set(indeksBaris)} untuk disorot pada tabel. */
export function barisDisorot(blok) {
  const peta = {};
  for (const b of blok || []) {
    if (b.type !== 'finding' || !b.for) continue;
    const baris = peta[b.for] || (peta[b.for] = new Set());
    for (const t of b.items || []) if (Number.isInteger(t.row)) baris.add(t.row);
  }
  return peta;
}

/**
 * Daftar blok untuk ditampilkan, dari respons beberapa blok atau respons multi-domain lama (tab).
 * Tab yang gagal tidak ikut. Null bila jawabannya satu tabel biasa.
 */
export function blokDariJawaban(answer) {
  if (punyaBlok(answer)) return answer.blocks;
  const tab = validatedTabs(answer || {});
  if (tab.length < 2) return null;
  return tab.map((t, i) => ({
    id: String(t.id ?? `t${i + 1}`),
    type: 'result',
    title: t.title || t.label || `Hasil ${i + 1}`,
    columns: t.columns,
    rows: t.rows,
    row_count: t.row_count ?? t.rows.length,
    truncated: Boolean(t.truncated),
    sql: t.sql || '',
    column_metadata: t.column_metadata || {},
    ringkasan: t.ringkasan || '',
  }));
}
