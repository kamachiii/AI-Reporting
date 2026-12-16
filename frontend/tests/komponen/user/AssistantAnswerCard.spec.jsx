// Kartu jawaban data: narasi, KPI, grafik/tabel, ekspor, penjelasan naratif, jawaban parsial, dan jawaban percakapan.
// Dirender langsung dengan fixture jawaban; hanya jaringan (ekspor/penjelasan) yang dipalsukan lewat MSW.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import toast from 'react-hot-toast';
import AssistantAnswerCard from '../../../src/components/User/AssistantAnswerCard';
import { server, http, HttpResponse, API, rekam } from '../server.js';
import { jawabanTabel, jawabanPercakapan } from './bantuChat.jsx';

// Recharts berat di jsdom dan tidak menjadi bagian yang diuji di sini: cukup bukti kartu meneruskan data grafik.
vi.mock('../../../src/components/User/AnalyticsChart', () => ({
  default: ({ config, type }) => <div data-testid="grafik-stub" data-tipe={type}>{config.chartData.length} titik data</div>,
}));

const tren = (tambahan = {}) => jawabanTabel({
  columns: ['bulan', 'total_unit'], rows: [['2025-01', 10], ['2025-02', 12], ['2025-03', 9]], ...tambahan,
});

function renderKartu(answer, props = {}) {
  const pengguna = userEvent.setup();
  const onAsk = vi.fn();
  render(<AssistantAnswerCard answer={answer} question="Berapa total penjualan unit per dealer?" branchCode="TST_01" onAsk={onAsk} {...props} />);
  return { pengguna, onAsk };
}

// Grafik baru dimuat saat bagiannya terlihat; di tes ini bagian itu dianggap langsung terlihat.
function grafikLangsungTerlihat() {
  vi.stubGlobal('IntersectionObserver', class {
    constructor(panggil) { this.panggil = panggil; }
    observe() { this.panggil([{ isIntersecting: true }]); }
    disconnect() {} unobserve() {}
  });
}

afterEach(() => { vi.unstubAllGlobals(); delete URL.createObjectURL; });

describe('AssistantAnswerCard: jawaban data', () => {
  it('menampilkan narasi (tanpa penanda markdown), KPI, tabel hasil, dan durasi', () => {
    renderKartu(jawabanTabel());
    expect(screen.getByText(/Total penjualan unit tahun 2025 adalah/)).toBeInTheDocument();
    expect(screen.getByText('120 unit').tagName).toBe('STRONG');
    expect(screen.getByText('Indikator Kinerja Utama (KPI)')).toBeInTheDocument();
    expect(screen.getByText('Dealer Utara', { selector: 'td' })).toBeInTheDocument();
    const tabel = screen.getByRole('table');
    expect(within(tabel).getAllByRole('columnheader').map((th) => th.textContent)).toEqual(['Dealer', 'Total Unit']);
    expect(within(tabel).getAllByRole('row')).toHaveLength(4);
    expect(screen.getByText('Menampilkan 1–3 dari 3 data')).toBeInTheDocument();
    expect(screen.getByText('1,5 detik')).toBeInTheDocument();
  });

  it('mengurutkan tabel saat judul kolom diklik', async () => {
    const { pengguna } = renderKartu(jawabanTabel());
    const urutan = () => within(screen.getByRole('table')).getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[0].textContent);
    expect(urutan()).toEqual(['Dealer Utara', 'Dealer Selatan', 'Dealer Timur']);
    await pengguna.click(screen.getByRole('button', { name: /Total Unit/ }));
    expect(urutan()).toEqual(['Dealer Timur', 'Dealer Selatan', 'Dealer Utara']);
  });

  it('jawaban tanpa baris menampilkan keadaan kosong, bukan tabel', () => {
    renderKartu(jawabanTabel({ rows: [], row_count: 0 }));
    expect(screen.getByText('Tidak ada data')).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });

  it('hasil terpotong diberi peringatan dan banner pratinjau', () => {
    renderKartu(jawabanTabel({ truncated: true, row_count: 500 }));
    expect(screen.getByText(/Hasil dipotong pada 500 baris/)).toBeInTheDocument();
    expect(screen.getByTestId('preview-alert-banner')).toHaveTextContent('Menampilkan pratinjau 3 data transaksi pertama');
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
    expect(screen.queryByText('Indikator Kinerja Utama (KPI)')).not.toBeInTheDocument();
  });
});

describe('AssistantAnswerCard: grafik', () => {
  it('data tren bulanan dibuka sebagai kombinasi grafik dan tabel, bisa pindah ke grafik saja atau tabel saja', async () => {
    grafikLangsungTerlihat();
    const { pengguna } = renderKartu(tren());
    expect(screen.getByText('Dinamika Tren Berdasarkan Bulan')).toBeInTheDocument();
    expect(screen.getByText('3 data point')).toBeInTheDocument();
    const grafik = await screen.findByTestId('grafik-stub');
    expect(grafik).toHaveTextContent('3 titik data');
    expect(screen.getByText('Januari 2025', { selector: 'td' })).toBeInTheDocument();

    await pengguna.click(screen.getByRole('button', { name: 'Tabel' }));
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(grafik.closest('[aria-hidden="true"]')).not.toBeNull(); // grafik disembunyikan, tetap terpasang

    await pengguna.click(screen.getByRole('button', { name: 'Grafik' }));
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(grafik.closest('[aria-hidden="true"]')).toBeNull();

    await pengguna.click(screen.getByRole('button', { name: 'Kombinasi' }));
    expect(screen.getByRole('table')).toBeInTheDocument();
  });

  it('grafik sederhana memakai batang bawaan dan bisa diganti ke garis', async () => {
    grafikLangsungTerlihat();
    const { pengguna } = renderKartu(tren());
    expect(await screen.findByTestId('grafik-stub')).toHaveAttribute('data-tipe', 'bar');
    await pengguna.click(screen.getByTitle('Grafik Garis Tren (Line)'));
    expect(screen.getByTestId('grafik-stub')).toHaveAttribute('data-tipe', 'line');
  });

  it('sebelum bagian grafik terlihat hanya ada penanda, tanpa memuat grafik', () => {
    renderKartu(tren());
    expect(screen.getByText('Grafik tersedia saat bagian ini dibuka.')).toBeInTheDocument();
    expect(screen.queryByTestId('grafik-stub')).not.toBeInTheDocument();
  });

  it('satu baris data: tabel saja, tanpa pemilih tampilan/grafik dan tanpa grafik satu titik', () => {
    grafikLangsungTerlihat();
    renderKartu(jawabanTabel({ rows: [['Dealer Utara', 50]], row_count: 1 }));
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Kombinasi' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Grafik' })).not.toBeInTheDocument();
    expect(screen.queryByTitle('Grafik Batang (Bar)')).not.toBeInTheDocument();
    expect(screen.queryByTestId('grafik-stub')).not.toBeInTheDocument();
  });

  it('beberapa baris yang diringkas menjadi satu kelompok dengan dua deret (satu model, dua tahun) tetap punya pemilih dan grafik', async () => {
    grafikLangsungTerlihat();
    renderKartu(jawabanTabel({
      columns: ['model', 'tahun', 'total_unit'], rows: [['HR-V', 2024, 5], ['HR-V', 2025, 7]], row_count: 2,
      column_metadata: { model: { kind: 'dimension', dimension_role: 'entity_name' } },
    }));
    expect(screen.getByRole('button', { name: 'Kombinasi' })).toBeInTheDocument();
    expect(await screen.findByTestId('grafik-stub')).toHaveTextContent('1 titik data');
  });

  it('satu baris lebar (satu entitas, beberapa bulan) tetap punya grafik karena titiknya lebih dari satu', async () => {
    grafikLangsungTerlihat();
    renderKartu(jawabanTabel({
      columns: ['model', 'tahun', 'januari', 'februari'], rows: [['HR-V 1.5', 2025, 7, 3]], row_count: 1,
      column_metadata: { model: { kind: 'dimension', dimension_role: 'entity_name' }, tahun: { kind: 'dimension', period_unit: 'year' },
        januari: { kind: 'quantity', period_pivot: { month: 1, metric_key: 'unit' } }, februari: { kind: 'quantity', period_pivot: { month: 2, metric_key: 'unit' } } },
    }));
    expect(screen.getByRole('button', { name: 'Kombinasi' })).toBeInTheDocument();
    expect(await screen.findByTestId('grafik-stub')).toHaveTextContent('2 titik data');
  });
});

describe('AssistantAnswerCard: salin dan ekspor', () => {
  it('Salin Tabel menaruh data tabel (tab-terpisah) di clipboard', async () => {
    const { pengguna } = renderKartu(jawabanTabel());
    await pengguna.click(screen.getByRole('button', { name: /Salin Tabel/ }));
    expect(await navigator.clipboard.readText()).toBe('Dealer\tTotal Unit\nDealer Utara\t50\nDealer Selatan\t40\nDealer Timur\t30');
    expect(screen.getByText('Tersalin!')).toBeInTheDocument();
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

  it('galat server saat ekspor tidak merusak kartu', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {}); // komponen mencatat galat ekspor ke konsol
    server.use(http.post(`${API}/chat/export-excel`, () => HttpResponse.json({ detail: 'Ekspor ditolak' }, { status: 400 })));
    const { pengguna } = renderKartu(jawabanTabel());
    await pengguna.click(screen.getByRole('button', { name: /Unduh Excel/ }));
    await waitFor(() => expect(screen.getByRole('button', { name: /Unduh Excel/ })).toBeEnabled());
    expect(screen.getByRole('table')).toBeInTheDocument();
  });
});

describe('AssistantAnswerCard: analisis naratif sesuai permintaan', () => {
  it('tombol hanya ada bila jawaban mengizinkan penjelasan, dan hasilnya menggantikan tombol', async () => {
    renderKartu(jawabanTabel());
    expect(screen.queryByRole('button', { name: 'Analisis Naratif Eksekutif' })).not.toBeInTheDocument();
  });

  it('meminta penjelasan dengan rujukan jawaban lalu menampilkan narasinya', async () => {
    const dicatat = rekam('post', '/chat/explain', { narasi: 'Penjualan terkonsentrasi di Dealer Utara.' });
    const { pengguna } = renderKartu(jawabanTabel({ allow_explain: true }));
    await pengguna.click(screen.getByRole('button', { name: 'Analisis Naratif Eksekutif' }));
    expect(await screen.findByText('Analisis Eksekutif Data')).toBeInTheDocument();
    expect(screen.getByText('Penjualan terkonsentrasi di Dealer Utara.')).toBeInTheDocument();
    expect(dicatat[0].badan).toEqual({ branch_code: 'TST_01', query_id: 'q-100', conversation_id: 55, tab_id: null });
    expect(screen.queryByRole('button', { name: 'Analisis Naratif Eksekutif' })).not.toBeInTheDocument();
  });

  it('gagal meminta penjelasan: tombol kembali aktif untuk dicoba lagi', async () => {
    server.use(http.post(`${API}/chat/explain`, () => HttpResponse.json({ detail: 'Layanan sibuk' }, { status: 503 })));
    const { pengguna } = renderKartu(jawabanTabel({ allow_explain: true }));
    await pengguna.click(screen.getByRole('button', { name: 'Analisis Naratif Eksekutif' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Analisis Naratif Eksekutif' })).toBeEnabled());
    expect(screen.queryByText('Analisis Eksekutif Data')).not.toBeInTheDocument();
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
  it('tanpa API papan klip (konteks tidak aman): pesan galat sopan, bukan TypeError, dan tidak ada tanda "Tersalin!"', async () => {
    const galat = vi.spyOn(toast, 'error').mockImplementation(() => '');
    const { pengguna } = renderKartu(jawabanTabel());
    const asli = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
    try {
      await pengguna.click(screen.getByRole('button', { name: /Salin Tabel/ }));
    } finally {
      if (asli) Object.defineProperty(navigator, 'clipboard', asli); else delete navigator.clipboard;
    }
    expect(galat).toHaveBeenCalledTimes(1);
    expect(galat.mock.calls[0][0]).toMatch(/tidak mendukung penyalinan/);
    expect(screen.queryByText('Tersalin!')).not.toBeInTheDocument();
  });

  it('penghitung waktu "Tersalin!" dibersihkan saat kartu dilepas', async () => {
    const setSpy = vi.spyOn(globalThis, 'setTimeout');
    const clearSpy = vi.spyOn(globalThis, 'clearTimeout');
    const pengguna = userEvent.setup();
    const { unmount } = render(<AssistantAnswerCard answer={jawabanTabel()} question="q" branchCode="TST_01" onAsk={vi.fn()} />);
    await pengguna.click(screen.getByRole('button', { name: /Salin Tabel/ }));
    expect(await screen.findByText('Tersalin!')).toBeInTheDocument();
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
    await pengguna.click(screen.getByRole('button', { name: /Salin Tabel/ }));
    await screen.findByText('Tersalin!');
    await pengguna.click(screen.getByTitle(/Salin seluruh data tabel/));
    const id2000 = setSpy.mock.calls.map((c, i) => (c[1] === 2000 ? setSpy.mock.results[i].value : null)).filter((v) => v !== null);
    expect(id2000).toHaveLength(2);
    expect(clearSpy).toHaveBeenCalledWith(id2000[0]);
  });
});
