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
    arti: 'Banyak kasus gagal di tahap pembuatan jawaban, atau banyak kasus berjalan sangat lambat. Penyedia AI kemungkinan sedang tidak stabil, jadi ulangi run ini.',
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

// Review 3.20: kalimat alasan latensi dari `kesehatan_rincian` server. Null bila latensi bukan penyebab status.
export function teksLatensi(rincian) {
  if (!rincian || !Array.isArray(rincian.penyebab) || !rincian.penyebab.includes('latensi')) return null;
  const lambat = Number(rincian.lambat);
  const ambang = Number(rincian.ambang_lambat_detik);
  if (!Number.isFinite(lambat) || !Number.isFinite(ambang)) return null;
  const angka = (n) => new Intl.NumberFormat('id-ID', { maximumFractionDigits: 1 }).format(n);
  const median = Number(rincian.median_durasi_s);
  const ekor = rincian.median_durasi_s != null && Number.isFinite(median) ? `, median ${angka(median)} detik` : '';
  return `${angka(lambat)} kasus berjalan ${angka(ambang)} detik atau lebih${ekor}.`;
}

export function persenLulus(run) {
  const total = Number(run?.total);
  const lulus = Number(run?.lulus);
  if (!Number.isFinite(total) || total <= 0 || !Number.isFinite(lulus)) return null;
  return Math.round((lulus / total) * 100);
}

// Status job run (review 3.7, migrasi 050). Run berjalan, terhenti, atau gagal tidak pernah
// dibaca sebagai akurasi; labelnya menyebut keadaan run, bukan kesehatan layanan AI.
const STATUS_RUN = {
  berjalan: {
    label: 'Berjalan', nada: 'netral', dipercaya: false,
    arti: 'Run masih berjalan di server. Angkanya baru sebagian.',
  },
  terhenti: {
    label: 'Terhenti', nada: 'buruk', dipercaya: false,
    arti: 'Run berhenti sebelum semua kasus selesai. Kasus yang sudah dijawab tetap tersimpan, tetapi akurasinya bukan ukuran mutu.',
  },
  gagal: {
    label: 'Gagal', nada: 'buruk', dipercaya: false,
    arti: 'Run gagal sebelum kasus pertama selesai.',
  },
};

export function infoRun(run) {
  const status = STATUS_RUN[run?.status];
  if (!status) return infoKesehatan(run?.kesehatan);
  const alasan = typeof run?.alasan_berhenti === 'string' && run.alasan_berhenti.trim();
  return alasan && run.status !== 'berjalan' ? { ...status, arti: `${status.arti} Alasan: ${alasan}` } : status;
}

export function runBerjalan(run) {
  return run?.status === 'berjalan';
}

// Kemajuan run berjalan: "3 dari 40 kasus". Rencana belum diketahui sebelum kasus pertama selesai.
export function teksKemajuan(run) {
  const selesai = Number(run?.total) || 0;
  const rencana = Number(run?.rencana_total) || 0;
  if (!rencana) return selesai ? `${selesai} kasus selesai` : 'Menyiapkan kasus';
  return `${Math.min(selesai, rencana)} dari ${rencana} kasus`;
}

// Pesan setelah run yang dipantau berakhir tanpa status selesai.
export function pesanAkhirRun(run) {
  if (!run || run.status === 'selesai' || run.status === 'berjalan') return '';
  return infoRun(run).arti;
}

// dipercaya: true (boleh dibaca), false (jangan dipakai), null (tidak diketahui).
export function ringkasRun(run) {
  const kesehatan = infoRun(run);
  return {
    persen: persenLulus(run),
    teksLulus: `${Number(run?.lulus) || 0}/${Number(run?.total) || 0}`,
    kesehatan,
    dipercaya: kesehatan.dipercaya,
  };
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
  // Penolakan verifier atau eksekusi SQL acuan: { gate, reason }.
  if (detail && typeof detail.reason === 'string' && detail.reason.trim()) {
    return detail.gate ? `Ditolak (${detail.gate}): ${detail.reason}` : detail.reason;
  }
  if (error?.code === 'ECONNABORTED') {
    return 'Permintaan melewati batas waktu di browser. Evaluasi mungkin masih berjalan di server; periksa riwayat run beberapa menit lagi.';
  }
  return cadangan;
}

const NADA_KELAS = {
  baik: 'border-positive-200 bg-positive-50 text-positive-800',
  waspada: 'border-caution-200 bg-caution-50 text-caution-900',
  buruk: 'border-alert-200 bg-alert-50 text-alert-800',
  netral: 'border-hairline bg-canvas text-muted',
};

export function kelasNada(nada) {
  return NADA_KELAS[nada] || NADA_KELAS.netral;
}
