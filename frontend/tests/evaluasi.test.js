import test from 'node:test';
import assert from 'node:assert/strict';

import {
  TIPE_KASUS, formKasusKosong, formKasusKotor, infoKesehatan, infoTipe, kasusAktif, kegagalanRun,
  kelasNada, labelDurasi, labelJenisKasus, pengujiTersedia, periksaFormKasus,
  persenLulus, pesanGalatEval, ringkasRun, susunPayloadKasus,
  adaPerubahanKasus, formDariKasus, susunPayloadUbah, tipeBolehDiganti, tipeDariKasus,
  pesanKonfirmasiHapus,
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
