// Jawaban beberapa blok (hasil, perbandingan, temuan, dugaan) serta jawaban multi-domain lama (tab) yang dipetakan ke blok.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import BlokJawaban from '../../../src/components/User/BlokJawaban';
import { rekam } from '../server.js';
import { blokDariJawaban } from '../../../src/utils/blokJawaban';

// Recharts tidak diukur jsdom; cukup bukti blok meneruskan judul/seri grafik yang benar.
vi.mock('../../../src/components/User/blok/GrafikBlok', () => ({
  default: ({ data, seri, ringkasLabel }) => <div role="img" aria-label={ringkasLabel} data-seri={seri.map((s) => s.label).join('|')}>{data.length} kelompok</div>,
}));

const meta = { unit: { kind: 'quantity', label: 'Unit Terjual' } };
const blokHasil = (tambahan = {}) => ({
  id: 'b1', type: 'result', title: 'Penjualan Mobil', columns: ['bulan', 'unit'],
  rows: [['2025-01', 10], ['2025-02', 12], ['2025-03', 40]], row_count: 3, ringkasan: 'Naik tipis.', column_metadata: meta, ...tambahan,
});
const blokPerbandingan = () => ({
  id: 'b2', type: 'comparison', title: 'Unit 2024 vs 2025', sides: ['2024', '2025'], keys: ['bulan'], measures: ['unit'],
  columns: ['bulan', 'unit_2024', 'unit_2025', 'selisih_unit', 'persen_unit'],
  rows: [['2025-01', 8, 10, 2, 25], ['2025-02', 10, 12, 2, 20]],
  totals: [{ measure: 'unit', label: 'Unit Terjual', left: 18, right: 22, kind: 'quantity', selisih: 4, persen: 22.2 }],
  column_metadata: { unit_2024: { kind: 'quantity', label: 'Unit Terjual 2024' }, unit_2025: { kind: 'quantity', label: 'Unit Terjual 2025' } },
  ringkasan: '',
});
const jawabanBlok = (blocks, tambahan = {}) => ({
  ringkasan: '', is_multi_block: true, query_id: 'q-200', conversation_id: 56, blocks, ...tambahan,
});

function renderBlok(answer, props = {}) {
  const pengguna = userEvent.setup();
  render(<BlokJawaban answer={answer} question="Bandingkan penjualan" branchCode="TST_01" {...props} />);
  return { pengguna };
}

afterEach(() => { delete URL.createObjectURL; });

describe('BlokJawaban', () => {
  it('menampilkan tiap blok berurutan dengan judul, ringkasan, grafik, dan tabelnya', async () => {
    renderBlok(jawabanBlok([blokHasil(), blokHasil({ id: 'b3', title: 'Jasa Servis Bengkel', ringkasan: '', columns: ['bulan', 'unit'], rows: [['2025-01', 1], ['2025-02', 2]] })]));
    const judul = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent);
    expect(judul).toEqual(['Penjualan Mobil', 'Jasa Servis Bengkel']);
    const blok = screen.getByRole('region', { name: 'Penjualan Mobil' });
    expect(within(blok).getByText('Naik tipis.')).toBeInTheDocument();
    expect(await within(blok).findByRole('img', { name: /Grafik Unit Terjual per bulan/ })).toHaveTextContent('3 kelompok');
    expect(within(blok).getAllByRole('columnheader').map((th) => th.textContent)).toEqual(['Bulan', 'Unit Terjual']);
    expect(within(blok).getAllByRole('row')).toHaveLength(4);
  });

  it('kalimat pembuka beberapa laporan dipecah menjadi butir, penanda teknis dibuang', () => {
    renderBlok(jawabanBlok([blokHasil(), blokPerbandingan()], { ringkasan: 'Ringkasan: Penjualan: naik 20% • Servis: stabil' }));
    expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual(['Penjualan: naik 20%', 'Servis: stabil']);
    expect(screen.getByText('Ringkasan:')).toBeInTheDocument();
  });

  it('ringkasan yang hanya penanda verifikasi tidak ditampilkan sebagai narasi', () => {
    renderBlok(jawabanBlok([blokHasil(), blokPerbandingan()], { ringkasan: 'Query final sudah lolos verifikasi.' }));
    expect(screen.queryByText(/lolos verifikasi/)).not.toBeInTheDocument();
  });

  it('blok satu baris ditampilkan sebagai kartu nilai, bukan tabel', () => {
    renderBlok(jawabanBlok([blokHasil({ rows: [['2025-01', 10]], row_count: 1 }), blokHasil({ id: 'b3', title: 'Lain' })]));
    const blok = screen.getByRole('region', { name: 'Penjualan Mobil' });
    expect(within(blok).queryByRole('table')).not.toBeInTheDocument();
    expect(within(blok).getByText('Unit Terjual')).toBeInTheDocument();
    expect(within(blok).getByText('10')).toBeInTheDocument();
  });

  it('blok perbandingan: total tiap sisi, selisih, dan tabel per kelompok', () => {
    renderBlok(jawabanBlok([blokHasil(), blokPerbandingan()]));
    const blok = screen.getByRole('region', { name: 'Unit 2024 vs 2025' });
    expect(within(blok).getByRole('img')).toHaveAttribute('data-seri', '2024|2025');
    expect(within(blok).getAllByRole('columnheader').map((th) => th.textContent)).toEqual(['bulan', '2024', '2025', 'Selisih', '%']);
    expect(within(blok).getAllByRole('row')).toHaveLength(3);
    expect(within(blok).getByText('Unit Terjual')).toBeInTheDocument();
  });

  it('temuan dan dugaan dibedakan: temuan dihitung aplikasi, dugaan ditandai belum terbukti', () => {
    renderBlok(jawabanBlok([
      blokHasil(),
      { id: 'f1', type: 'finding', for: 'b1', title: 'Yang menonjol', items: [{ jenis: 'lonjakan', text: 'Maret melonjak 233% dibanding Februari.', row: 2 }] },
      { id: 'h1', type: 'hypothesis', title: 'Kemungkinan penyebab', items: ['Ada promosi akhir kuartal.'] },
    ]));
    expect(screen.getByText('Maret melonjak 233% dibanding Februari.')).toBeInTheDocument();
    expect(screen.getByText(/Menunjukkan penyimpangan, belum menjelaskan sebabnya/)).toBeInTheDocument();
    expect(screen.getByText('Ada promosi akhir kuartal.')).toBeInTheDocument();
    expect(screen.getByText(/Belum ada hasil query yang membuktikannya/)).toBeInTheDocument();
    // baris bukti temuan disorot pada tabel hasil yang dirujuk
    expect(screen.getByRole('row', { name: 'Baris yang menyimpang' })).toHaveTextContent('40');
  });

  it('Unduh Excel per blok mengirim rujukan jawaban dan id blok', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:uji');
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    const dicatat = rekam('post', '/chat/export-excel', { ok: true });
    const { pengguna } = renderBlok(jawabanBlok([blokHasil(), blokPerbandingan()]));
    await pengguna.click(screen.getByRole('button', { name: 'Unduh Excel Penjualan Mobil' }));
    await waitFor(() => expect(dicatat).toHaveLength(1));
    expect(dicatat[0].badan).toEqual({ branch_code: 'TST_01', query_id: 'q-200', conversation_id: 56, tab_id: 'b1' });
  });

  it('jawaban multi-domain lama (tab) ditampilkan sebagai blok, tab yang gagal dilewati', () => {
    const jawaban = {
      ringkasan: '', is_multi_tab: true, query_id: 'q-300',
      tabs: [
        { id: 'servis', title: 'Jasa Servis Bengkel', columns: ['bulan', 'pkb'], rows: [['2025-01', 30], ['2025-02', 31]] },
        { id: 'rusak', title: 'Tab Gagal', error: 'timeout', columns: ['x'], rows: [] },
        { id: 'mobil', title: 'Penjualan Mobil', columns: ['bulan', 'unit'], rows: [['2025-01', 10], ['2025-02', 12]] },
      ],
    };
    expect(blokDariJawaban(jawaban).map((b) => b.title)).toEqual(['Jasa Servis Bengkel', 'Penjualan Mobil']);
    renderBlok(jawaban);
    expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Jasa Servis Bengkel', 'Penjualan Mobil']);
    expect(screen.queryByText('Tab Gagal')).not.toBeInTheDocument();
  });
});
