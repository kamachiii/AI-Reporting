/**
 * MEDIUM-4 (T-13) Item 3 & 4 — kontrak data transparency kartu jawaban.
 *
 * Dipisah dari komponen JSX (AssistantAnswerCard.jsx) supaya bisa diuji dengan
 * test runner bawaan Node tanpa dependency baru:
 *   cd frontend && npm test
 *
 * Backend (vanna_engine.konteks_presentasi) mengirim:
 *   - modifikasi_diterapkan: string[]  -> "Diurutkan: tanggal ASC (sebelumnya ...)"
 *   - kolom_berubah: { hilang: string[], baru: string[], peringatan?: string }
 *
 * Modul ini murni memformat data itu menjadi baris siap-render. Semua teks
 * berasal dari payload; tidak ada kalimat yang dikarang di sisi klien.
 */

/** Baris echo modifikasi (Item 3). Selalu level info — faktual, bukan alarm. */
export function barisModifikasi(modifikasi) {
  if (!Array.isArray(modifikasi)) return [];
  return modifikasi
    .filter((m) => typeof m === 'string' && m.trim() !== '')
    .map((m) => ({ teks: m.trim(), level: 'info', jenis: 'modifikasi' }));
}

/**
 * Baris disclosure column drift (Item 4).
 *
 * Kolom yang HILANG -> peringatan (angkat ke `peringatan` dari backend bila
 * ada, kalau tidak susun dari daftar hilang). Kolom BARU -> info, dan tidak
 * dianggap peringatan.
 */
export function barisKolomBerubah(kolomBerubah) {
  if (!kolomBerubah || typeof kolomBerubah !== 'object') return [];
  const hilang = Array.isArray(kolomBerubah.hilang)
    ? kolomBerubah.hilang.filter((k) => typeof k === 'string' && k.trim() !== '')
    : [];
  const baru = Array.isArray(kolomBerubah.baru)
    ? kolomBerubah.baru.filter((k) => typeof k === 'string' && k.trim() !== '')
    : [];

  const hasil = [];
  if (hilang.length > 0) {
    const teks =
      typeof kolomBerubah.peringatan === 'string' && kolomBerubah.peringatan.trim() !== ''
        ? kolomBerubah.peringatan.trim()
        : `${hilang.length} kolom hilang dari jawaban sebelumnya: ${hilang.join(', ')}`;
    hasil.push({ teks, level: 'peringatan', jenis: 'kolom_hilang' });
  }
  if (baru.length > 0) {
    hasil.push({
      teks: `${baru.length} kolom baru muncul: ${baru.join(', ')}`,
      level: 'info',
      jenis: 'kolom_baru',
    });
  }
  return hasil;
}

/**
 * Baris transparency lengkap untuk `<KonteksPresentasi>`.
 * Kosong -> komponen hanya menampilkan gema filter/rumus seperti sebelumnya.
 */
export function barisTransparency(konteks) {
  if (!konteks || typeof konteks !== 'object') return [];
  return [
    ...barisModifikasi(konteks.modifikasi_diterapkan),
    ...barisKolomBerubah(konteks.kolom_berubah),
  ];
}

/** True bila ada sesuatu yang layak dirender (selain gema filter/rumus). */
export function adaTransparency(konteks) {
  return barisTransparency(konteks).length > 0;
}
