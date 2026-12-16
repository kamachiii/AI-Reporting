/**
 * Regresi HIGH-5 (T-2): pesan error verifier 422 harus humanized.
 *
 * Dijalankan dengan test runner bawaan Node (tanpa dependency baru):
 *   cd frontend && npm test
 *
 * Catatan: bubble render ada di UserWorkspace.jsx (JSX) sehingga tidak diimpor
 * node --test; yang diuji adalah kontrak data yang dirender bubble tersebut
 * (pesan humanized + debug_detail untuk tombol "Detail Teknis").
 */
import test from 'node:test';
import assert from 'node:assert/strict';

import { pesanErrorChat, debugVerifierChat, kategoriErrorChat, aliranPutusSebelumSelesai } from '../src/utils/errorChat.js';

const detailHumanis = {
  message: "Sistem belum bisa memakai pencocokan pola lanjutan. Coba: 'data servis berkala 5.000 KM 2024'.",
  debug_detail: { gate: 'profil', reason: 'konstruksi di luar profil (v2): RegexpLike' },
  gate: 'profil',
  reason: 'konstruksi di luar profil (v2): RegexpLike',
};

const err422 = { response: { status: 422, data: { detail: detailHumanis } } };

test('T-2: 422 menampilkan pesan humanized, bukan gate/reason mentah', () => {
  const teks = pesanErrorChat(err422);
  assert.match(teks, /pencocokan pola lanjutan/);
  assert.match(teks, /5\.000 KM 2024/);
  assert.doesNotMatch(teks, /RegexpLike/);
  assert.doesNotMatch(teks, /konstruksi di luar profil/);
  assert.doesNotMatch(teks, /profil:/);
});

test('T-2: debug_detail tetap tersedia untuk tombol Detail Teknis', () => {
  const dbg = debugVerifierChat(err422);
  assert.deepEqual(dbg, {
    gate: 'profil',
    reason: 'konstruksi di luar profil (v2): RegexpLike',
  });
});

test('T-2: 422 tanpa message (payload lama) tidak membocorkan gate/reason', () => {
  const err = {
    response: {
      status: 422,
      data: { detail: { gate: 'budget', reason: 'kedalaman AST 33 melebihi budget 18' } },
    },
  };
  const teks = pesanErrorChat(err);
  assert.doesNotMatch(teks, /AST/);
  assert.doesNotMatch(teks, /budget/);
  assert.doesNotMatch(teks, /kedalaman/);
  const dbg = debugVerifierChat(err);
  assert.equal(dbg.gate, 'budget');
});

test('503 provider transient memberi pesan gangguan, bukan AI belum dikonfigurasi', () => {
  const err = {
    response: {
      status: 503,
      data: { detail: 'Layanan AI sedang mengalami gangguan sementara. Silakan coba lagi beberapa saat.' },
    },
  };
  const teks = pesanErrorChat(err);
  assert.match(teks, /gangguan sementara/);
  assert.match(teks, /coba lagi beberapa saat/);
  assert.doesNotMatch(teks, /belum dikonfigurasi/);
});

test('provider 403 meminta admin memeriksa akses tanpa menyuruh user mengubah prompt', () => {
  const err = {
    response: {
      status: 503,
      data: { detail: 'Akses provider AI ditolak. Minta admin memeriksa izin akun API.',
        failure:{code:'provider_failure'} },
    },
  };
  const teks = pesanErrorChat(err);
  assert.match(teks, /Minta admin memeriksa izin akun API/);
  assert.doesNotMatch(teks, /ubah kalimat|ubah prompt/i);
  assert.equal(kategoriErrorChat(err), 'provider_failure');
});
test('whole-request deadline keeps its reason distinct from SQL timeout',()=>{
  const detail='Permintaan melebihi batas waktu keseluruhan (300 detik). Proses dihentikan.';
  assert.equal(pesanErrorChat({response:{status:504,data:{detail}}}),detail);
  assert.doesNotMatch(pesanErrorChat({response:{status:504,data:{detail}}}),/persempit/);
});

test('aliran putus: dibedakan dari tidak dapat terhubung', () => {
  const tanpaAkhir = new Error('stream berakhir tanpa jawaban akhir');
  assert.equal(aliranPutusSebelumSelesai(tanpaAkhir, false), true);
  assert.equal(aliranPutusSebelumSelesai(new SyntaxError('Unexpected token'), false), true);
  assert.equal(aliranPutusSebelumSelesai(new TypeError('network error'), true), true);
  // tidak pernah ada event: fetch gagal tersambung
  assert.equal(aliranPutusSebelumSelesai(new TypeError('Failed to fetch'), false), false);
  // galat HTTP, pembatalan, dan nilai bukan objek bukan "putus"
  assert.equal(aliranPutusSebelumSelesai({ response: { status: 500, data: {} } }, true), false);
  assert.equal(aliranPutusSebelumSelesai(Object.assign(new Error('x'), { name: 'AbortError' }), true), false);
  assert.equal(aliranPutusSebelumSelesai(null, true), false);
  assert.equal(aliranPutusSebelumSelesai('teks', true), false);
});

test('pesanErrorChat: galat bertanda putus mengajak kirim ulang, tanpa tanda tetap tidak dapat terhubung', () => {
  const putus = Object.assign(new Error('stream berakhir tanpa jawaban akhir'), { putusSebelumSelesai: true });
  assert.match(pesanErrorChat(putus), /terputus sebelum selesai.*kirim ulang/);
  assert.doesNotMatch(pesanErrorChat(putus), /Tidak dapat terhubung/);
  assert.match(pesanErrorChat(new TypeError('Failed to fetch')), /Tidak dapat terhubung/);
  // tanda tidak mengalahkan galat HTTP yang punya status
  assert.match(pesanErrorChat({ response: { status: 409, data: { detail: 'Cabang belum siap.' } }, putusSebelumSelesai: true }), /Cabang belum siap/);
});
