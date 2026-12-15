// Logika murni halaman Evaluasi: riwayat run (ringkasan, tren, penyaring, pemilihan penguji).

import { infoRun, ringkasRun } from './evaluasiStatus.js';

const ROLE_CHAT = new Set([
  'user', 'direksi', 'sales_manager', 'sales_supervisor', 'service_manager',
  'finance_manager', 'accounting_manager', 'admin_head',
]);

// Penguji harus pengguna aktif berrole chat yang punya akses ke cabang. Server tetap
// memeriksa ulang (mis. cakupan perusahaan), jadi daftar ini hanya penyaring awal.
export function pengujiTersedia(users, branchCode) {
  if (!Array.isArray(users) || !branchCode) return [];
  return users
    .filter((u) => u?.is_active && ROLE_CHAT.has(u.role)
      && ((u.branches || []).includes(branchCode)
        || (u.company_roles || []).some((cr) => (cr.branch_codes || []).includes(branchCode))))
    .map((u) => ({ id: u.id, username: u.username, role: u.role }))
    .sort((a, b) => String(a.username).localeCompare(String(b.username)));
}

// --- Ringkasan, tren, dan rincian run ----------------------------------------------------------

const KESEHATAN_BERMASALAH = new Set(['diragukan', 'tidak_sah']);

// Run dengan batas kasus (mis. satu kasus untuk uji coba) bisa saja "sah" dan 100%, tetapi bukan
// ukuran mutu. Sebuah run dianggap lengkap bila cakupannya paling sedikit separuh dari run
// terbesar yang dimuat; run yang lebih kecil ditandai sebagian dan tidak jadi angka utama.
const NISBAH_LENGKAP = 0.5;

export function totalAcuanRun(runs) {
  return (Array.isArray(runs) ? runs : []).reduce((maks, r) => Math.max(maks, Number(r?.total) || 0), 0);
}

export function runLengkap(run, acuan) {
  const total = Number(run?.total) || 0;
  return total > 0 && total >= acuan * NISBAH_LENGKAP;
}

// Run terbaru yang boleh dibaca sebagai akurasi: sehat (Sah atau Perhatian) DAN lengkap. `runs`
// urut terbaru dulu, seperti keluaran API. Run tanpa status tidak dihitung: kebersihannya tidak
// diketahui.
export function runTerakhirDipercaya(runs) {
  const daftar = Array.isArray(runs) ? runs : [];
  const acuan = totalAcuanRun(daftar);
  return daftar.find((r) => infoRun(r).dipercaya === true && runLengkap(r, acuan)) || null;
}

export function ringkasanRuns(runs) {
  const daftar = Array.isArray(runs) ? runs : [];
  const acuan = totalAcuanRun(daftar);
  return {
    total: daftar.length,
    acuan,
    terakhir: daftar[0] || null,
    terakhirLengkap: daftar[0] ? runLengkap(daftar[0], acuan) : false,
    terakhirDipercaya: runTerakhirDipercaya(daftar),
    bermasalah: daftar.filter((r) => KESEHATAN_BERMASALAH.has(r?.kesehatan)).length,
  };
}

// Akun yang menjawab pertanyaan pada sebuah run. Run baru mencatat `penguji` terpisah dari
// `dijalankan_oleh` (siapa yang menekan tombol). Run lama tidak punya `penguji`: untuk run dari
// CLI dijalankan_oleh memang penguji, jadi dipakai sebagai pengganti.
export function pengujiRun(run) {
  return run?.penguji || run?.dijalankan_oleh || '-';
}

// Data batang tren, urut waktu naik (kiri lama, kanan baru). `dipercaya` menentukan apakah
// batangnya diwarnai (akurasi yang boleh dibaca) atau diredam (tercemar, sebagian, atau belum
// dinilai). `lengkap` dipisahkan supaya keterangan batang bisa menyebut alasannya.
export function dataTren(runs, maks = 14) {
  const daftar = Array.isArray(runs) ? runs : [];
  const acuan = totalAcuanRun(daftar);
  return daftar
    .slice(0, maks)
    .map((r) => {
      const ringkas = ringkasRun(r);
      const lengkap = runLengkap(r, acuan);
      return {
        id: r.id, persen: ringkas.persen, teksLulus: ringkas.teksLulus,
        kesehatan: ringkas.kesehatan, lengkap, dipercaya: ringkas.dipercaya === true && lengkap,
      };
    })
    .filter((b) => b.persen !== null)
    .reverse();
}

export function filterRuns(runs, filter) {
  const daftar = Array.isArray(runs) ? runs : [];
  if (filter === 'sah') return daftar.filter((r) => infoRun(r).dipercaya === true);
  if (filter === 'bermasalah') return daftar.filter((r) => KESEHATAN_BERMASALAH.has(r?.kesehatan));
  return daftar;
}

const LULUS = new Set(['persis', 'semantik']);

// Peta id kasus -> 'lulus' | 'gagal' dari rincian satu run.
export function hasilPerKasus(detail) {
  const peta = new Map();
  for (const c of Array.isArray(detail) ? detail : []) {
    if (c && c.id !== null && c.id !== undefined) peta.set(c.id, LULUS.has(c.status) ? 'lulus' : 'gagal');
  }
  return peta;
}
