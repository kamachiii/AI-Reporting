// Helper murni untuk tab Katalog Data (dataset, metrik, deskripsi objek).
// Tidak menyentuh React/DOM supaya bisa diuji dengan node --test. Validasi di sini
// hanya kenyamanan formulir; aturan sebenarnya (kolom harus ada, ekspresi aman,
// aditif jujur) ditegakkan backend di katalog_definisi.py.

export const OPERATOR_FILTER = [
  { nilai: 'bukan_benar', label: 'bukan TRUE (NULL dianggap tidak)', butuhNilai: false },
  { nilai: '=', label: 'sama dengan', butuhNilai: true },
  { nilai: '<>', label: 'tidak sama dengan', butuhNilai: true },
  { nilai: 'in', label: 'salah satu dari', butuhNilai: true, daftar: true },
  { nilai: 'not_in', label: 'bukan salah satu dari', butuhNilai: true, daftar: true },
  { nilai: 'is_null', label: 'kosong (NULL)', butuhNilai: false },
  { nilai: 'is_not_null', label: 'tidak kosong', butuhNilai: false },
];

export const SATUAN_METRIK = ['rupiah', 'unit', 'dokumen', 'persen', 'hari', 'lainnya'];

const POLA_KODE = /^[a-z][a-z0-9_]{1,59}$/;
const POLA_ANGKA = /^-?\d+(\.\d+)?$/;

export function infoOperator(operator) {
  return OPERATOR_FILTER.find((o) => o.nilai === operator) || OPERATOR_FILTER[0];
}

// Teks dari input → literal JSON. Angka dan true/false dikenali; teks berkutip
// tunggal/ganda dipaksa tetap teks (mis. kode '01' yang harus tetap string).
export function nilaiDariTeks(teks) {
  const t = String(teks ?? '').trim();
  if (t === '') return null;
  const kutip = t.match(/^(['"])(.*)\1$/);
  if (kutip) return kutip[2];
  if (/^(true|false)$/i.test(t)) return t.toLowerCase() === 'true';
  if (POLA_ANGKA.test(t)) return Number(t);
  return t;
}

export function teksDariNilai(nilai) {
  if (nilai === null || nilai === undefined) return '';
  if (Array.isArray(nilai)) return nilai.map(teksDariNilai).join(', ');
  if (typeof nilai === 'string' && (POLA_ANGKA.test(nilai) || /^(true|false)$/i.test(nilai))) {
    return `'${nilai}'`;
  }
  return String(nilai);
}

function pisahDaftar(teks) {
  return String(teks ?? '').split(',').map((s) => s.trim()).filter(Boolean);
}

export function formDatasetKosong() {
  return {
    kode: '', nama: '', deskripsi: '', grain: '', sumber_sql_from: '', kolom_tanggal: '',
    domain: '', filter: [], dimensi: [],
  };
}

export function formDariDataset(d) {
  return {
    kode: d.kode || '',
    nama: d.nama || '',
    deskripsi: d.deskripsi || '',
    grain: d.grain || '',
    sumber_sql_from: d.sumber_sql_from || '',
    kolom_tanggal: d.kolom_tanggal || '',
    domain: d.domain || '',
    filter: (d.filter_wajib || []).map((f) => ({
      kolom: f.kolom, operator: f.operator, nilai: teksDariNilai(f.nilai),
    })),
    dimensi: (d.dimensi || []).map((x) => ({ kolom: x.kolom, label: x.label || '' })),
  };
}

// Susun payload dataset. `ubah` = true untuk PUT: kode tidak dikirim (tetap) dan
// kolom tanggal yang dikosongkan dikirim sebagai hapus_kolom_tanggal.
export function payloadDataset(form, { ubah = false } = {}) {
  const galat = [];
  const kode = form.kode.trim();
  if (!ubah && !POLA_KODE.test(kode)) {
    galat.push('Kode: huruf kecil/angka/garis bawah, diawali huruf, 2–60 karakter.');
  }
  if (!form.nama.trim()) galat.push('Nama wajib diisi.');
  if (!form.grain.trim()) galat.push('Grain (arti satu baris) wajib diisi.');
  if (!form.sumber_sql_from.trim()) galat.push('Sumber (FROM/JOIN) wajib diisi.');

  const filter_wajib = form.filter.map((f, i) => {
    const op = infoOperator(f.operator);
    if (!f.kolom.trim()) galat.push(`Filter ${i + 1}: kolom wajib dipilih.`);
    let nilai = null;
    if (op.daftar) {
      nilai = pisahDaftar(f.nilai).map(nilaiDariTeks);
      if (!nilai.length) galat.push(`Filter ${i + 1}: isi minimal satu nilai, pisahkan dengan koma.`);
    } else if (op.butuhNilai) {
      nilai = nilaiDariTeks(f.nilai);
      if (nilai === null) galat.push(`Filter ${i + 1}: nilai wajib diisi.`);
    }
    return { kolom: f.kolom.trim(), operator: op.nilai, nilai };
  });

  const dimensi = form.dimensi
    .filter((x) => x.kolom.trim())
    .map((x) => ({ kolom: x.kolom.trim(), label: x.label.trim() }));

  const payload = {
    nama: form.nama.trim(),
    deskripsi: form.deskripsi.trim(),
    grain: form.grain.trim(),
    sumber_sql_from: form.sumber_sql_from.trim(),
    filter_wajib,
    dimensi,
  };
  // Saat mengubah, domain kosong dikirim "" agar dataset dilepas dari domain kesiapan.
  if (ubah) payload.domain = form.domain || '';
  else if (form.domain) payload.domain = form.domain;
  const tanggal = form.kolom_tanggal.trim();
  if (ubah) {
    if (tanggal) payload.kolom_tanggal = tanggal;
    else payload.hapus_kolom_tanggal = true;
  } else {
    payload.kode = kode;
    payload.kolom_tanggal = tanggal || null;
  }
  return { payload, galat };
}

export function formMetrikKosong() {
  return { kode: '', nama: '', deskripsi: '', ekspresi: '', aditif: '', satuan: '', sinonim: '' };
}

export function formDariMetrik(m) {
  return {
    kode: m.kode || '',
    nama: m.nama || '',
    deskripsi: m.deskripsi || '',
    ekspresi: m.ekspresi || '',
    aditif: m.aditif === true ? 'ya' : m.aditif === false ? 'tidak' : '',
    satuan: m.satuan || '',
    sinonim: (m.sinonim || []).join(', '),
  };
}

// Aditif sengaja tidak punya bawaan: admin harus memutuskan apakah angka metrik
// boleh dijumlahkan lintas kelompok (SUM ya, AVG/rasio/distinct tidak).
export function payloadMetrik(form, { ubah = false } = {}) {
  const galat = [];
  const kode = form.kode.trim();
  if (!ubah && !POLA_KODE.test(kode)) {
    galat.push('Kode: huruf kecil/angka/garis bawah, diawali huruf, 2–60 karakter.');
  }
  if (!form.nama.trim()) galat.push('Nama wajib diisi.');
  if (!form.ekspresi.trim()) galat.push('Ekspresi agregat wajib diisi.');
  if (!['ya', 'tidak'].includes(form.aditif)) galat.push('Pilih apakah metrik aditif.');
  if (!SATUAN_METRIK.includes(form.satuan)) galat.push('Pilih satuan.');
  const sinonim = [...new Set(pisahDaftar(form.sinonim).map((s) => s.toLowerCase()))];
  if (sinonim.length > 20) galat.push('Sinonim maksimal 20.');
  const payload = {
    nama: form.nama.trim(),
    deskripsi: form.deskripsi.trim(),
    ekspresi: form.ekspresi.trim(),
    aditif: form.aditif === 'ya',
    satuan: form.satuan,
    sinonim,
  };
  if (!ubah) payload.kode = kode;
  return { payload, galat };
}

export function pesanGalatApi(error, bawaan) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail.map((d) => `${(d.loc || []).slice(1).join('.')}: ${d.msg}`).join('; ');
  }
  return bawaan;
}

// Salin katalog lintas sumber (review 4.7). Laporan dari POST /admin/katalog/sumber/{id}/salin.
export const STATUS_SALIN = {
  siap: { label: 'Siap disalin', nada: 'success' },
  sudah_ada: { label: 'Sudah ada, dilewati', nada: 'muted' },
  tidak_valid: { label: 'Tidak valid', nada: 'error' },
};

export function namaButirSalin(b) {
  if (b.jenis === 'deskripsi') return b.kolom ? `${b.tabel}.${b.kolom}` : b.tabel;
  if (b.jenis === 'metrik') return `${b.dataset} · ${b.kode}`;
  return b.kode;
}

// Terapkan hanya bila tidak ada butir tidak valid dan ada yang bisa disalin (backend menolak hal yang sama).
export function ringkasSalin(laporan) {
  const r = laporan?.ringkasan || { siap: 0, sudah_ada: 0, tidak_valid: 0 };
  if (r.tidak_valid > 0) {
    return { bolehTerapkan: false, pesan: `${r.tidak_valid} butir tidak valid di sumber ini. Perbaiki definisi di sumber asal atau skema tujuan; tidak ada yang disalin.` };
  }
  if (r.siap === 0) {
    return { bolehTerapkan: false, pesan: 'Tidak ada butir baru. Semua definisi sudah ada di sumber ini.' };
  }
  return { bolehTerapkan: true, pesan: `${r.siap} butir siap disalin${r.sudah_ada ? `, ${r.sudah_ada} sudah ada dan dilewati` : ''}. Metrik masuk sebagai draf.` };
}

// Usulan definisi per domain (Fase 2.2-2.3). Pilihan awal = usulan backend; NULL pada flag diputuskan admin.
export const KEYAKINAN = {
  tinggi: { label: 'Keyakinan tinggi', nada: 'success' },
  sedang: { label: 'Keyakinan sedang', nada: 'warning' },
  rendah: { label: 'Keyakinan rendah', nada: 'error' },
};

export function pilihanDariUsulan(u) {
  const x = u?.usulan;
  if (!x) return null;
  return {
    tabel: x.tabel,
    kolom_tanggal: x.kolom_tanggal || '',
    kolom_nominal: x.kolom_nominal || '',
    kode: x.kode,
    nama: x.nama,
    filter: (x.filter_wajib || []).map((f) => ({
      kolom: f.kolom, aktif: true, operator: 'bukan_benar', perluPilihNull: f.arti_null === 'perlu_dipilih',
      sebaran: f.sebaran || null,
    })),
  };
}

// Body POST dampak/konfirmasi. Filter yang tidak dicentang tidak dikirim; "=" berarti NULL dibuang.
export function payloadPilihan(p, domain = null) {
  const body = {
    tabel: p.tabel,
    kolom_tanggal: p.kolom_tanggal.trim(),
    kolom_nominal: p.kolom_nominal.trim() || null,
    filter_wajib: p.filter.filter((f) => f.aktif).map((f) => (
      f.operator === '=' ? { kolom: f.kolom, operator: '=', nilai: false } : { kolom: f.kolom, operator: 'bukan_benar' })),
  };
  if (domain) {
    body.domain = domain;
    if (p.kode?.trim()) body.kode = p.kode.trim();
    if (p.nama?.trim()) body.nama = p.nama.trim();
  }
  return body;
}

// Baris tabel dampak per tahun (urut menurun); "null" = baris tanpa tanggal.
export function barisDampak(dampak) {
  if (!dampak || typeof dampak !== 'object' || dampak.status) return [];
  return Object.entries(dampak)
    .map(([tahun, v]) => ({
      tahun,
      jumlahSemua: v.jumlah_semua ?? null,
      jumlahSah: v.jumlah_sah ?? null,
      dibuang: v.jumlah_semua != null && v.jumlah_sah != null ? v.jumlah_semua - v.jumlah_sah : null,
      nominalSemua: v.nominal_semua ?? null,
      nominalSah: v.nominal_sah ?? null,
    }))
    .sort((a, b) => (a.tahun === 'null' ? 1 : b.tahun === 'null' ? -1 : Number(b.tahun) - Number(a.tahun)));
}

export const STATUS_UJI_SILANG = {
  cocok: { label: 'Cocok', nada: 'success' },
  dijelaskan: { label: 'Selisih dijelaskan', nada: 'warning' },
  selisih: { label: 'Selisih', nada: 'error' },
  belum_diisi: { label: 'Belum diisi', nada: 'muted' },
};

// Angka dari isian teks: titik ribuan dan spasi dibuang, koma desimal diterima. Kosong = null.
export function angkaDariTeks(teks) {
  const t = String(teks ?? '').trim().replace(/\s/g, '');
  if (!t) return null;
  const normal = /,\d{1,2}$/.test(t) ? t.replace(/\./g, '').replace(',', '.') : t.replace(/[.,](?=\d{3}(\D|$))/g, '');
  const n = Number(normal);
  return Number.isFinite(n) ? n : NaN;
}

export function payloadUjiSilang(form) {
  const galat = [];
  const tahun = Number(form.tahun);
  if (!Number.isInteger(tahun) || tahun < 1900 || tahun > 2200) galat.push('Tahun tidak valid.');
  const jumlah = angkaDariTeks(form.jumlah);
  const nominal = angkaDariTeks(form.nominal);
  if (Number.isNaN(jumlah) || (jumlah != null && (!Number.isInteger(jumlah) || jumlah < 0))) galat.push('Jumlah harus bilangan bulat.');
  if (Number.isNaN(nominal)) galat.push('Nominal harus angka.');
  if (jumlah == null && nominal == null) galat.push('Isi jumlah atau nominal dari laporan resmi.');
  if (!form.sumber?.trim()) galat.push('Sumber angka pembanding wajib diisi.');
  if (galat.length) return { payload: null, galat };
  return {
    payload: {
      tahun, jumlah_pembanding: jumlah, nominal_pembanding: nominal,
      sumber_pembanding: form.sumber.trim(), penjelasan: form.penjelasan?.trim() || null,
    },
    galat: [],
  };
}

// Relasi antar dataset (Fase 2.4). Bukti dari POST /relasi/bukti; cakupan rendah tanda kunci kurang tepat.
export const AMBANG_COCOK = 95;

export const STATUS_RELASI = {
  usulan: { label: 'Usulan', nada: 'warning' },
  disahkan: { label: 'Disahkan', nada: 'success' },
  ditolak: { label: 'Ditolak', nada: 'muted' },
};

export function teksPasangan(pasangan) {
  return (pasangan || []).map((p) => `${p.asal} = ${p.tujuan}`).join(', ');
}

export function ringkasBukti(b) {
  if (!b) return null;
  if (!b.kardinalitas) return { layak: false, nada: 'error', pesan: b.alasan || 'Relasi tidak layak.' };
  const persen = b.persen_cocok ?? 0;
  if (persen < AMBANG_COCOK) {
    return {
      layak: true,
      nada: 'warning',
      pesan: `Kardinalitas ${b.kardinalitas}, tetapi hanya ${persen}% baris asal menemukan pasangan. Periksa format kunci sebelum mengesahkan.`,
    };
  }
  return { layak: true, nada: 'success', pesan: `Kardinalitas ${b.kardinalitas}; ${persen}% baris asal menemukan pasangan.` };
}

// Fase 2.5: domain kesiapan. Urutan sama dengan backend (kesiapan.DOMAIN).
export const DOMAIN_KESIAPAN = [
  { nilai: 'penjualan_unit', label: 'Penjualan unit' },
  { nilai: 'pembelian', label: 'Pembelian' },
  { nilai: 'servis', label: 'Servis' },
  { nilai: 'stok', label: 'Stok' },
];

export const STATUS_KESIAPAN = {
  siap: { label: 'Siap', nada: 'success' },
  sebagian: { label: 'Sebagian', nada: 'warning' },
  belum: { label: 'Belum', nada: 'muted' },
};

export function infoStatusKesiapan(status) {
  return STATUS_KESIAPAN[status] || STATUS_KESIAPAN.belum;
}
