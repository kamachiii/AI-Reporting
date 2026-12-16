import test from 'node:test';
import assert from 'node:assert/strict';
import {
  pilihTabAktif,
  deteksiRincianTransaksi,
  tampilanAktif,
  grafikBermakna,
  labelJumlahTab,
  isDummySqlResponse,
  isJawabanPercakapan,
  teksMentahPercakapan,
  susunTsvTabel,
  susunEksporMulti,
  susunEksporTunggal,
  pesanGalatEkspor,
} from '../src/utils/kartuJawaban.js';

test('tab aktif: >= 2 tab memakai pilihan pengguna (indeks liar jatuh ke tab pertama), satu tab langsung, tanpa tab jatuh ke jawaban', () => {
  const a = { id: 'a' };
  const b = { id: 'b' };
  assert.equal(pilihTabAktif({ isMultiTab: true, validTabs: [a, b], activeDomainTab: 1, answer: {} }), b);
  assert.equal(pilihTabAktif({ isMultiTab: true, validTabs: [a, b], activeDomainTab: 5, answer: {} }), a);
  assert.equal(pilihTabAktif({ isMultiTab: false, validTabs: [b], activeDomainTab: 0, answer: {} }), b);
  const mentah = { id: 'mentah', tabs: [{ id: 'pertama' }] };
  assert.equal(pilihTabAktif({ isMultiTab: false, validTabs: [], activeDomainTab: 0, answer: mentah }), mentah.tabs[0]);
  const polos = { id: 'polos' };
  assert.equal(pilihTabAktif({ isMultiTab: false, validTabs: [], activeDomainTab: 0, answer: polos }), polos);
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

test('tampilan aktif: tanpa grafik cocok selalu tabel; pilihan pengguna menang; bawaan mengikuti shouldDefaultChart', () => {
  assert.equal(tampilanAktif({ cocok: false, shouldDefaultChart: true }, 'chart'), 'table');
  assert.equal(tampilanAktif({ cocok: true, shouldDefaultChart: true }, null), 'hybrid');
  assert.equal(tampilanAktif({ cocok: true, shouldDefaultChart: false }, null), 'table');
  assert.equal(tampilanAktif({ cocok: true, shouldDefaultChart: true }, 'table'), 'table');
  assert.equal(tampilanAktif({ cocok: true, shouldDefaultChart: false }, 'chart'), 'chart');
});

test('grafik bermakna: hasil satu baris dengan kurang dari dua titik data tidak ditawarkan grafik, selain itu tidak berubah', () => {
  const satuTitik = { cocok: true, shouldDefaultChart: false, chartData: [{ dealer: 'A', unit: 5 }] };
  assert.deepEqual(grafikBermakna(satuTitik, 1), { cocok: false, shouldDefaultChart: false });
  assert.deepEqual(grafikBermakna({ cocok: true, shouldDefaultChart: true, chartData: [] }, 1), { cocok: false, shouldDefaultChart: false });
  // satu baris yang menghasilkan beberapa titik (matriks bulan lebar) tetap ditawarkan
  const duaTitik = { cocok: true, shouldDefaultChart: true, chartData: [{ b: 1 }, { b: 2 }] };
  assert.equal(grafikBermakna(duaTitik, 1), duaTitik);
  // beberapa baris yang diringkas menjadi satu titik dengan beberapa deret (mis. satu entitas, dua tahun) tetap ditawarkan
  assert.equal(grafikBermakna(satuTitik, 2), satuTitik);
  const tidakCocok = { cocok: false, shouldDefaultChart: false, reason: 'angka terlalu presisi' };
  assert.equal(grafikBermakna(tidakCocok, 1), tidakCocok);
  // bentuk tanpa chartData tidak diputuskan di sini
  const tanpaData = { cocok: true, shouldDefaultChart: true };
  assert.equal(grafikBermakna(tanpaData, 1), tanpaData);
});

test('label jumlah tab: angka biasa, atau "tampil / total" berformat Indonesia bila terpotong', () => {
  assert.equal(labelJumlahTab({ rows: [1, 2, 3] }), 3);
  assert.equal(labelJumlahTab({ row_count: 7, rows: [1] }), 7);
  assert.equal(labelJumlahTab({}), 0);
  assert.equal(labelJumlahTab({ row_count: 500, total_full_count: 1234 }), '500 / 1.234');
  assert.equal(labelJumlahTab({ row_count: 500, total_full_count: 500 }), 500);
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

test('badan ekspor multi-sheet memuat satu lembar per tab dan nama bawaan', () => {
  const tabs = [
    { id: 1, title: 'Unit', rows: [[1]], columns: ['x'], sql: 'S1' },
    { id: 2, label: 'Servis' },
  ];
  const badan = susunEksporMulti({
    branchCode: 'B1', question: '', answer: { query_id: 9, conversation_id: 'c' },
    validTabs: tabs, activeRows: [[1]], activeColumns: ['x'], activeSql: 'S1',
  });
  assert.deepEqual(badan, {
    branchCode: 'B1',
    question: 'Laporan Multi-Divisi',
    tabName: 'Multi-Divisi',
    rows: [[1]],
    columns: ['x'],
    sql: 'S1',
    tabs: [
      { tab_name: 'Unit', rows: [[1]], columns: ['x'], sql: 'S1', id: 1 },
      { tab_name: 'Servis', rows: [], columns: [], sql: '', id: 2 },
    ],
    queryId: 9,
    conversationId: 'c',
  });
  assert.equal(susunEksporMulti({ branchCode: 'B', question: 'Q', answer: { question: 'A' }, validTabs: [], activeRows: [], activeColumns: [], activeSql: '' }).question, 'Q');
  assert.equal(susunEksporMulti({ branchCode: 'B', question: '', answer: { question: 'A' }, validTabs: [], activeRows: [], activeColumns: [], activeSql: '' }).question, 'A');
});

test('badan ekspor tunggal memakai label tab, id tab, dan pertanyaan bawaan', () => {
  const badan = susunEksporTunggal({
    branchCode: 'B1', question: '', answer: { query_id: 3 },
    currentTab: { id: 't', label: 'Label', title: 'Judul' }, activeRows: [[1]], activeColumns: ['x'], activeSql: 'S',
  });
  assert.deepEqual(badan, {
    branchCode: 'B1',
    question: 'Laporan Data Dealer',
    tabName: 'Label',
    tabId: 't',
    rows: [[1]],
    columns: ['x'],
    sql: 'S',
    queryId: 3,
    conversationId: undefined,
  });
  const tanpaTab = susunEksporTunggal({
    branchCode: 'B1', question: 'Q', answer: {}, currentTab: null, activeRows: [], activeColumns: [], activeSql: '',
  });
  assert.equal(tanpaTab.tabName, null);
  assert.equal(tanpaTab.tabId, undefined);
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
