// Logika murni halaman Evaluasi: form dan daftar pertanyaan uji (golden set).

export function kasusAktif(cases) {
  return Array.isArray(cases) ? cases.filter((c) => c?.aktif).length : 0;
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
