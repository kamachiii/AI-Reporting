// Logika murni halaman Evaluasi (EvaluasiTab): pemilihan tab dan cabang, penentuan run yang dipantau,
// hitungan di tab, dan pesan hasil ubah status kasus. Tanpa React. Logika run/kasus ada di utils/evaluasi.js.

export const TAB_EVALUASI = [
  { id: 'ringkasan', label: 'Ringkasan' },
  { id: 'riwayat', label: 'Riwayat run' },
  { id: 'kasus', label: 'Pertanyaan uji' },
];

// Tab dari parameter URL; nilai tak dikenal kembali ke 'ringkasan'.
export function tabDariParam(param) {
  return TAB_EVALUASI.some((t) => t.id === param) ? param : 'ringkasan';
}

// Tab tujuan saat digeser dengan panah (melingkar).
export function tabTujuan(indeks, arah) {
  return TAB_EVALUASI[(indeks + arah + TAB_EVALUASI.length) % TAB_EVALUASI.length];
}

// Cabang yang boleh dievaluasi: aktif dan punya database tenant yang aktif.
export function cabangAktif(hasil) {
  return (Array.isArray(hasil) ? hasil : []).filter((t) => t.is_active !== false && t.branch_active !== false);
}

// Kode cabang awal: yang sudah terpilih, lalu parameter URL bila ada di daftar, lalu cabang pertama.
export function kodeAwal(kini, aktif, paramCabang) {
  if (kini) return kini;
  return aktif.some((t) => t.branch_code === paramCabang) ? paramCabang : aktif[0]?.branch_code || '';
}

// Run yang dipantau: run yang dimulai halaman ini (pantau, bila untuk cabang yang sama), atau run berjalan
// yang ditemukan di daftar (runAktif). `sekarang` jadi waktu mulai cadangan bila created_at tak terbaca.
export function tentukanPantau({ pantau, kode, runAktif, sekarang }) {
  if (pantau && pantau.kode === kode) return pantau;
  if (!runAktif) return null;
  const mulaiAktif = Date.parse(runAktif.created_at);
  return { kode, id: runAktif.id, mulai: Number.isFinite(mulaiAktif) ? mulaiAktif : sekarang, bukaSaatSelesai: false };
}

export function detikBerjalan(dipantau, sekarang) {
  return dipantau ? Math.max(0, Math.floor((sekarang - dipantau.mulai) / 1000)) : 0;
}

// Angka kecil di samping label tab: jumlah run, dan kasus aktif/total.
export function hitunganTab(runs, ringkasKasus) {
  return { ringkasan: null, riwayat: runs.length, kasus: `${ringkasKasus.aktif}/${ringkasKasus.total}` };
}

export function pesanGantiStatus(kasus) {
  return kasus.aktif
    ? `Kasus #${kasus.id} dinonaktifkan. Run berikutnya tidak memuatnya.`
    : `Kasus #${kasus.id} diaktifkan. Run berikutnya ikut memuatnya.`;
}
