// Kartu jawaban data: narasi, satu blok hasil (grafik/tabel), ekspor dan salin, jawaban beberapa hasil, jawaban parsial,
// dan jawaban percakapan. Dirender langsung dengan fixture jawaban; hanya jaringan (ekspor) yang dipalsukan lewat MSW.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import toast from 'react-hot-toast';
import AssistantAnswerCard from '../../../src/components/User/AssistantAnswerCard';
import { server, http, HttpResponse, API, rekam } from '../server.js';
import { jawabanTabel, jawabanPercakapan, jawabanDuaBlok } from './bantuChat.jsx';

// Recharts tidak diukur jsdom dan bukan bagian yang diuji di sini: cukup bukti kartu meneruskan data grafik.
vi.mock('../../../src/components/User/blok/GrafikBlok', () => ({
  default: ({ data, ringkasLabel }) => <div role="img" aria-label={ringkasLabel}>{data.length} titik data</div>,
}));

const METRIK = { total_unit: { kind: 'quantity', label: 'Total Unit' } };
const tren = (tambahan = {}) => jawabanTabel({
  columns: ['bulan', 'total_unit'], rows: [['2025-01', 10], ['2025-02', 12], ['2025-03', 9]], column_metadata: METRIK, ...tambahan,
});

function renderKartu(answer, props = {}) {
  const pengguna = userEvent.setup();
  const onAsk = vi.fn();
  render(<AssistantAnswerCard answer={answer} question="Berapa total penjualan unit per dealer?" branchCode="TST_01" onAsk={onAsk} {...props} />);
  return { pengguna, onAsk };
}

afterEach(() => { vi.unstubAllGlobals(); delete URL.createObjectURL; });

describe('AssistantAnswerCard: jawaban data', () => {
  it('menampilkan narasi (tanpa penanda markdown), satu blok tabel tanpa judul, dan durasi', () => {
    renderKartu(jawabanTabel());
    expect(screen.getByText(/Total penjualan unit tahun 2025 adalah/)).toBeInTheDocument();
    expect(screen.getByText('120 unit').tagName).toBe('STRONG');
    expect(screen.queryByText('Indikator Kinerja Utama (KPI)')).not.toBeInTheDocument();
    expect(screen.getByText('Dealer Utara', { selector: 'td' })).toBeInTheDocument();
    const tabel = screen.getByRole('table');
    expect(within(tabel).getAllByRole('columnheader').map((th) => th.textContent)).toEqual(['Dealer', 'Total Unit']);
    expect(within(tabel).getAllByRole('row')).toHaveLength(4);
    expect(screen.queryByRole('heading', { level: 3 })).not.toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Hasil' })).toBeInTheDocument();
    expect(screen.getByText('1,5 detik')).toBeInTheDocument();
  });

  it('jawaban tanpa baris menampilkan keadaan kosong, bukan tabel', () => {
    renderKartu(jawabanTabel({ rows: [], row_count: 0 }));
    expect(screen.getByText('Tidak ada data')).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });

  it('hasil terpotong diberi catatan batas baris', () => {
    renderKartu(jawabanTabel({ truncated: true, row_count: 500 }));
    expect(screen.getByText(/Hasil dibatasi 500 baris/)).toBeInTheDocument();
  });

  it('total penuh yang melebihi baris tampil dijelaskan sebagai pratinjau', () => {
    renderKartu(jawabanTabel({ total_full_count: 1200 }));
    expect(screen.getByTestId('catatan-pratinjau')).toHaveTextContent('Menampilkan 3 dari 1.200 data');
  });

  it('tanggal lengkap tampil sebagai tanggalnya, bukan bulannya', () => {
    renderKartu(jawabanTabel({
      columns: ['tanggal', 'nomor', 'omzet'], rows: [['2026-06-10', 'UF-1', 490000000], ['2026-06-29', 'UF-2', 175000000]],
      column_metadata: { omzet: { kind: 'money', label: 'Omzet Penjualan' } },
    }));
    expect(screen.getByText('10 Jun 2026', { selector: 'td' })).toBeInTheDocument();
    expect(screen.getByText('29 Jun 2026', { selector: 'td' })).toBeInTheDocument();
    expect(screen.getByTitle('Rp 490.000.000')).toHaveTextContent('Rp 490 Juta');
  });

  it('ringkasan pemakaian AI tampil bila jawaban membawa usage', () => {
    renderKartu(jawabanTabel({ usage: { calls: 2, reported_tokens: { total: 1200, input: 1000, output: 200 }, usage_complete: true, costs: [] } }));
    expect(screen.getByText('Pemakaian dan sumber data')).toBeInTheDocument();
    expect(screen.getByText(/1\.200 token provider · 2 panggilan AI/)).toBeInTheDocument();
  });

  it('jawaban yang belum selesai karena penyedia AI gagal memberi catatan, bukan narasi', () => {
    renderKartu(jawabanTabel({
      answer_completion: { origin: 'current_request', data_available: true, answer_complete: false, narrative_complete: false, cleanup_completed: true, reason: 'provider_failure_after_sql' },
    }));
    expect(screen.getByRole('status')).toHaveTextContent('Data berhasil diambil, tetapi AI gagal menyelesaikan jawaban');
    expect(screen.queryByText(/Total penjualan unit tahun 2025 adalah/)).not.toBeInTheDocument();
  });

  it('tidak ada tombol analisis naratif, juga bila jawaban lama masih membawa allow_explain', () => {
    renderKartu(jawabanTabel({ allow_explain: true }));
    expect(screen.queryByRole('button', { name: /Analisis/ })).not.toBeInTheDocument();
  });
});

describe('AssistantAnswerCard: grafik dan hasil satu baris', () => {
  it('data tren bulanan tampil sebagai grafik di samping tabelnya', async () => {
    renderKartu(tren());
    expect(await screen.findByRole('img', { name: /Grafik Total Unit per bulan/ })).toHaveTextContent('3 titik data');
    expect(screen.getByRole('table')).toBeInTheDocument();
  });

  it('tidak ada pemilih tampilan lagi: grafik dan tabel selalu berdampingan', async () => {
    renderKartu(tren());
    await screen.findByRole('img');
    for (const nama of ['Kombinasi', 'Grafik', 'Tabel']) {
      expect(screen.queryByRole('button', { name: nama })).not.toBeInTheDocument();
    }
  });

  it('satu baris data: kartu angka berlabel (termasuk nama dealernya), tanpa tabel dan tanpa grafik satu titik', () => {
    renderKartu(jawabanTabel({ rows: [['Dealer Utara', 50]], row_count: 1, column_metadata: METRIK }));
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    expect(screen.getByText('Dealer')).toBeInTheDocument();
    expect(screen.getByText('Dealer Utara')).toBeInTheDocument();
    expect(screen.getByText('Total Unit')).toBeInTheDocument();
    expect(screen.getByText('50')).toBeInTheDocument();
  });

  it('daftar transaksi (rincian) tidak digrafikkan walau punya angka', () => {
    renderKartu(jawabanTabel({
      columns: ['nomor', 'omzet'], rows: [['UF-1', 100], ['UF-2', 200]], row_count: 2, column_metadata: { omzet: { kind: 'money' } },
    }));
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });
});

describe('AssistantAnswerCard: salin dan ekspor', () => {
  it('Salin menaruh data tabel (tab-terpisah) di clipboard', async () => {
    const { pengguna } = renderKartu(jawabanTabel());
    await pengguna.click(screen.getByRole('button', { name: 'Salin' }));
    expect(await navigator.clipboard.readText()).toBe('Dealer\tTotal Unit\nDealer Utara\t50\nDealer Selatan\t40\nDealer Timur\t30');
    expect(screen.getByText('Tersalin')).toBeInTheDocument();
  });

  it('Unduh Excel jawaban tersimpan hanya mengirim rujukan jawaban (server mengambil data auditnya)', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:uji');
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    const dicatat = rekam('post', '/chat/export-excel', { ok: true });
    const { pengguna } = renderKartu(jawabanTabel());
    await pengguna.click(screen.getByRole('button', { name: /Unduh Excel/ }));
    await waitFor(() => expect(dicatat).toHaveLength(1));
    expect(dicatat[0].csrf).toBe('csrf-uji');
    expect(dicatat[0].badan).toEqual({ branch_code: 'TST_01', query_id: 'q-100', conversation_id: 55 });
    await waitFor(() => expect(URL.createObjectURL).toHaveBeenCalled());
  });

  it('Unduh Excel jawaban tanpa rujukan mengirim pertanyaan, kolom, baris, dan SQL', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:uji');
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    const dicatat = rekam('post', '/chat/export-excel', { ok: true });
    const { pengguna } = renderKartu(jawabanTabel({ query_id: undefined, conversation_id: undefined }));
    await pengguna.click(screen.getByRole('button', { name: /Unduh Excel/ }));
    await waitFor(() => expect(dicatat).toHaveLength(1));
    expect(dicatat[0].badan).toMatchObject({
      branch_code: 'TST_01', question: 'Berapa total penjualan unit per dealer?',
      columns: ['dealer', 'total_unit'], rows: [['Dealer Utara', 50], ['Dealer Selatan', 40], ['Dealer Timur', 30]],
      sql: 'SELECT dealer, SUM(unit) AS total_unit FROM penjualan GROUP BY dealer',
    });
  });

  it('galat server saat ekspor tampil sebagai pesan dari server dan tidak merusak kartu', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {}); // komponen mencatat galat ekspor ke konsol
    const galat = vi.spyOn(toast, 'error').mockImplementation(() => '');
    server.use(http.post(`${API}/chat/export-excel`, () => HttpResponse.json({ detail: 'Ekspor ditolak' }, { status: 400 })));
    const { pengguna } = renderKartu(jawabanTabel());
    await pengguna.click(screen.getByRole('button', { name: /Unduh Excel/ }));
    await waitFor(() => expect(galat).toHaveBeenCalledWith('Ekspor ditolak'));
    expect(screen.getByRole('button', { name: /Unduh Excel/ })).toBeEnabled();
    expect(screen.getByRole('table')).toBeInTheDocument();
  });
});

describe('AssistantAnswerCard: jawaban beberapa hasil', () => {
  it('jawaban beberapa blok tampil berurutan sebagai blok bertumpuk', () => {
    renderKartu(jawabanDuaBlok());
    expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Penjualan Mobil', 'Jasa Servis Bengkel']);
  });

  it('jawaban multi-domain lama (tab) tampil sebagai blok, bukan bilah tab', () => {
    const tab = (id, title) => ({ id, title, columns: ['bulan', 'unit'], rows: [['2025-01', 1], ['2025-02', 2]], row_count: 2 });
    renderKartu({ ringkasan: '', is_multi_tab: true, query_id: 'q-300', tabs: [tab('unit', 'Penjualan Mobil'), tab('servis', 'Jasa Servis Bengkel')] });
    expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Penjualan Mobil', 'Jasa Servis Bengkel']);
    expect(screen.queryByRole('tab')).not.toBeInTheDocument();
  });

  it('jawaban beberapa hasil yang parsial tetap membawa catatan statusnya', () => {
    renderKartu({
      ...jawabanDuaBlok(), is_partial: true, partial_reason: 'Sebagian laporan belum selesai.',
      failure: { code: 'partial_result', parts: [{ id: 'servis', title: 'Servis', failure: { code: 'query_timeout', safe_reason: 'Waktu habis.' } }] },
    });
    expect(screen.getByRole('status', { name: 'Status hasil' })).toHaveTextContent('Servis: Waktu habis.');
    expect(screen.getAllByRole('heading', { level: 3 })).toHaveLength(2);
  });
});

describe('AssistantAnswerCard: jawaban parsial', () => {
  it('menampilkan lencana, alasan, dan rincian bagian yang gagal', () => {
    renderKartu(jawabanTabel({
      is_partial: true,
      partial_reason: 'Sebagian laporan belum selesai.',
      failure: { code: 'partial_result', parts: [{ id: 'servis', title: 'Servis', failure: { code: 'query_timeout', safe_reason: 'Waktu habis.' } }] },
    }));
    expect(screen.getByText('Hasil Parsial')).toBeInTheDocument();
    const catatan = screen.getByRole('status', { name: 'Status hasil' });
    expect(catatan).toHaveTextContent('Sebagian laporan belum selesai.');
    expect(catatan).toHaveTextContent('Servis: Waktu habis.');
    expect(screen.getByRole('table')).toBeInTheDocument();
  });

  it('batas langkah memberi tombol Lanjutkan yang bertanya lagi lewat onAsk', async () => {
    const { pengguna, onAsk } = renderKartu(jawabanTabel({ is_partial: true, failure: { code: 'partial_result', cause: 'step_limit_reached' } }));
    await pengguna.click(screen.getByRole('button', { name: 'Lanjutkan pemeriksaan' }));
    expect(onAsk).toHaveBeenCalledWith('Lanjutkan pemeriksaan pertanyaan sebelumnya. Tampilkan bagian yang belum selesai.');
  });
});

describe('AssistantAnswerCard: jawaban percakapan', () => {
  it('menampilkan teks tanpa tabel dan menyembunyikan SQL sampai diminta', async () => {
    const { pengguna } = renderKartu(jawabanPercakapan());
    expect(screen.getByText('Hasil sebelumnya dihitung dari faktur penjualan yang valid.')).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(screen.queryByText('SELECT COUNT(*) FROM faktur WHERE valid')).not.toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: 'Periksa Logika Kueri SQL Audit' }));
    expect(screen.getByText('SELECT COUNT(*) FROM faktur WHERE valid')).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: 'Sembunyikan SQL' }));
    expect(screen.queryByText('SELECT COUNT(*) FROM faktur WHERE valid')).not.toBeInTheDocument();
  });

  it('penjelasan hasil sebelumnya diberi label dan tombol SQL yang sesuai', () => {
    renderKartu(jawabanPercakapan({ intent: 'result_explanation' }));
    expect(screen.getByText('Penjelasan hasil sebelumnya')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Lihat SQL hasil yang dirujuk' })).toBeInTheDocument();
  });

  it('SQL yang ditandai tidak ditampilkan tidak mendapat tombol', () => {
    renderKartu(jawabanPercakapan({ sql: '-- SQL tidak ditampilkan' }));
    expect(screen.queryByRole('button', { name: /SQL/ })).not.toBeInTheDocument();
  });

  it('pemeriksaan audit diberi lencana', () => {
    renderKartu(jawabanPercakapan({ source: 'audit_verification' }));
    expect(screen.getByText('Pemeriksaan tercatat')).toBeInTheDocument();
  });

  it('pilihan klarifikasi menjadi tombol bila kartu terakhir, selain itu daftar biasa', async () => {
    const klarifikasi = jawabanPercakapan({ conversation_kind: 'clarification', ringkasan: 'Maksud Anda yang mana?', sql: '', clarification_options: ['Penjualan unit', 'Servis bengkel', 'penjualan unit'] });
    const pilih = vi.fn();
    const { pengguna } = renderKartu(klarifikasi, { onPilihKlarifikasi: pilih });
    expect(screen.getByRole('group').querySelectorAll('button')).toHaveLength(2); // duplikat dibuang
    await pengguna.click(screen.getByRole('button', { name: 'Servis bengkel' }));
    expect(pilih).toHaveBeenCalledWith('Servis bengkel');
  });

  it('klarifikasi lama di riwayat hanya menampilkan pilihan sebagai daftar', () => {
    renderKartu(jawabanPercakapan({ conversation_kind: 'clarification', sql: '', clarification_options: ['Penjualan unit', 'Servis bengkel'] }));
    expect(screen.getByText('Pilihan yang ditawarkan:')).toBeInTheDocument();
    expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual(['Penjualan unit', 'Servis bengkel']);
    expect(screen.queryByRole('button', { name: 'Penjualan unit' })).not.toBeInTheDocument();
  });
});

describe('AssistantAnswerCard: salin tabel', () => {
  it('tanpa API papan klip (konteks tidak aman): pesan galat sopan, bukan TypeError, dan tidak ada tanda "Tersalin"', async () => {
    const galat = vi.spyOn(toast, 'error').mockImplementation(() => '');
    const { pengguna } = renderKartu(jawabanTabel());
    const asli = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
    try {
      await pengguna.click(screen.getByRole('button', { name: 'Salin' }));
    } finally {
      if (asli) Object.defineProperty(navigator, 'clipboard', asli); else delete navigator.clipboard;
    }
    expect(galat).toHaveBeenCalledTimes(1);
    expect(galat.mock.calls[0][0]).toMatch(/tidak mendukung penyalinan/);
    expect(screen.queryByText('Tersalin')).not.toBeInTheDocument();
  });

  it('penghitung waktu "Tersalin" dibersihkan saat kartu dilepas', async () => {
    const setSpy = vi.spyOn(globalThis, 'setTimeout');
    const clearSpy = vi.spyOn(globalThis, 'clearTimeout');
    const pengguna = userEvent.setup();
    const { unmount } = render(<AssistantAnswerCard answer={jawabanTabel()} question="q" branchCode="TST_01" onAsk={vi.fn()} />);
    await pengguna.click(screen.getByRole('button', { name: 'Salin' }));
    expect(await screen.findByText('Tersalin')).toBeInTheDocument();
    const indeks = setSpy.mock.calls.findIndex((panggilan) => panggilan[1] === 2000);
    expect(indeks).toBeGreaterThanOrEqual(0);
    const idTimer = setSpy.mock.results[indeks].value;
    unmount();
    expect(clearSpy).toHaveBeenCalledWith(idTimer);
  });

  it('menyalin dua kali beruntun tidak meninggalkan penghitung waktu lama yang menimpa tanda yang baru', async () => {
    const setSpy = vi.spyOn(globalThis, 'setTimeout');
    const clearSpy = vi.spyOn(globalThis, 'clearTimeout');
    const { pengguna } = renderKartu(jawabanTabel());
    await pengguna.click(screen.getByRole('button', { name: 'Salin' }));
    await screen.findByText('Tersalin');
    await pengguna.click(screen.getByTitle(/Salin seluruh data tabel/));
    const id2000 = setSpy.mock.calls.map((c, i) => (c[1] === 2000 ? setSpy.mock.results[i].value : null)).filter((v) => v !== null);
    expect(id2000).toHaveLength(2);
    expect(clearSpy).toHaveBeenCalledWith(id2000[0]);
  });
});
