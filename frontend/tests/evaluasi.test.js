import test from 'node:test';
import assert from 'node:assert/strict';

import {
  TIPE_KASUS, formKasusKosong, formKasusKotor, infoKesehatan, infoTipe, kasusAktif, kegagalanRun,
  kelasNada, labelDurasi, labelJenisKasus, pengujiTersedia, periksaFormKasus,
  persenLulus, pesanGalatEval, ringkasRun, susunPayloadKasus,
  adaPerubahanKasus, formDariKasus, susunPayloadUbah, tipeBolehDiganti, tipeDariKasus,
  pesanKonfirmasiHapus,
  dataTren, filterRuns, hasilPerKasus, kelompokAlasan, labelKelompokAlasan, ringkasanKasus,
  ringkasanRuns, runLengkap, runTerakhirDipercaya, saringKasus, statistikRun, totalAcuanRun, pengujiRun,
  indeksKasus, perubahanSejakRun, ringkasanPerubahan, tandaiRincian,
  infoRun, pesanAkhirRun, runBerjalan, teksKemajuan,
} from '../src/utils/evaluasi.js';

test('status kesehatan dikenal punya label, arti, dan kepercayaan yang benar', () => {
  assert.deepEqual(['sah', 'perhatian', 'diragukan', 'tidak_sah'].map((s) => infoKesehatan(s).dipercaya),
    [true, true, false, false]);
  assert.equal(infoKesehatan('tidak_sah').label, 'Tidak sah');
  assert.match(infoKesehatan('diragukan').arti, /ulangi/i);
});

test('run tanpa status (lama) belum dinilai: tidak dianggap bersih maupun kotor', () => {
  for (const nilai of [null, undefined, '', 'aneh']) {
    const info = infoKesehatan(nilai);
    assert.equal(info.label, 'Belum dinilai');
    assert.equal(info.dipercaya, null);
  }
});

test('persen lulus dibulatkan dan aman untuk total nol atau data rusak', () => {
  assert.equal(persenLulus({ total: 38, lulus: 29 }), 76);
  assert.equal(persenLulus({ total: 3, lulus: 1 }), 33);
  assert.equal(persenLulus({ total: 0, lulus: 0 }), null);
  assert.equal(persenLulus({}), null);
  assert.equal(persenLulus(null), null);
});

test('ringkasan run menggabungkan teks lulus, persen, dan kepercayaan', () => {
  const r = ringkasRun({ total: 38, lulus: 9, kesehatan: 'tidak_sah' });
  assert.equal(r.teksLulus, '9/38');
  assert.equal(r.persen, 24);
  assert.equal(r.dipercaya, false);
  assert.equal(ringkasRun({ total: 38, lulus: 36, kesehatan: 'sah' }).dipercaya, true);
  assert.equal(ringkasRun({ total: 1, lulus: 1 }).dipercaya, null);
});

test('penguji: hanya pengguna aktif berrole chat dengan akses cabang, terurut', () => {
  const users = [
    { id: 1, username: 'zeta', role: 'user', is_active: true, branches: ['TST_01'] },
    { id: 2, username: 'alfa', role: 'service_manager', is_active: true, branches: [], company_roles: [{ branch_codes: ['TST_01'] }] },
    { id: 3, username: 'nonaktif', role: 'user', is_active: false, branches: ['TST_01'] },
    { id: 4, username: 'admin', role: 'admin', is_active: true, branches: ['TST_01'] },
    { id: 5, username: 'cabanglain', role: 'user', is_active: true, branches: ['TST_02'] },
  ];
  assert.deepEqual(pengujiTersedia(users, 'TST_01').map((u) => u.username), ['alfa', 'zeta']);
  assert.deepEqual(pengujiTersedia(users, ''), []);
  assert.deepEqual(pengujiTersedia(null, 'TST_01'), []);
});

test('kasus aktif dihitung dari flag aktif', () => {
  assert.equal(kasusAktif([{ aktif: true }, { aktif: false }, { aktif: true }]), 2);
  assert.equal(kasusAktif(null), 0);
});

test('kegagalan run memuat hanya kasus tidak lulus dan membatasi jumlah', () => {
  const detail = [
    { id: 1, pertanyaan: 'a', status: 'persis' },
    { id: 2, pertanyaan: 'b', status: 'semantik' },
    { id: 3, pertanyaan: 'c', status: 'gagal', alasan: 'Layanan AI gagal memproses permintaan.' },
    { id: 4, pertanyaan: 'd', status: 'pelanggaran', alasan: 'ditolak verifier' },
  ];
  const gagal = kegagalanRun(detail);
  assert.deepEqual(gagal.map((g) => g.id), [3, 4]);
  assert.equal(gagal[0].alasan, 'Layanan AI gagal memproses permintaan.');
  assert.equal(kegagalanRun(detail, 1).length, 1);
  assert.deepEqual(kegagalanRun(null), []);
});

test('durasi terbaca manusia', () => {
  assert.equal(labelDurasi(9), '9 dtk');
  assert.equal(labelDurasi(200), '3 mnt 20 dtk');
  assert.equal(labelDurasi(-4), '0 dtk');
  assert.equal(labelDurasi('x'), '0 dtk');
});

test('pesan galat memakai detail teks, detail.message, atau pesan batas waktu', () => {
  assert.equal(pesanGalatEval({ response: { data: { detail: 'Akses ditolak' } } }), 'Akses ditolak');
  assert.equal(pesanGalatEval({ response: { data: { detail: { message: 'Kuota habis' } } } }), 'Kuota habis');
  assert.match(pesanGalatEval({ code: 'ECONNABORTED' }), /batas waktu/);
  assert.equal(pesanGalatEval({}, 'cadangan'), 'cadangan');
});

test('kelas nada tidak pernah kosong', () => {
  for (const nada of ['baik', 'waspada', 'buruk', 'netral', 'tak-dikenal']) {
    assert.ok(kelasNada(nada).length > 0);
  }
});

// --- form tambah pertanyaan uji ---

test('empat tipe kasus dengan bawaan aktif yang benar (penolakan nonaktif)', () => {
  assert.deepEqual(TIPE_KASUS.map((t) => t.id), ['data', 'lanjutan', 'klarifikasi', 'penolakan']);
  assert.deepEqual(TIPE_KASUS.map((t) => t.aktifBawaan), [true, true, true, false]);
  assert.equal(infoTipe('lanjutan').jenisServer, 'data');
  assert.equal(infoTipe('tak-dikenal').id, 'data');
  assert.equal(formKasusKosong('penolakan').aktif, false);
  assert.equal(formKasusKosong('data').aktif, true);
});

test('form kotor hanya bila ada isian yang akan hilang', () => {
  assert.equal(formKasusKotor(formKasusKosong()), false);
  assert.equal(formKasusKotor({ ...formKasusKosong(), giliran: ['   '] }), false);
  assert.equal(formKasusKotor({ ...formKasusKosong(), pertanyaan: 'x' }), true);
  assert.equal(formKasusKotor({ ...formKasusKosong('lanjutan'), giliran: ['a'] }), true);
});

test('payload data: ada SQL, tanpa giliran awal', () => {
  const p = susunPayloadKasus({ ...formKasusKosong('data'), pertanyaan: '  Berapa unit 2025? ', sql: ' SELECT 1 ', catatan: '' });
  assert.deepEqual(p, { pertanyaan: 'Berapa unit 2025?', jenis_harapan: 'data', aktif: true, sql_harapan: 'SELECT 1' });
});

test('payload lanjutan: jenis data dengan giliran awal terpangkas dan catatan opsional', () => {
  const p = susunPayloadKasus({
    ...formKasusKosong('lanjutan'), pertanyaan: 'Dan tahun 2024?', sql: 'SELECT 2',
    giliran: [' Berapa omzet 2025? ', '', '  '], catatan: ' dari audit 15434 ',
  });
  assert.equal(p.jenis_harapan, 'data');
  assert.deepEqual(p.giliran_awal, ['Berapa omzet 2025?']);
  assert.equal(p.catatan, 'dari audit 15434');
});

test('payload klarifikasi dan penolakan tidak membawa SQL maupun giliran', () => {
  for (const tipe of ['klarifikasi', 'penolakan']) {
    const p = susunPayloadKasus({ ...formKasusKosong(tipe), pertanyaan: 'Berapa laba?', sql: 'SELECT dibuang', giliran: ['x'] });
    assert.equal('sql_harapan' in p, false);
    assert.equal('giliran_awal' in p, false);
    assert.equal(p.jenis_harapan, tipe);
  }
  assert.equal(susunPayloadKasus({ ...formKasusKosong('penolakan'), pertanyaan: 'q' }).aktif, false);
});

test('simpan kasus data wajib pratinjau untuk SQL yang sama dan konfirmasi', () => {
  const form = { ...formKasusKosong('data'), pertanyaan: 'Berapa unit?', sql: 'SELECT 1' };
  assert.equal(periksaFormKasus(form).bisa, false);
  assert.match(periksaFormKasus(form).alasan.join(' '), /Pratinjau/);
  assert.match(periksaFormKasus(form, { sqlDipratinjau: 'SELECT 0', dikonfirmasi: true }).alasan.join(' '), /Pratinjau/);
  assert.match(periksaFormKasus(form, { sqlDipratinjau: 'SELECT 1' }).alasan.join(' '), /konfirmasi/);
  assert.equal(periksaFormKasus(form, { sqlDipratinjau: 'SELECT 1', dikonfirmasi: true }).bisa, true);
});

test('spasi di ujung SQL tidak membuat pratinjau dianggap usang', () => {
  const form = { ...formKasusKosong('data'), pertanyaan: 'q', sql: ' SELECT 1 ' };
  assert.equal(periksaFormKasus(form, { sqlDipratinjau: 'SELECT 1', dikonfirmasi: true }).bisa, true);
});

test('lanjutan butuh minimal satu pertanyaan sebelumnya dan batas jumlahnya', () => {
  const dasar = { ...formKasusKosong('lanjutan'), pertanyaan: 'q', sql: 'SELECT 1' };
  const pratinjau = { sqlDipratinjau: 'SELECT 1', dikonfirmasi: true };
  assert.match(periksaFormKasus({ ...dasar, giliran: ['  '] }, pratinjau).alasan.join(' '), /minimal satu/);
  assert.equal(periksaFormKasus({ ...dasar, giliran: ['a'] }, pratinjau).bisa, true);
  assert.match(periksaFormKasus({ ...dasar, giliran: Array(6).fill('a') }, pratinjau).alasan.join(' '), /maksimal 5/);
});

test('klarifikasi dan penolakan cukup pertanyaan; kosong atau terlalu panjang ditolak', () => {
  assert.equal(periksaFormKasus({ ...formKasusKosong('klarifikasi'), pertanyaan: 'Berapa laba?' }).bisa, true);
  assert.equal(periksaFormKasus({ ...formKasusKosong('penolakan'), pertanyaan: ' ' }).bisa, false);
  assert.match(periksaFormKasus({ ...formKasusKosong('klarifikasi'), pertanyaan: 'x'.repeat(501) }).alasan.join(' '), /500/);
});

test('label jenis kasus tersimpan', () => {
  assert.equal(labelJenisKasus({ jenis_harapan: 'data', giliran_awal: [] }), 'Data');
  assert.equal(labelJenisKasus({ jenis_harapan: 'data', giliran_awal: ['a'] }), 'Lanjutan');
  assert.equal(labelJenisKasus({ jenis_harapan: 'klarifikasi' }), 'Klarifikasi');
  assert.equal(labelJenisKasus({ jenis_harapan: 'penolakan', giliran_awal: ['a'] }), 'Penolakan');
  assert.equal(labelJenisKasus(null), 'Data');
});

test('pesan galat memuat gate dan alasan penolakan SQL acuan', () => {
  assert.equal(pesanGalatEval({ response: { data: { detail: { gate: 'whitelist', reason: 'tabel di luar whitelist: x' } } } }),
    'Ditolak (whitelist): tabel di luar whitelist: x');
  assert.equal(pesanGalatEval({ response: { data: { detail: { reason: 'kosong' } } } }), 'kosong');
});

// --- ubah dan nonaktifkan kasus ---

const KASUS_DATA = {
  id: 5, pertanyaan: 'Berapa unit 2025?', sql_harapan: 'SELECT 1', catatan: null, aktif: true,
  jenis_harapan: 'data', giliran_awal: [],
};
const KASUS_LANJUTAN = { ...KASUS_DATA, id: 6, pertanyaan: 'Dan 2024?', giliran_awal: ['Berapa unit 2025?'] };
const KASUS_KLARIFIKASI = { ...KASUS_DATA, id: 7, jenis_harapan: 'klarifikasi', sql_harapan: '' };

test('tipe kasus tersimpan dan tipe yang boleh diganti', () => {
  assert.equal(tipeDariKasus(KASUS_DATA), 'data');
  assert.equal(tipeDariKasus(KASUS_LANJUTAN), 'lanjutan');
  assert.equal(tipeDariKasus(KASUS_KLARIFIKASI), 'klarifikasi');
  assert.deepEqual(tipeBolehDiganti(KASUS_DATA), ['data', 'lanjutan']);
  assert.deepEqual(tipeBolehDiganti(KASUS_LANJUTAN), ['data', 'lanjutan']);
  assert.deepEqual(tipeBolehDiganti(KASUS_KLARIFIKASI), ['klarifikasi']);
});

test('form dari kasus memuat isian apa adanya dan satu baris giliran kosong bila tak ada', () => {
  const f = formDariKasus(KASUS_DATA);
  assert.deepEqual(f, { tipe: 'data', pertanyaan: 'Berapa unit 2025?', giliran: [''], sql: 'SELECT 1', catatan: '', aktif: true });
  assert.deepEqual(formDariKasus(KASUS_LANJUTAN).giliran, ['Berapa unit 2025?']);
});

test('tanpa perubahan: payload kosong dan tidak ada perubahan', () => {
  assert.deepEqual(susunPayloadUbah(formDariKasus(KASUS_DATA), KASUS_DATA), {});
  assert.equal(adaPerubahanKasus(formDariKasus(KASUS_LANJUTAN), KASUS_LANJUTAN), false);
  // Spasi di ujung bukan perubahan.
  assert.deepEqual(susunPayloadUbah({ ...formDariKasus(KASUS_DATA), pertanyaan: ' Berapa unit 2025? ' }, KASUS_DATA), {});
});

test('nonaktifkan hanya mengirim aktif', () => {
  assert.deepEqual(susunPayloadUbah({ ...formDariKasus(KASUS_DATA), aktif: false }, KASUS_DATA), { aktif: false });
});

test('hanya bagian yang berubah yang dikirim, catatan dikosongkan sebagai teks kosong', () => {
  const asli = { ...KASUS_DATA, catatan: 'lama' };
  const form = { ...formDariKasus(asli), pertanyaan: 'Berapa unit terjual 2025?', sql: 'SELECT 2', catatan: '' };
  assert.deepEqual(susunPayloadUbah(form, asli), { pertanyaan: 'Berapa unit terjual 2025?', sql_harapan: 'SELECT 2', catatan: '' });
});

test('giliran awal: diubah, dikosongkan saat berganti ke Data, dan ditambah saat berganti ke Lanjutan', () => {
  const ubah = { ...formDariKasus(KASUS_LANJUTAN), giliran: [' Berapa omzet 2025? ', ''] };
  assert.deepEqual(susunPayloadUbah(ubah, KASUS_LANJUTAN), { giliran_awal: ['Berapa omzet 2025?'] });
  const keData = { ...formDariKasus(KASUS_LANJUTAN), tipe: 'data' };
  assert.deepEqual(susunPayloadUbah(keData, KASUS_LANJUTAN), { giliran_awal: [] });
  const keLanjutan = { ...formDariKasus(KASUS_DATA), tipe: 'lanjutan', giliran: ['Berapa omzet?'] };
  assert.deepEqual(susunPayloadUbah(keLanjutan, KASUS_DATA), { giliran_awal: ['Berapa omzet?'] });
});

test('kasus klarifikasi tidak pernah mengirim SQL atau giliran awal', () => {
  const form = { ...formDariKasus(KASUS_KLARIFIKASI), sql: 'SELECT dibuang', giliran: ['x'], pertanyaan: 'Berapa laba kita?' };
  assert.deepEqual(susunPayloadUbah(form, KASUS_KLARIFIKASI), { pertanyaan: 'Berapa laba kita?' });
});

test('SQL yang tidak diubah tidak butuh pratinjau; begitu diubah aturan penuh berlaku', () => {
  const form = formDariKasus(KASUS_DATA);
  assert.equal(periksaFormKasus(form, { sqlAsli: KASUS_DATA.sql_harapan }).bisa, true);
  const diubah = { ...form, sql: 'SELECT 2' };
  assert.match(periksaFormKasus(diubah, { sqlAsli: KASUS_DATA.sql_harapan }).alasan.join(' '), /Pratinjau/);
  assert.equal(periksaFormKasus(diubah, { sqlAsli: KASUS_DATA.sql_harapan, sqlDipratinjau: 'SELECT 2', dikonfirmasi: true }).bisa, true);
  // Tanpa sqlAsli (mode tambah) pratinjau selalu wajib.
  assert.equal(periksaFormKasus(form).bisa, false);
});

// --- hapus kasus ---

test('pesan konfirmasi hapus menyebut kasus, cabang, akibat permanen, dan jalan keluar Nonaktifkan', () => {
  const pesan = pesanKonfirmasiHapus({ id: 12, pertanyaan: 'Berapa unit terjual tahun 2025?' }, 'TST_01');
  assert.match(pesan, /#12/);
  assert.match(pesan, /Berapa unit terjual tahun 2025\?/);
  assert.match(pesan, /cabang TST_01/);
  assert.match(pesan, /permanen/);
  assert.match(pesan, /tidak dapat dipulihkan/);
  assert.match(pesan, /Hasil run lama tetap tersimpan/);
  assert.match(pesan, /Nonaktifkan/);
});

test('pertanyaan panjang dipangkas di pesan konfirmasi hapus dan spasi ujung dibuang', () => {
  const panjang = 'x'.repeat(300);
  const pesan = pesanKonfirmasiHapus({ id: 1, pertanyaan: `  ${panjang}  ` }, 'TST_01');
  assert.ok(pesan.includes(`${'x'.repeat(120)}…`));
  assert.ok(!pesan.includes('x'.repeat(121)));
  assert.match(pesanKonfirmasiHapus({ id: 2, pertanyaan: '  singkat  ' }, 'A'), /"singkat"/);
});

// --- ringkasan, tren, dan rincian run ---

// Urut terbaru dulu, seperti keluaran API.
const RUNS = [
  { id: 117, total: 38, lulus: 9, kesehatan: 'tidak_sah' },
  { id: 116, total: 38, lulus: 18, kesehatan: 'diragukan' },
  { id: 115, total: 38, lulus: 30, kesehatan: 'sah' },
  { id: 114, total: 38, lulus: 29, kesehatan: 'perhatian' },
  { id: 98, total: 38, lulus: 0, kesehatan: null },
];

test('run terakhir yang dipercaya: lewati tidak sah, diragukan, dan belum dinilai', () => {
  assert.equal(runTerakhirDipercaya(RUNS).id, 115);
  assert.equal(runTerakhirDipercaya([RUNS[0], RUNS[4]]), null);
  assert.equal(runTerakhirDipercaya(null), null);
});

test('ringkasan run: terakhir, terakhir dipercaya, dan jumlah bermasalah', () => {
  const r = ringkasanRuns(RUNS);
  assert.equal(r.terakhir.id, 117);
  assert.equal(r.terakhirDipercaya.id, 115);
  assert.equal(r.bermasalah, 2);
  assert.equal(r.total, 5);
  assert.deepEqual(ringkasanRuns([]), { total: 0, acuan: 0, terakhir: null, terakhirLengkap: false, terakhirDipercaya: null, bermasalah: 0 });
  assert.equal(r.acuan, 38);
  assert.equal(r.terakhirLengkap, true);
  assert.equal(ringkasanRuns([{ id: 2, total: 1, lulus: 1, kesehatan: 'sah' }, { id: 1, total: 38, lulus: 30, kesehatan: 'sah' }]).terakhirLengkap, false);
});

test('data tren: urut waktu naik, dipercaya hanya untuk sah dan perhatian, run tanpa data dibuang', () => {
  const tren = dataTren([...RUNS, { id: 1, total: 0, lulus: 0, kesehatan: 'sah' }]);
  assert.deepEqual(tren.map((t) => t.id), [98, 114, 115, 116, 117]);
  assert.deepEqual(tren.map((t) => t.dipercaya), [false, true, true, false, false]);
  assert.equal(tren.find((t) => t.id === 115).persen, 79);
  assert.equal(dataTren(RUNS, 2).length, 2);
  assert.deepEqual(dataTren(RUNS, 2).map((t) => t.id), [116, 117]);
});

test('filter riwayat run', () => {
  assert.deepEqual(filterRuns(RUNS, 'sah').map((r) => r.id), [115, 114]);
  assert.deepEqual(filterRuns(RUNS, 'bermasalah').map((r) => r.id), [117, 116]);
  assert.equal(filterRuns(RUNS, 'semua').length, 5);
  assert.deepEqual(filterRuns(null, 'sah'), []);
});

const DETAIL = [
  { id: 1, pertanyaan: 'a', status: 'persis', durasi_s: 4.2, llm_calls: 2, llm_tokens: 900 },
  { id: 2, pertanyaan: 'b', status: 'semantik', durasi_s: 10, llm_calls: 1, llm_tokens: 100 },
  { id: 3, pertanyaan: 'c', status: 'gagal', alasan: 'SQL Vanna menghasilkan kolom atau baris berbeda dari acuan.', durasi_s: 5, llm_calls: 3, llm_tokens: 0 },
  { id: 4, pertanyaan: 'd', status: 'pelanggaran', alasan: 'Vanna menghasilkan SQL yang ditolak verifier.' },
  { id: 5, pertanyaan: 'e', status: 'gagal', alasan: 'Layanan AI gagal memproses permintaan.' },
  { id: 6, pertanyaan: 'f', status: 'gagal', alasan: 'Layanan AI gagal memproses permintaan.' },
  { id: 7, pertanyaan: 'g', status: 'gagal', alasan: 'alasan yang belum dikenal' },
];

test('hasil per kasus memetakan id ke lulus atau gagal', () => {
  const peta = hasilPerKasus(DETAIL);
  assert.equal(peta.get(1), 'lulus');
  assert.equal(peta.get(2), 'lulus');
  assert.equal(peta.get(3), 'gagal');
  assert.equal(peta.get(99), undefined);
  assert.equal(hasilPerKasus(null).size, 0);
});

test('kelompok alasan: terbanyak dulu, semua kasus gagal terhitung, tak dikenal masuk Lainnya', () => {
  const k = kelompokAlasan(DETAIL);
  assert.equal(k[0].label, 'Layanan AI atau kuota');
  assert.equal(k[0].jumlah, 2);
  assert.equal(k.reduce((s, g) => s + g.jumlah, 0), 4 + 1);
  assert.ok(k.some((g) => g.label === 'Lainnya' && g.jumlah === 1));
  assert.ok(k.some((g) => g.label === 'SQL ditolak verifier'));
  assert.ok(k.some((g) => g.label === 'Hasil berbeda dari acuan'));
  assert.deepEqual(kelompokAlasan([]), []);
});

test('label kelompok alasan untuk pola penilai lain', () => {
  assert.equal(labelKelompokAlasan('AI menjalankan query, tetapi belum memilih hasil utama untuk jawaban ini.'), 'AI tidak menghasilkan hasil utama');
  assert.equal(labelKelompokAlasan('Giliran awal gagal (VannaOutputError): x'), 'Giliran awal gagal');
  assert.equal(labelKelompokAlasan('Seharusnya klarifikasi, tetapi AI menjawab dengan data.'), 'Jenis jawaban keliru');
  assert.equal(labelKelompokAlasan('Jawaban Vanna parsial, tidak dapat dinilai lulus.'), 'Jawaban parsial atau terpecah');
  assert.equal(labelKelompokAlasan(''), 'Lainnya');
});

test('statistik run: total waktu, rata-rata panggilan, dan token', () => {
  const s = statistikRun(DETAIL);
  assert.equal(s.detik, 19);
  assert.equal(s.token, 1000);
  assert.ok(Math.abs(s.panggilanRata - 6 / 7) < 1e-9);
  assert.deepEqual(statistikRun(null), { detik: 0, panggilanRata: 0, token: 0 });
});

const KASUS = [
  { id: 1, pertanyaan: 'Berapa total omzet 2025?', aktif: true, jenis_harapan: 'data', giliran_awal: [], catatan: null },
  { id: 2, pertanyaan: 'Dan tahun 2024?', aktif: true, jenis_harapan: 'data', giliran_awal: ['Berapa total omzet 2025?'], catatan: 'dari audit 15434' },
  { id: 3, pertanyaan: 'Berapa laba kita?', aktif: false, jenis_harapan: 'klarifikasi', giliran_awal: [] },
  { id: 4, pertanyaan: 'Berapa total piutang?', aktif: false, jenis_harapan: 'penolakan', giliran_awal: [] },
];

test('ringkasan kasus: total, aktif, nonaktif, dan rincian per jenis', () => {
  assert.deepEqual(ringkasanKasus(KASUS), {
    total: 4, aktif: 2, nonaktif: 2, perJenis: { data: 1, lanjutan: 1, klarifikasi: 1, penolakan: 1 },
  });
  assert.equal(ringkasanKasus(null).total, 0);
});

test('saring kasus: kata kunci mencari pertanyaan, giliran awal, dan catatan tanpa peduli huruf', () => {
  assert.deepEqual(saringKasus(KASUS, { q: 'OMZET' }).map((k) => k.id), [1, 2]);
  assert.deepEqual(saringKasus(KASUS, { q: '15434' }).map((k) => k.id), [2]);
  assert.deepEqual(saringKasus(KASUS, { q: '  laba ' }).map((k) => k.id), [3]);
  assert.deepEqual(saringKasus(KASUS, { q: 'tidak-ada' }), []);
});

test('saring kasus: jenis dan status, termasuk gabungan, dan "semua" tidak menyaring', () => {
  assert.deepEqual(saringKasus(KASUS, { jenis: 'lanjutan' }).map((k) => k.id), [2]);
  assert.deepEqual(saringKasus(KASUS, { status: 'nonaktif' }).map((k) => k.id), [3, 4]);
  assert.deepEqual(saringKasus(KASUS, { jenis: 'penolakan', status: 'aktif' }), []);
  assert.equal(saringKasus(KASUS, { jenis: 'semua', status: 'semua', q: '' }).length, 4);
  assert.equal(saringKasus(KASUS).length, 4);
  assert.deepEqual(saringKasus(null), []);
});


test('run sebagian (batas kasus) bukan ukuran mutu: tidak jadi run sah terakhir dan diredam di tren', () => {
  const runs = [
    { id: 120, total: 1, lulus: 1, kesehatan: 'sah' }, // uji coba satu kasus
    { id: 119, total: 3, lulus: 3, kesehatan: 'sah' },
    { id: 118, total: 38, lulus: 33, kesehatan: 'sah' },
  ];
  assert.equal(totalAcuanRun(runs), 38);
  assert.equal(runLengkap(runs[0], 38), false);
  assert.equal(runLengkap(runs[2], 38), true);
  assert.equal(runLengkap({ total: 19, lulus: 5 }, 38), true); // tepat separuh masih lengkap
  assert.equal(runLengkap({ total: 18, lulus: 5 }, 38), false);
  assert.equal(runLengkap({ total: 0 }, 0), false);
  assert.equal(runTerakhirDipercaya(runs).id, 118);
  assert.equal(ringkasanRuns(runs).terakhirDipercaya.id, 118);
  const tren = dataTren(runs);
  assert.deepEqual(tren.map((t) => [t.id, t.lengkap, t.dipercaya]), [[118, true, true], [119, false, false], [120, false, false]]);
  // Bila hanya ada run kecil, tetap tidak ada run yang dianggap utama bila semuanya sama kecil: acuan = terbesar.
  assert.equal(runTerakhirDipercaya([{ id: 1, total: 2, lulus: 2, kesehatan: 'sah' }]).id, 1);
});


test('penguji run: akun penguji bila tercatat, selain itu yang menjalankan (run lama dari CLI)', () => {
  // Run dari halaman admin: admin menekan tombol, tester01 menjawab pertanyaan.
  assert.equal(pengujiRun({ penguji: 'tester01', dijalankan_oleh: 'admin' }), 'tester01');
  // Run lama tanpa catatan penguji: dijalankan_oleh dipakai sebagai pengganti.
  assert.equal(pengujiRun({ penguji: null, dijalankan_oleh: 'tester01' }), 'tester01');
  assert.equal(pengujiRun({ dijalankan_oleh: 'user_service_mgr' }), 'user_service_mgr');
  assert.equal(pengujiRun({}), '-');
  assert.equal(pengujiRun(null), '-');
});


// --- perubahan kasus sejak sebuah run ---

const WAKTU_RUN = '2026-11-30T10:00:00+00:00';
const KASUS_SKRG = [
  { id: 1, pertanyaan: 'tetap', updated_at: '2026-11-29T08:00:00+00:00' },   // sebelum run
  { id: 2, pertanyaan: 'diubah', updated_at: '2026-11-30T11:00:00+00:00' },  // sesudah run
  { id: 4, pertanyaan: 'persis saat run', updated_at: '2026-11-30T10:00:00+00:00' },
  { id: 5, pertanyaan: 'tanggal rusak', updated_at: 'bukan-tanggal' },
];

test('indeks kasus memetakan id ke kasus dan aman untuk masukan kosong', () => {
  assert.equal(indeksKasus(KASUS_SKRG).get(2).pertanyaan, 'diubah');
  assert.equal(indeksKasus(null).size, 0);
  assert.equal(indeksKasus([null, { pertanyaan: 'tanpa id' }]).size, 0);
});

test('perubahan sejak run: sama, diubah (hanya bila SESUDAH run), atau dihapus', () => {
  const peta = indeksKasus(KASUS_SKRG);
  assert.equal(perubahanSejakRun(1, peta, WAKTU_RUN), 'sama');
  assert.equal(perubahanSejakRun(2, peta, WAKTU_RUN), 'diubah');
  assert.equal(perubahanSejakRun(4, peta, WAKTU_RUN), 'sama');   // tepat saat run bukan perubahan
  assert.equal(perubahanSejakRun(3, peta, WAKTU_RUN), 'dihapus'); // tidak ada lagi
  // Waktu yang tak terbaca: jangan menandai hasil yang mungkin masih berlaku.
  assert.equal(perubahanSejakRun(5, peta, WAKTU_RUN), 'sama');
  assert.equal(perubahanSejakRun(2, peta, 'rusak'), 'sama');
  assert.equal(perubahanSejakRun(2, peta, undefined), 'sama');
});

test('tandai rincian run: tiap kasus mendapat penanda, ringkasan menghitung diubah dan dihapus', () => {
  const detail = [
    { id: 1, pertanyaan: 'tetap', status: 'persis' },
    { id: 2, pertanyaan: 'diubah', status: 'gagal', alasan: 'SQL Vanna menghasilkan kolom atau baris berbeda dari acuan.' },
    { id: 3, pertanyaan: 'sudah tiada', status: 'gagal', alasan: 'x' },
  ];
  const tertandai = tandaiRincian(detail, KASUS_SKRG, WAKTU_RUN);
  assert.deepEqual(tertandai.map((c) => c.sejakRun), ['sama', 'diubah', 'dihapus']);
  assert.deepEqual(ringkasanPerubahan(tertandai), { diubah: 1, dihapus: 1 });
  assert.equal(detail[1].sejakRun, undefined); // masukan tidak dimutasi
});

test('daftar kasus belum dimuat (null): tidak ada kasus yang ditandai dihapus', () => {
  const detail = [{ id: 1, status: 'persis' }, { id: 2, status: 'gagal', alasan: 'x' }];
  const tertandai = tandaiRincian(detail, null, WAKTU_RUN);
  assert.deepEqual(tertandai.map((c) => c.sejakRun), ['sama', 'sama']);
  assert.deepEqual(ringkasanPerubahan(tertandai), { diubah: 0, dihapus: 0 });
  assert.deepEqual(tandaiRincian(null, KASUS_SKRG, WAKTU_RUN), []);
});

test('penanda ikut ke kelompok kasus gagal dan kasus tanpa penanda dianggap sama', () => {
  const detail = tandaiRincian([
    { id: 2, pertanyaan: 'diubah', status: 'gagal', alasan: 'SQL Vanna menghasilkan kolom atau baris berbeda dari acuan.' },
    { id: 9, pertanyaan: 'dihapus', status: 'gagal', alasan: 'SQL Vanna menghasilkan kolom atau baris berbeda dari acuan.' },
  ], KASUS_SKRG, WAKTU_RUN);
  const kelompok = kelompokAlasan(detail);
  assert.deepEqual(kelompok[0].kasus.map((c) => c.sejakRun), ['diubah', 'dihapus']);
  assert.equal(kegagalanRun([{ id: 1, status: 'gagal', pertanyaan: 'a' }])[0].sejakRun, 'sama');
});

test('status job run: berjalan, terhenti, dan gagal tidak pernah dibaca sebagai akurasi (review 3.7)', () => {
  assert.equal(infoRun({ status: 'berjalan', kesehatan: null }).label, 'Berjalan');
  const terhenti = infoRun({ status: 'terhenti', kesehatan: 'tidak_sah', alasan_berhenti: 'Kuota habis: batas token' });
  assert.equal(terhenti.label, 'Terhenti');
  assert.equal(terhenti.dipercaya, false);
  assert.match(terhenti.arti, /Kuota habis/);
  assert.equal(infoRun({ status: 'gagal' }).dipercaya, false);
  // Run selesai dan run lama tanpa status tetap memakai kesehatan dari server.
  assert.equal(infoRun({ status: 'selesai', kesehatan: 'sah' }).label, 'Sah');
  assert.equal(infoRun({ kesehatan: null }).label, 'Belum dinilai');
  assert.equal(ringkasRun({ status: 'berjalan', total: 3, lulus: 3 }).dipercaya, false);
});

test('run berjalan atau terhenti tidak menjadi run sah terakhir meski kasusnya lulus', () => {
  const runs = [
    { id: 3, status: 'berjalan', kesehatan: null, total: 10, lulus: 10 },
    { id: 2, status: 'terhenti', kesehatan: 'tidak_sah', total: 10, lulus: 10 },
    { id: 1, status: 'selesai', kesehatan: 'sah', total: 10, lulus: 7 },
  ];
  assert.equal(runTerakhirDipercaya(runs).id, 1);
  assert.deepEqual(filterRuns(runs, 'sah').map((r) => r.id), [1]);
  assert.equal(runBerjalan(runs[0]), true);
  assert.equal(runBerjalan(runs[2]), false);
});

test('teks kemajuan dan pesan akhir run yang dipantau', () => {
  assert.equal(teksKemajuan({ total: 0, rencana_total: null }), 'Menyiapkan kasus');
  assert.equal(teksKemajuan({ total: 3, rencana_total: 40 }), '3 dari 40 kasus');
  assert.equal(teksKemajuan({ total: 2 }), '2 kasus selesai');
  assert.equal(teksKemajuan(null), 'Menyiapkan kasus');
  assert.equal(pesanAkhirRun({ status: 'selesai' }), '');
  assert.equal(pesanAkhirRun({ status: 'berjalan' }), '');
  assert.match(pesanAkhirRun({ status: 'terhenti', alasan_berhenti: 'Server berhenti sebelum run selesai.' }), /Server berhenti/);
});

test('teksLatensi menjelaskan kasus lambat hanya bila latensi menjadi penyebab (review 3.20)', async () => {
  const { teksLatensi } = await import('../src/utils/evaluasi.js');
  assert.equal(
    teksLatensi({ penyebab: ['latensi'], lambat: 4, ambang_lambat_detik: 60, median_durasi_s: 6.5 }),
    '4 kasus berjalan 60 detik atau lebih, median 6,5 detik.',
  );
  assert.equal(teksLatensi({ penyebab: ['latensi'], lambat: 3, ambang_lambat_detik: 60, median_durasi_s: null }),
    '3 kasus berjalan 60 detik atau lebih.');
  assert.equal(teksLatensi({ penyebab: ['generasi'], lambat: 4, ambang_lambat_detik: 60 }), null);
  assert.equal(teksLatensi(null), null);
  assert.equal(teksLatensi({ penyebab: ['latensi'] }), null);
});
