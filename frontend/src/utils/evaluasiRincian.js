// Logika murni halaman Evaluasi: rincian satu run (kegagalan, perubahan kasus sejak run, kelompok alasan, statistik).

// Kasus yang tidak lulus dari hasil satu run, untuk ditampilkan sebagai daftar.
export function kegagalanRun(detail, batas = 50) {
  if (!Array.isArray(detail)) return [];
  return detail
    .filter((c) => c && c.status !== 'persis' && c.status !== 'semantik')
    .slice(0, batas)
    .map((c) => ({
      id: c.id ?? c.case_id ?? null,
      pertanyaan: String(c.pertanyaan || ''),
      status: String(c.status || 'gagal'),
      alasan: String(c.alasan || ''),
      sejakRun: c.sejakRun || 'sama',
    }));
}

// --- Perubahan kasus sejak sebuah run ----------------------------------------------------------
//
// Hasil sebuah run menjawab kasus PADA SAAT run itu. Bila pertanyaan, SQL acuan, atau giliran awal
// kasus diubah sesudahnya (server menggeser updated_at hanya untuk perubahan isi, bukan saat kasus
// dinonaktifkan atau catatannya diubah), atau kasusnya dihapus, hasil lama itu mengukur kasus yang
// sudah tidak ada. Penanda ini mencegah hasil lama dibaca sebagai hasil kasus yang sekarang.
export function indeksKasus(kasus) {
  return new Map((Array.isArray(kasus) ? kasus : []).filter((k) => k && k.id !== undefined).map((k) => [k.id, k]));
}

// 'sama' | 'diubah' | 'dihapus'. Waktu yang tidak terbaca dianggap sama: lebih baik tidak menandai
// daripada menandai hasil yang masih berlaku.
export function perubahanSejakRun(idKasus, peta, waktuRun) {
  const kasus = peta.get(idKasus);
  if (!kasus) return 'dihapus';
  const diubah = Date.parse(kasus.updated_at);
  const run = Date.parse(waktuRun);
  return Number.isFinite(diubah) && Number.isFinite(run) && diubah > run ? 'diubah' : 'sama';
}

// Rincian run dengan penanda `sejakRun` per kasus. `kasus` null = daftar kasus belum dimuat:
// tidak ada yang ditandai (jangan menyebut semua kasus dihapus hanya karena belum dimuat).
export function tandaiRincian(detail, kasus, waktuRun) {
  const daftar = Array.isArray(detail) ? detail : [];
  if (!Array.isArray(kasus)) return daftar.map((c) => ({ ...c, sejakRun: 'sama' }));
  const peta = indeksKasus(kasus);
  return daftar.map((c) => ({ ...c, sejakRun: perubahanSejakRun(c.id, peta, waktuRun) }));
}

export function ringkasanPerubahan(detail) {
  const daftar = Array.isArray(detail) ? detail : [];
  return {
    diubah: daftar.filter((c) => c.sejakRun === 'diubah').length,
    dihapus: daftar.filter((c) => c.sejakRun === 'dihapus').length,
  };
}

export const LABEL_SEJAK_RUN = { diubah: 'diubah sejak run', dihapus: 'sudah dihapus' };

// Kelompok alasan gagal. Pola dicocokkan dengan teks alasan dari penilai eval (eval_runner);
// teks yang tidak dikenal masuk "Lainnya" supaya tidak ada kasus yang hilang dari hitungan.
/** @type {Array<[RegExp, string]>} */
const KELOMPOK_ALASAN = [
  [/Layanan AI gagal|Sisa anggaran|Batas token|Batas estimasi|kuota|HTTP 429/i, 'Layanan AI atau kuota'],
  [/ditolak verifier/i, 'SQL ditolak verifier'],
  [/kolom atau baris berbeda/i, 'Hasil berbeda dari acuan'],
  [/belum memilih hasil utama|tidak menghasilkan SQL tervalidasi/i, 'AI tidak menghasilkan hasil utama'],
  [/Giliran awal/i, 'Giliran awal gagal'],
  [/Seharusnya (klarifikasi|penolakan)/i, 'Jenis jawaban keliru'],
  [/parsial|beberapa laporan/i, 'Jawaban parsial atau terpecah'],
];

export function labelKelompokAlasan(alasan) {
  const teks = String(alasan || '');
  const cocok = KELOMPOK_ALASAN.find(([pola]) => pola.test(teks));
  return cocok ? cocok[1] : 'Lainnya';
}

// Kasus gagal dikelompokkan menurut alasan, kelompok terbanyak dulu.
export function kelompokAlasan(detail) {
  const kelompok = new Map();
  for (const c of kegagalanRun(detail, Infinity)) {
    const label = labelKelompokAlasan(c.alasan);
    if (!kelompok.has(label)) kelompok.set(label, []);
    kelompok.get(label).push(c);
  }
  return [...kelompok.entries()]
    .map(([label, kasus]) => ({ label, jumlah: kasus.length, kasus }))
    .sort((a, b) => b.jumlah - a.jumlah || a.label.localeCompare(b.label));
}

// Statistik run dari rincian: total waktu, rata-rata panggilan AI per kasus, dan total token.
export function statistikRun(detail) {
  const daftar = Array.isArray(detail) ? detail : [];
  const jumlah = (kunci) => daftar.reduce((s, c) => s + (Number(c?.[kunci]) || 0), 0);
  return {
    detik: Math.round(jumlah('durasi_s')),
    panggilanRata: daftar.length ? jumlah('llm_calls') / daftar.length : 0,
    token: jumlah('llm_tokens'),
  };
}
