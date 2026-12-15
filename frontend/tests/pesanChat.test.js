import test from 'node:test';
import assert from 'node:assert/strict';
import {
  nextMessageId, pesanDariHistory, pesanDariRiwayat, gabungPesanLama, pesanKirim,
  tandaiTahap, tandaiSelesai, tandaiGagal, tandaiDihentikan, saranTerakhirDariPesan,
} from '../src/utils/pesanChat.js';

test('id pesan unik dan berawalan msg-', () => {
  const a = nextMessageId(), b = nextMessageId();
  assert.match(a, /^msg-\d+-\d+-[a-z0-9]*$/);
  assert.notEqual(a, b);
});

test('pesan pengguna dari riwayat membawa teks dan waktu, id memakai id server', () => {
  const m = pesanDariHistory({ id: 7, role: 'user', content: 'halo', created_at: 't1' }, 0, []);
  assert.deepEqual(m, { id: 'h-7', role: 'user', text: 'halo', createdAt: 't1' });
});

test('id riwayat tanpa id server memakai indeks dan waktu', () => {
  assert.equal(pesanDariHistory({ role: 'user', content: 'x', created_at: 'tt' }, 3, []).id, 'h-3-tt');
  assert.equal(pesanDariHistory({ role: 'user', content: 'x' }, 2, []).id, 'h-2-');
});

test('jawaban JSON berbaris menjadi pesan done dengan pertanyaan dari pesan pengguna sebelumnya', () => {
  const semua = [
    { id: 1, role: 'user', content: 'berapa unit?' },
    { id: 2, role: 'assistant', content: JSON.stringify({ rows: [{ a: 1 }] }), created_at: 'c' },
  ];
  const m = pesanDariHistory(semua[1], 1, semua);
  assert.equal(m.status, 'done');
  assert.equal(m.question, 'berapa unit?');
  assert.deepEqual(m.answer, { rows: [{ a: 1 }] });
  assert.equal(m.createdAt, 'c');
});

test('pertanyaan di dalam jawaban mengalahkan pesan sebelumnya; klarifikasi dan percakapan dikenali', () => {
  const prev = [{ role: 'user', content: 'lama' }];
  const a = pesanDariHistory({ id: 2, role: 'assistant', content: JSON.stringify({ source: 'clarification', question: 'baru' }) }, 1, prev);
  assert.equal(a.status, 'done');
  assert.equal(a.question, 'baru');
  assert.equal(pesanDariHistory({ id: 3, role: 'assistant', content: JSON.stringify({ is_conversational_text: true }) }, 1, prev).status, 'done');
  assert.equal(pesanDariHistory({ id: 4, role: 'assistant', content: JSON.stringify({ status: 'clarification_needed' }) }, 1, prev).status, 'done');
  assert.equal(pesanDariHistory({ id: 5, role: 'assistant', content: JSON.stringify({ source: 'conversational' }) }, 1, prev).status, 'done');
});

test('pertanyaan memakai text bila pesan sebelumnya sudah berbentuk pesan layar', () => {
  const prev = [{ role: 'user', text: 'dari layar' }];
  assert.equal(pesanDariHistory({ id: 2, role: 'assistant', content: JSON.stringify({ rows: [] }) }, 1, prev).question, 'dari layar');
  assert.equal(pesanDariHistory({ id: 2, role: 'assistant', content: JSON.stringify({ rows: [] }) }, 0, prev).question, '');
});

test('konten bukan JSON atau JSON tanpa bentuk jawaban menjadi galat bertext apa adanya', () => {
  const m = pesanDariHistory({ id: 9, role: 'assistant', content: 'teks biasa', created_at: 'c' }, 0, []);
  assert.deepEqual(m, { id: 'h-9', role: 'assistant', status: 'error', text: 'teks biasa', createdAt: 'c' });
  assert.equal(pesanDariHistory({ id: 10, role: 'assistant', content: '{"foo":1}' }, 0, []).status, 'error');
});

test('riwayat gagal server (vanna_error) menjadi galat, bukan jawaban kosong', () => {
  const m = pesanDariHistory({ id: 11, role: 'assistant', content: JSON.stringify({ source: 'vanna_error', question: 'q' }) }, 1, []);
  assert.equal(m.status, 'error');
  assert.equal(m.answer, undefined);
});

test('pesanDariRiwayat memetakan semua pesan dan tahan data tanpa messages', () => {
  const data = { messages: [{ id: 1, role: 'user', content: 'a' }, { id: 2, role: 'assistant', content: JSON.stringify({ rows: [] }) }] };
  const hasil = pesanDariRiwayat(data);
  assert.deepEqual(hasil.map(m => m.id), ['h-1', 'h-2']);
  assert.equal(hasil[1].question, 'a');
  assert.deepEqual(pesanDariRiwayat({}), []);
});

test('halaman lama masuk di depan dan id yang sudah ada dibuang', () => {
  const sekarang = [{ id: 'h-3', role: 'user', text: 'c' }];
  const data = { messages: [{ id: 1, role: 'user', content: 'a' }, { id: 3, role: 'user', content: 'c' }] };
  assert.deepEqual(gabungPesanLama(sekarang, data).map(m => m.id), ['h-1', 'h-3']);
});

test('pesanKirim: pertanyaan pengguna lalu gelembung memproses bermode vanna', () => {
  const [u, a] = pesanKirim('tanya', 'asisten-1');
  assert.equal(u.role, 'user'); assert.equal(u.text, 'tanya');
  assert.deepEqual(a, { id: 'asisten-1', role: 'assistant', status: 'processing', mode: 'vanna' });
});

test('tandaiTahap hanya mengubah pesan sasaran dan tidak memutasi daftar lama', () => {
  const awal = [{ id: 'a', status: 'processing' }, { id: 'b', status: 'processing' }];
  const hasil = tandaiTahap(awal, 'b', 'Membaca skema');
  assert.equal(hasil[1].tahap, 'Membaca skema');
  assert.equal(hasil[0].tahap, undefined);
  assert.equal(awal[1].tahap, undefined);
});

test('tandaiSelesai mengisi jawaban, pertanyaan, dan waktu ISO', () => {
  const awal = [{ id: 'a', status: 'processing', tahap: 'x' }];
  const [m] = tandaiSelesai(awal, 'a', { rows: [] }, 'q');
  assert.equal(m.status, 'done');
  assert.deepEqual(m.answer, { rows: [] });
  assert.equal(m.question, 'q');
  assert.equal(m.tahap, 'x');
  assert.ok(!Number.isNaN(Date.parse(m.createdAt)));
});

test('tandaiGagal memakai pesan, kategori, rincian, dan pemakaian dari galat', () => {
  const error = { response: { status: 502, data: { usage: { calls: 1 }, conversation_id: 5 } } };
  const [m] = tandaiGagal([{ id: 'a', status: 'processing' }], 'a', 'q', error);
  assert.equal(m.status, 'error');
  assert.equal(m.question, 'q');
  assert.equal(m.text, 'AI belum berhasil menyelesaikan permintaan. Silakan coba lagi.');
  assert.deepEqual(m.usage, { calls: 1 });
  assert.equal(m.failure, null);
  assert.equal(m.debugDetail, null);
});

test('tandaiGagal tanpa respons: pesan koneksi', () => {
  const [m] = tandaiGagal([{ id: 'a' }], 'a', 'q', new Error('net'));
  assert.match(m.text, /Tidak dapat terhubung ke server/);
  assert.equal(m.usage, undefined);
});

test('tandaiDihentikan mengubah pesan memproses dan mengambil pertanyaan dari pesan sebelumnya', () => {
  const awal = [{ id: 'u', role: 'user', text: 'tanya' }, { id: 'a', status: 'processing' }, { id: 'z', status: 'done' }];
  const hasil = tandaiDihentikan(awal);
  assert.equal(hasil[1].status, 'stopped');
  assert.equal(hasil[1].question, 'tanya');
  assert.equal(hasil[2].status, 'done');
  assert.equal(awal[1].status, 'processing');
});

const jawab = (answer, extra = {}) => ({ role: 'assistant', status: 'done', question: 'Penjualan 2024', answer, ...extra });

test('saran muncul di bawah jawaban data lengkap', () => {
  const saran = saranTerakhirDariPesan([jawab({ rows: [{ a: 1 }] })], false, 'TST_01');
  assert.deepEqual(saran, ['Bandingkan dengan tahun 2023', 'Rinci per bulan']);
});

test('saran dihitung juga dari baris di tab jawaban', () => {
  assert.equal(saranTerakhirDariPesan([jawab({ tabs: [{ rows: [] }, { rows: [{ a: 1 }] }] })], false, 'TST_01').length, 2);
});

test('saran kosong saat memproses, tanpa cabang, atau tanpa pesan', () => {
  const pesan = [jawab({ rows: [{ a: 1 }] })];
  assert.deepEqual(saranTerakhirDariPesan(pesan, true, 'TST_01'), []);
  assert.deepEqual(saranTerakhirDariPesan(pesan, false, ''), []);
  assert.deepEqual(saranTerakhirDariPesan([], false, 'TST_01'), []);
});

test('saran kosong untuk pesan pengguna, galat, memproses, klarifikasi, parsial, dan tanpa data', () => {
  const data = { rows: [{ a: 1 }] };
  assert.deepEqual(saranTerakhirDariPesan([{ role: 'user', answer: data, question: 'Penjualan 2024' }], false, 'X'), []);
  assert.deepEqual(saranTerakhirDariPesan([jawab(data, { status: 'error' })], false, 'X'), []);
  assert.deepEqual(saranTerakhirDariPesan([jawab(data, { status: 'processing' })], false, 'X'), []);
  assert.deepEqual(saranTerakhirDariPesan([jawab({ ...data, source: 'clarification' })], false, 'X'), []);
  assert.deepEqual(saranTerakhirDariPesan([jawab({ ...data, status: 'clarification_needed' })], false, 'X'), []);
  assert.deepEqual(saranTerakhirDariPesan([jawab({ ...data, is_partial: true })], false, 'X'), []);
  assert.deepEqual(saranTerakhirDariPesan([jawab({ rows: [] })], false, 'X'), []);
  assert.deepEqual(saranTerakhirDariPesan([jawab(null)], false, 'X'), []);
});
