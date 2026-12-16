import test from 'node:test';
import assert from 'node:assert/strict';
import {
  pilihTabAktif,
  deteksiRincianTransaksi,
  isDummySqlResponse,
  isJawabanPercakapan,
  teksMentahPercakapan,
  susunTsvTabel,
  pesanGalatEkspor,
} from '../src/utils/kartuJawaban.js';

test('tab aktif: satu-satunya tab berisi dipakai, tanpa itu tab pertama, tanpa tab jatuh ke jawaban', () => {
  const b = { id: 'b' };
  assert.equal(pilihTabAktif({ validTabs: [b], answer: {} }), b);
  const mentah = { id: 'mentah', tabs: [{ id: 'pertama' }] };
  assert.equal(pilihTabAktif({ validTabs: [], answer: mentah }), mentah.tabs[0]);
  const polos = { id: 'polos' };
  assert.equal(pilihTabAktif({ validTabs: [], answer: polos }), polos);
});

test('rincian transaksi: dari judul, dari total penuh yang melebihi baris tampil, atau dari kolom nomor tanpa agregat', () => {
  const dasar = { title: 'Ringkasan', label: '', totalFullCount: 0, jumlahBaris: 10, columns: ['bulan', 'total_unit'] };
  assert.equal(deteksiRincianTransaksi(dasar), false);
  assert.equal(deteksiRincianTransaksi({ ...dasar, title: 'Rincian Faktur' }), true);
  assert.equal(deteksiRincianTransaksi({ ...dasar, title: '', label: 'Detail unit' }), true);
  assert.equal(deteksiRincianTransaksi({ ...dasar, totalFullCount: 11 }), true);
  assert.equal(deteksiRincianTransaksi({ ...dasar, totalFullCount: 10 }), false);
  assert.equal(deteksiRincianTransaksi({ ...dasar, columns: ['Nomor', 'tgl'] }), true);
  assert.equal(deteksiRincianTransaksi({ ...dasar, columns: ['nomor', 'jumlah_unit'] }), false);
  assert.equal(deteksiRincianTransaksi({ ...dasar, columns: [] }), false);
});

test('jawaban percakapan dikenali dari penanda backend atau hasil SQL basa-basi satu kolom', () => {
  assert.equal(isDummySqlResponse(['Pesan']), true);
  assert.equal(isDummySqlResponse(['greeting']), true);
  assert.equal(isDummySqlResponse(['pesan', 'x']), false);
  assert.equal(isDummySqlResponse([]), false);
  assert.equal(isJawabanPercakapan({}, ['bulan']), false);
  assert.equal(isJawabanPercakapan({ is_conversational_text: true }, []), true);
  assert.equal(isJawabanPercakapan({ source: 'audit_verification' }, []), true);
  assert.equal(isJawabanPercakapan({ metode: 'conversational_guide' }, []), true);
  assert.equal(isJawabanPercakapan({ metode: 'sql' }, ['message']), true);
  assert.equal(isJawabanPercakapan(null, ['bulan']), false);
});

test('teks percakapan: ringkasan biasa, pesan dari pola "Ditemukan N baris", pesan dari baris hasil, emoji dibuang', () => {
  assert.equal(teksMentahPercakapan({ ringkasan: '  Halo  ' }, [], []), 'Halo');
  assert.equal(teksMentahPercakapan({}, [], []), '');
  assert.equal(teksMentahPercakapan({ ringkasan: 'Ditemukan 1 baris hasil (pesan: Selamat pagi).' }, [], ['pesan']), 'Selamat pagi');
  assert.equal(teksMentahPercakapan({ ringkasan: 'x' }, [['Ada yang bisa dibantu?']], ['pesan']), 'Ada yang bisa dibantu?');
  assert.equal(teksMentahPercakapan({ ringkasan: 'x' }, [{ pesan: 'Dari objek' }], ['pesan']), 'Dari objek');
  assert.equal(teksMentahPercakapan({ ringkasan: 'x' }, [[42]], ['pesan']), 'x');
  assert.equal(teksMentahPercakapan({ ringkasan: 'x' }, [['dari baris']], ['bulan']), 'x');
  assert.equal(teksMentahPercakapan({ ringkasan: 'Siap \u{1F600} bantu' }, [], []), 'Siap  bantu');
});

test('TSV: judul, sel kosong, tanggal terformat, baris objek dan baris larik', () => {
  const formatHeader = (c) => `H:${c}`;
  const formatTanggalWaktu = (v) => (v === '2025-01-02' ? '02 Jan 2025' : null);
  const kolom = ['dealer', 'tgl', 'unit'];
  const tsv = susunTsvTabel(kolom, [
    { dealer: 'A', tgl: '2025-01-02', unit: 5 },
    ['B', null, 0],
  ], { formatHeader, formatTanggalWaktu });
  assert.equal(tsv, 'H:dealer\tH:tgl\tH:unit\nA\t02 Jan 2025\t5\nB\t\t0');
});

test('pesan galat ekspor: detail teks, daftar, objek, Blob JSON, Blob rusak, pesan Error, dan bawaan', async () => {
  assert.equal(await pesanGalatEkspor({ response: { data: { detail: 'Terlalu besar' } } }), 'Terlalu besar');
  assert.equal(await pesanGalatEkspor({ response: { data: { detail: ['a', { msg: 'b' }, { x: 1 }] } } }), 'a, b, {"x":1}');
  assert.equal(await pesanGalatEkspor({ response: { data: { message: { k: 'v' } } } }), '{"k":"v"}');
  assert.equal(await pesanGalatEkspor({ response: { data: new Blob([JSON.stringify({ detail: 'Dari blob' })]) } }), 'Dari blob');
  const diam = console.warn;
  console.warn = () => {};
  try {
    assert.equal(await pesanGalatEkspor({ response: { data: new Blob(['bukan json']) } }), 'Gagal mengekspor file Excel');
  } finally {
    console.warn = diam;
  }
  assert.equal(await pesanGalatEkspor({ message: 'Network Error' }), 'Network Error');
  assert.equal(await pesanGalatEkspor({ response: { data: { detail: 5 } } }), 'Gagal mengekspor file Excel');
  assert.equal(await pesanGalatEkspor({}), 'Gagal mengekspor file Excel');
});
