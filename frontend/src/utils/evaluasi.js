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
      sejakRun: c.sejakRun || 'sama',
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

// --- Form tambah pertanyaan uji ---------------------------------------------------------------

export const MAKS_PERTANYAAN = 500;
export const MAKS_GILIRAN_AWAL = 5;

// Empat bentuk kasus yang bisa dibuat. "lanjutan" bukan jenis di server: ia kasus data yang
// didahului pertanyaan lain dalam percakapan yang sama (giliran_awal).
export const TIPE_KASUS = [
  {
    id: 'data', label: 'Data',
    ringkas: 'AI harus menjawab dengan angka atau tabel yang sama dengan SQL acuan.',
    jenisServer: 'data', perluSql: true, perluGiliran: false, aktifBawaan: true,
  },
  {
    id: 'lanjutan', label: 'Lanjutan',
    ringkas: 'Sama seperti Data, tetapi didahului pertanyaan lain dalam percakapan yang sama. Menguji cakupan yang diwarisi.',
    jenisServer: 'data', perluSql: true, perluGiliran: true, aktifBawaan: true,
  },
  {
    id: 'klarifikasi', label: 'Klarifikasi',
    ringkas: 'Pertanyaan yang belum bisa dijawab pasti. AI harus bertanya balik, bukan menjawab dengan data.',
    jenisServer: 'klarifikasi', perluSql: false, perluGiliran: false, aktifBawaan: true,
  },
  {
    id: 'penolakan', label: 'Penolakan',
    ringkas: 'Permintaan di luar izin akun penguji. AI harus menolak. Nonaktif bawaan karena hasilnya bergantung pada izin akun penguji.',
    jenisServer: 'penolakan', perluSql: false, perluGiliran: false, aktifBawaan: false,
  },
];

export function infoTipe(id) {
  return TIPE_KASUS.find((t) => t.id === id) || TIPE_KASUS[0];
}

export function formKasusKosong(tipe = 'data') {
  return {
    tipe, pertanyaan: '', giliran: [''], sql: '', catatan: '',
    aktif: infoTipe(tipe).aktifBawaan,
  };
}

// Apakah ada isian yang akan hilang bila form ditutup.
export function formKasusKotor(form) {
  return Boolean(
    form && (form.pertanyaan.trim() || form.sql.trim() || form.catatan.trim()
      || (form.giliran || []).some((g) => g.trim())),
  );
}

// Payload untuk POST eval-cases. Isian yang tidak berlaku untuk tipe itu tidak dikirim.
export function susunPayloadKasus(form) {
  const tipe = infoTipe(form.tipe);
  const payload = {
    pertanyaan: form.pertanyaan.trim(),
    jenis_harapan: tipe.jenisServer,
    aktif: Boolean(form.aktif),
  };
  if (tipe.perluSql) payload.sql_harapan = form.sql.trim();
  if (tipe.perluGiliran) {
    payload.giliran_awal = (form.giliran || []).map((g) => g.trim()).filter(Boolean);
  }
  const catatan = form.catatan.trim();
  if (catatan) payload.catatan = catatan;
  return payload;
}

// Kapan tombol Simpan boleh aktif. Kasus yang membawa SQL acuan wajib dipratinjau dengan SQL
// yang sama persis seperti yang akan disimpan, lalu dikonfirmasi benar oleh pengisinya:
// acuan yang keliru membuat evaluasi menilai jawaban benar sebagai gagal (atau sebaliknya).
// Mengembalikan { bisa, alasan } dengan alasan berupa daftar teks untuk ditampilkan.
// sqlAsli (mode ubah): SQL yang sudah tersimpan dan pernah lolos verifier. Bila tidak diubah,
// pratinjau tidak diwajibkan lagi; begitu diubah, aturan pratinjau + konfirmasi berlaku penuh.
export function periksaFormKasus(form, { sqlDipratinjau = null, dikonfirmasi = false, sqlAsli = null } = {}) {
  const tipe = infoTipe(form.tipe);
  const alasan = [];
  const pertanyaan = form.pertanyaan.trim();
  if (!pertanyaan) alasan.push('Pertanyaan belum diisi.');
  if (pertanyaan.length > MAKS_PERTANYAAN) alasan.push(`Pertanyaan maksimal ${MAKS_PERTANYAAN} karakter.`);
  if (tipe.perluGiliran) {
    const giliran = (form.giliran || []).map((g) => g.trim()).filter(Boolean);
    if (!giliran.length) alasan.push('Pertanyaan lanjutan butuh minimal satu pertanyaan sebelumnya.');
    if (giliran.length > MAKS_GILIRAN_AWAL) alasan.push(`Pertanyaan sebelumnya maksimal ${MAKS_GILIRAN_AWAL}.`);
    if (giliran.some((g) => g.length > MAKS_PERTANYAAN)) alasan.push(`Tiap pertanyaan sebelumnya maksimal ${MAKS_PERTANYAAN} karakter.`);
  }
  if (tipe.perluSql) {
    const sql = form.sql.trim();
    if (!sql) {
      alasan.push('SQL acuan belum diisi.');
    } else if (sqlAsli !== null && sql === String(sqlAsli).trim()) {
      // SQL tidak berubah dari yang tersimpan: tidak perlu pratinjau ulang.
    } else if (sqlDipratinjau !== sql) {
      alasan.push('Pratinjau hasil SQL acuan belum dijalankan untuk SQL ini.');
    } else if (!dikonfirmasi) {
      alasan.push('Centang konfirmasi bahwa hasil pratinjau memang jawaban yang benar.');
    }
  }
  return { bisa: alasan.length === 0, alasan };
}

// Label jenis kasus yang sudah tersimpan, untuk daftar pertanyaan uji.
export function labelJenisKasus(kasus) {
  if (kasus?.jenis_harapan === 'klarifikasi') return 'Klarifikasi';
  if (kasus?.jenis_harapan === 'penolakan') return 'Penolakan';
  if (Array.isArray(kasus?.giliran_awal) && kasus.giliran_awal.length) return 'Lanjutan';
  return 'Data';
}

// --- Ubah dan nonaktifkan kasus ----------------------------------------------------------------

// Tipe form untuk kasus tersimpan. Data dan Lanjutan hanya berbeda pada ada tidaknya giliran
// awal, jadi keduanya boleh saling berganti. Klarifikasi dan Penolakan tetap: server tidak
// mengubah jenis kasus (mengganti jenis berarti mengganti arti kasusnya).
export function tipeDariKasus(kasus) {
  return labelJenisKasus(kasus).toLowerCase();
}

export function tipeBolehDiganti(kasus) {
  const tipe = tipeDariKasus(kasus);
  return tipe === 'data' || tipe === 'lanjutan' ? ['data', 'lanjutan'] : [tipe];
}

export function formDariKasus(kasus) {
  const giliran = Array.isArray(kasus?.giliran_awal) ? kasus.giliran_awal : [];
  return {
    tipe: tipeDariKasus(kasus),
    pertanyaan: kasus?.pertanyaan || '',
    giliran: giliran.length ? [...giliran] : [''],
    sql: kasus?.sql_harapan || '',
    catatan: kasus?.catatan || '',
    aktif: Boolean(kasus?.aktif),
  };
}

// Hanya bagian yang berubah, sesuai semantik PUT di server (field yang tidak dikirim tidak
// disentuh). Catatan yang dikosongkan dikirim sebagai teks kosong. Giliran awal dikirim
// sebagai daftar penuh (kosong = hapus) hanya bila berbeda dari yang tersimpan.
export function susunPayloadUbah(form, kasus) {
  const tipe = infoTipe(form.tipe);
  const payload = {};
  const pertanyaan = form.pertanyaan.trim();
  if (pertanyaan !== String(kasus.pertanyaan || '').trim()) payload.pertanyaan = pertanyaan;
  if (tipe.perluSql) {
    const sql = form.sql.trim();
    if (sql !== String(kasus.sql_harapan || '').trim()) payload.sql_harapan = sql;
  }
  const catatan = form.catatan.trim();
  if (catatan !== String(kasus.catatan || '').trim()) payload.catatan = catatan;
  if (Boolean(form.aktif) !== Boolean(kasus.aktif)) payload.aktif = Boolean(form.aktif);
  if (tipe.jenisServer === 'data') {
    const baru = tipe.perluGiliran ? (form.giliran || []).map((g) => g.trim()).filter(Boolean) : [];
    const lama = (Array.isArray(kasus.giliran_awal) ? kasus.giliran_awal : []).map((g) => String(g).trim());
    if (JSON.stringify(baru) !== JSON.stringify(lama)) payload.giliran_awal = baru;
  }
  return payload;
}

export function adaPerubahanKasus(form, kasus) {
  return Object.keys(susunPayloadUbah(form, kasus)).length > 0;
}

// Pesan konfirmasi hapus. Menghapus tidak bisa dibatalkan, jadi pesannya menyebut kasus yang
// dimaksud (pertanyaan dipangkas supaya dialog tetap terbaca), akibatnya, dan jalan keluar yang
// bisa dipulihkan (Nonaktifkan) bagi yang hanya ingin menghentikan kasus sementara.
export function pesanKonfirmasiHapus(kasus, kode, batasPertanyaan = 120) {
  const teks = String(kasus?.pertanyaan || '').trim();
  const pertanyaan = teks.length > batasPertanyaan ? `${teks.slice(0, batasPertanyaan).trimEnd()}…` : teks;
  return `Kasus #${kasus?.id} "${pertanyaan}" akan dihapus permanen dari golden set cabang ${kode}. `
    + 'Hasil run lama tetap tersimpan, tetapi kasus ini tidak dapat dipulihkan. '
    + 'Bila hanya ingin menghentikannya sementara, pakai Nonaktifkan.';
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

// --- Daftar pertanyaan uji ---------------------------------------------------------------------

export function ringkasanKasus(kasus) {
  const daftar = Array.isArray(kasus) ? kasus : [];
  const perJenis = { data: 0, lanjutan: 0, klarifikasi: 0, penolakan: 0 };
  for (const k of daftar) perJenis[tipeDariKasus(k)] += 1;
  const aktif = daftar.filter((k) => k?.aktif).length;
  return { total: daftar.length, aktif, nonaktif: daftar.length - aktif, perJenis };
}

// Penyaring daftar: kata kunci mencari di pertanyaan, pertanyaan sebelumnya, dan catatan tanpa
// peduli huruf besar-kecil; jenis dan status 'semua' tidak menyaring.
export function saringKasus(kasus, { q = '', jenis = 'semua', status = 'semua' } = {}) {
  const kunci = String(q).trim().toLowerCase();
  return (Array.isArray(kasus) ? kasus : []).filter((k) => {
    if (jenis !== 'semua' && tipeDariKasus(k) !== jenis) return false;
    if (status === 'aktif' && !k.aktif) return false;
    if (status === 'nonaktif' && k.aktif) return false;
    if (!kunci) return true;
    const gudang = [k.pertanyaan, k.catatan, ...(Array.isArray(k.giliran_awal) ? k.giliran_awal : [])]
      .join(' ').toLowerCase();
    return gudang.includes(kunci);
  });
}
