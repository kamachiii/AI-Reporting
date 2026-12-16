// Jawaban beberapa blok. Fungsi murni agar bisa diuji tanpa DOM.
import { validatedTabs } from './validatedTabs.js';
import { deteksiRincianTransaksi } from './kartuJawaban.js';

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

/**
 * Teks narasi jawaban untuk disalin: kalimat pembuka lalu judul dan ringkasan tiap blok.
 * Data tabel tidak ikut (sudah punya tombol salin sendiri); penanda teknis dibuang.
 */
export function teksJawaban(answer) {
  if (!answer) return '';
  const bagian = [];
  const pembuka = pecahRingkasan(ringkasanBermakna(answer.ringkasan));
  if (pembuka.butir.length) bagian.push([pembuka.kepala, ...pembuka.butir.map((b) => `- ${b}`)].filter(Boolean).join('\n'));
  else if (pembuka.kepala) bagian.push(pembuka.kepala);
  for (const b of blokDariJawaban(answer) || []) {
    if (b.type === 'finding' || b.type === 'hypothesis') continue;
    const ringkas = typeof b.ringkasan === 'string' ? ringkasanBermakna(b.ringkasan) : '';
    const judul = typeof b.title === 'string' ? b.title.trim() : '';
    const isi = [judul, ringkas].filter(Boolean).join('\n');
    if (isi) bagian.push(isi);
  }
  return bagian.join('\n\n');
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
 * Jawaban satu tabel (atau satu-satunya tab berisi) dalam bentuk blok, supaya tampil sama dengan jawaban beberapa
 * blok. Tanpa judul: pertanyaannya sudah ada tepat di atasnya.
 */
export function blokTunggal(answer, tab = answer) {
  const columns = Array.isArray(tab.columns) ? tab.columns : [];
  const rows = (Array.isArray(tab.rows) ? tab.rows : [])
    .map((r) => (Array.isArray(r) ? r : columns.map((c) => r?.[c])));
  return {
    id: 'hasil', tunggal: true, idTab: tab.id, namaTab: tab.label || tab.title,
    type: 'result', title: '',
    columns, rows,
    row_count: tab.row_count ?? rows.length,
    truncated: Boolean(tab.truncated || tab.is_truncated || answer.truncated),
    total_full_count: tab.total_full_count || null,
    sql: tab.sql || answer.sql || '',
    column_metadata: tab.column_metadata || answer.column_metadata || {},
    ringkasan: '',
    rincian: deteksiRincianTransaksi({
      title: tab.title, label: tab.label, totalFullCount: tab.total_full_count, jumlahBaris: rows.length, columns,
    }),
  };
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
