// Logika murni halaman Evaluasi: status kesehatan run, ringkasan, dan pemilihan penguji.
//
// Status kesehatan dinilai server (eval_runner.nilai_kesehatan_run) dan disimpan per run.
// Antarmuka hanya menerjemahkannya, tidak menilai ulang. Run tanpa status (null) dibuat
// sebelum penilaian ada, jadi akurasinya tidak boleh dianggap bersih maupun kotor.

export const KESEHATAN = {
  sah: {
    label: 'Sah', nada: 'baik', dipercaya: true,
    arti: 'Run bersih. Akurasinya dapat dibaca.',
  },
  perhatian: {
    label: 'Perhatian', nada: 'waspada', dipercaya: true,
    arti: 'Ada kegagalan layanan AI dalam jumlah kecil. Ulangi kasus yang gagal sebelum memakai angkanya.',
  },
  diragukan: {
    label: 'Diragukan', nada: 'waspada', dipercaya: false,
    arti: 'Banyak kasus gagal di tahap pembuatan jawaban. Penyedia AI kemungkinan sedang tidak stabil, jadi ulangi run ini.',
  },
  tidak_sah: {
    label: 'Tidak sah', nada: 'buruk', dipercaya: false,
    arti: 'Banyak kasus gagal karena layanan AI, bukan karena jawaban salah. Akurasinya tidak mencerminkan mutu.',
  },
};

const BELUM_DINILAI = {
  label: 'Belum dinilai', nada: 'netral', dipercaya: null,
  arti: 'Run ini dibuat sebelum penilaian kesehatan ada. Status tidak diketahui.',
};

export function infoKesehatan(status) {
  return KESEHATAN[status] || BELUM_DINILAI;
}

export function persenLulus(run) {
  const total = Number(run?.total);
  const lulus = Number(run?.lulus);
  if (!Number.isFinite(total) || total <= 0 || !Number.isFinite(lulus)) return null;
  return Math.round((lulus / total) * 100);
}

// dipercaya: true (boleh dibaca), false (jangan dipakai), null (tidak diketahui).
export function ringkasRun(run) {
  const kesehatan = infoKesehatan(run?.kesehatan);
  return {
    persen: persenLulus(run),
    teksLulus: `${Number(run?.lulus) || 0}/${Number(run?.total) || 0}`,
    kesehatan,
    dipercaya: kesehatan.dipercaya,
  };
}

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

export function kasusAktif(cases) {
  return Array.isArray(cases) ? cases.filter((c) => c?.aktif).length : 0;
}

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
    }));
}

export function labelDurasi(detik) {
  const total = Math.max(0, Math.floor(Number(detik) || 0));
  const menit = Math.floor(total / 60);
  const sisa = total % 60;
  return menit ? `${menit} mnt ${sisa} dtk` : `${sisa} dtk`;
}

// Pesan galat dari respons API eval: detail bisa teks atau objek berisi message.
export function pesanGalatEval(error, cadangan = 'Evaluasi belum berhasil dijalankan.') {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (detail && typeof detail.message === 'string' && detail.message.trim()) return detail.message;
  if (error?.code === 'ECONNABORTED') {
    return 'Permintaan melewati batas waktu di browser. Evaluasi mungkin masih berjalan di server; periksa riwayat run beberapa menit lagi.';
  }
  return cadangan;
}

const NADA_KELAS = {
  baik: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  waspada: 'border-amber-200 bg-amber-50 text-amber-900',
  buruk: 'border-rose-200 bg-rose-50 text-rose-800',
  netral: 'border-hairline bg-canvas text-muted',
};

export function kelasNada(nada) {
  return NADA_KELAS[nada] || NADA_KELAS.netral;
}
