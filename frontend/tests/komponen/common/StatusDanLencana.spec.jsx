import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import StatusKoneksi from '../../../src/components/Admin/common/StatusKoneksi';
import LencanaStatus from '../../../src/components/Admin/common/LencanaStatus';

describe('LencanaStatus', () => {
  it('menampilkan isi dan title sebagai tooltip', () => {
    render(<LencanaStatus tone="ok" title="Semua baik">Aktif</LencanaStatus>);
    expect(screen.getByText('Aktif')).toHaveAttribute('title', 'Semua baik');
  });

  it('nada tak dikenal tetap menampilkan isi tanpa error', () => {
    render(<LencanaStatus tone="aneh">Entah</LencanaStatus>);
    expect(screen.getByText('Entah')).toBeInTheDocument();
  });

  it('nada berbeda menghasilkan tampilan berbeda (ok, bad, netral)', () => {
    const kelas = ['ok', 'bad', 'netral'].map((tone) => {
      const { container, unmount } = render(<LencanaStatus tone={tone}>x</LencanaStatus>);
      const k = container.firstChild.className;
      unmount();
      return k;
    });
    expect(new Set(kelas).size).toBe(3);
  });
});

describe('StatusKoneksi', () => {
  it.each([
    ['connected', 'Terhubung'],
    ['disconnected', 'Terputus'],
    ['checking', 'Menguji…'],
    ['loading', 'Menguji…'],
    [undefined, 'Menguji…'],
    ['unknown', 'Belum diketahui'],
    ['apa-saja', 'Belum diketahui'],
  ])('status %s menampilkan "%s"', (status, teks) => {
    render(<StatusKoneksi status={status} />);
    expect(screen.getByText(teks)).toBeInTheDocument();
  });

  it('hanya menampilkan satu keadaan pada satu waktu', () => {
    render(<StatusKoneksi status="connected" />);
    expect(screen.queryByText('Terputus')).not.toBeInTheDocument();
    expect(screen.queryByText('Menguji…')).not.toBeInTheDocument();
  });
});
