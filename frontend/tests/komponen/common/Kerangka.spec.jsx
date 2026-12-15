import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import {
  Batang, Kerangka, KerangkaBaris, KerangkaBilah, KerangkaKartu, KerangkaKpi, KerangkaTab, KerangkaTabelKartu,
} from '../../../src/components/common/kerangka';
import {
  KerangkaDelegasi, KerangkaEvaluasi, KerangkaKategori, KerangkaKuota, KerangkaPanelDaftar, KerangkaPanelEvaluasi,
  KerangkaPanelKatalog, KerangkaRiwayatKuota, KerangkaRolePerusahaan,
} from '../../../src/components/Admin/common/KerangkaAdmin';
import SkeletonTable from '../../../src/components/Admin/common/SkeletonTable';
import MemuatBagian from '../../../src/components/Admin/common/MemuatBagian';

describe('Kerangka (bahan skeleton bersama)', () => {
  it('menjadi status sibuk dengan label untuk pembaca layar', () => {
    render(<Kerangka label="Memuat daftar…"><Batang className="h-4" /></Kerangka>);
    const status = screen.getByRole('status');
    expect(status).toHaveAttribute('aria-busy', 'true');
    expect(status).toHaveTextContent('Memuat daftar…');
  });

  it('label bawaan "Memuat…"', () => {
    render(<Kerangka />);
    expect(screen.getByRole('status')).toHaveTextContent('Memuat…');
  });

  it.each([
    ['KerangkaTab', <KerangkaTab jumlah={4} />, 4],
    ['KerangkaKpi', <KerangkaKpi jumlah={5} />, 5],
    ['KerangkaBaris', <KerangkaBaris baris={3} />, 3],
  ])('%s merender sebanyak jumlah yang diminta dan disembunyikan dari pembaca layar', (_n, ui, banyak) => {
    const { container } = render(ui);
    expect(container.firstChild).toHaveAttribute('aria-hidden', 'true');
    expect(container.firstChild.children).toHaveLength(banyak);
  });

  it('KerangkaBilah menambah blok tombol hanya bila diminta', () => {
    const a = render(<KerangkaBilah pemilih={2} />).container.firstChild.children.length;
    const b = render(<KerangkaBilah pemilih={2} tombol />).container.firstChild.children.length;
    expect(a).toBe(2);
    expect(b).toBe(3);
  });

  it('KerangkaKartu dan KerangkaTabelKartu tersembunyi dari pembaca layar', () => {
    const { container } = render(<><KerangkaKartu baris={2} /><KerangkaTabelKartu baris={2} kolom={3} judul /></>);
    [...container.children].forEach((el) => expect(el).toHaveAttribute('aria-hidden', 'true'));
  });
});

describe('Kerangka halaman admin', () => {
  it.each([
    ['Kuota', <KerangkaKuota />, 'Memuat data kuota…'],
    ['Riwayat kuota', <KerangkaRiwayatKuota />, 'Memuat riwayat pemakaian…'],
    ['Evaluasi', <KerangkaEvaluasi />, 'Memuat daftar cabang…'],
    ['Panel evaluasi', <KerangkaPanelEvaluasi tab="riwayat" />, 'Memuat data evaluasi…'],
    ['Kategori', <KerangkaKategori />, 'Memuat katalog kategori…'],
    ['Delegasi', <KerangkaDelegasi />, 'Memuat delegasi…'],
    ['Role perusahaan', <KerangkaRolePerusahaan />, 'Memuat data perusahaan…'],
    ['Panel daftar', <KerangkaPanelDaftar label="Memuat dataset…" kartu />, 'Memuat dataset…'],
    ['Panel katalog', <KerangkaPanelKatalog label="Memuat relasi…" isi="kartu" />, 'Memuat relasi…'],
  ])('%s: satu status dengan label yang benar', (_nama, ui, label) => {
    render(ui);
    expect(screen.getByRole('status')).toHaveTextContent(label);
    expect(screen.getAllByRole('status')).toHaveLength(1);
  });

  it('KerangkaPanelEvaluasi menerima semua nama tab tanpa error', () => {
    for (const tab of ['ringkasan', 'riwayat', 'kasus', 'tidak-ada']) {
      const { unmount } = render(<KerangkaPanelEvaluasi tab={tab} />);
      expect(screen.getByRole('status')).toBeInTheDocument();
      unmount();
    }
  });
});

describe('SkeletonTable', () => {
  it('menjadi status "Memuat data…" untuk pembaca layar', () => {
    render(<SkeletonTable />);
    expect(screen.getByRole('status')).toHaveTextContent('Memuat data…');
  });

  it('menerima semua ragam bilah dan opsi tanpa error', () => {
    for (const props of [{ bilah: 'luar' }, { bilah: 'dalam', tab: true }, { bilah: 'kartu', kepala: false }, { tabLebar: true, rows: 2, columns: 2 }, { columns: 1 }]) {
      const { unmount } = render(<SkeletonTable {...props} />);
      expect(screen.getByRole('status')).toBeInTheDocument();
      unmount();
    }
  });
});

describe('MemuatBagian', () => {
  it('menjadi status polite dengan label bawaan atau kustom', () => {
    const { rerender } = render(<MemuatBagian />);
    expect(screen.getByRole('status')).toHaveTextContent('Memuat…');
    expect(screen.getByRole('status')).toHaveAttribute('aria-live', 'polite');
    rerender(<MemuatBagian label="Memuat riwayat…" polos />);
    expect(screen.getByRole('status')).toHaveTextContent('Memuat riwayat…');
  });
});
