import { describe, expect, it } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import KartuAngka from '../../../src/components/Admin/common/KartuAngka';
import KartuDaftar from '../../../src/components/Admin/common/KartuDaftar';
import KepalaDaftar from '../../../src/components/Admin/common/KepalaDaftar';

describe('KartuAngka', () => {
  it('menampilkan label, nilai, dan catatan', () => {
    render(<KartuAngka label="Total permintaan" nilai="1.250" catatan="30 hari terakhir" />);
    const kartu = screen.getByText('Total permintaan').closest('section');
    expect(kartu).toHaveTextContent('1.250');
    expect(within(kartu).getByText('30 hari terakhir')).toBeInTheDocument();
  });

  it('nilai boleh berupa elemen dan judul menjadi tooltip nilai', () => {
    render(<KartuAngka label="Kesehatan" nilai={<strong>Sehat</strong>} judul="Skor 98" />);
    expect(screen.getByText('Sehat')).toBeInTheDocument();
    expect(screen.getByText('Sehat').parentElement).toHaveAttribute('title', 'Skor 98');
  });

  it('tanpa catatan tidak ada paragraf catatan', () => {
    const { container } = render(<KartuAngka label="X" nilai="1" />);
    expect(container.querySelectorAll('p')).toHaveLength(1); // hanya label
  });
});

describe('KepalaDaftar', () => {
  it('menampilkan judul, jumlah terformat id-ID, dan keterangan', () => {
    render(<KepalaDaftar judul="Perusahaan" jumlah={1234} keterangan="Semua tenant" />);
    const kepala = screen.getByRole('banner');
    expect(kepala).toHaveTextContent('Perusahaan');
    expect(kepala).toHaveTextContent('1.234');
    expect(kepala).toHaveTextContent('Semua tenant');
  });

  it('jumlah berupa teks ditampilkan apa adanya (mis. "…" saat memuat)', () => {
    render(<KepalaDaftar judul="Log" jumlah="…" />);
    expect(screen.getByRole('banner')).toHaveTextContent('…');
  });

  it('"dari total" hanya tampil bila total berbeda dari jumlah', () => {
    const { rerender } = render(<KepalaDaftar judul="Log" jumlah={5} total={2500} />);
    expect(screen.getByRole('banner')).toHaveTextContent('5 dari 2.500');
    rerender(<KepalaDaftar judul="Log" jumlah={5} total={5} />);
    expect(screen.getByRole('banner')).not.toHaveTextContent('dari');
    rerender(<KepalaDaftar judul="Log" jumlah={5} />);
    expect(screen.getByRole('banner')).not.toHaveTextContent('dari');
  });

  it('menampilkan aksi di kepala', () => {
    render(<KepalaDaftar judul="Log" jumlah={1} aksi={<button type="button">Urutkan</button>} />);
    expect(within(screen.getByRole('banner')).getByRole('button', { name: 'Urutkan' })).toBeInTheDocument();
  });
});

describe('KartuDaftar', () => {
  it('memasang kepala dari judul dan menampilkan isi', () => {
    render(<KartuDaftar judul="Daftar Model" jumlah={2} label="Model AI"><p>isi daftar</p></KartuDaftar>);
    const kartu = screen.getByRole('region', { name: 'Model AI' });
    expect(within(kartu).getByRole('banner')).toHaveTextContent('Daftar Model');
    expect(within(kartu).getByText('isi daftar')).toBeInTheDocument();
  });

  it('tanpa judul dirender tanpa kepala', () => {
    render(<KartuDaftar label="Tanpa kepala"><p>isi</p></KartuDaftar>);
    expect(screen.queryByRole('banner')).not.toBeInTheDocument();
    expect(screen.getByText('isi')).toBeInTheDocument();
  });

  it('meneruskan atribut lain seperti aria-busy ke section', () => {
    render(<KartuDaftar label="Memuat" aria-busy="true">x</KartuDaftar>);
    expect(screen.getByRole('region', { name: 'Memuat' })).toHaveAttribute('aria-busy', 'true');
  });
});
