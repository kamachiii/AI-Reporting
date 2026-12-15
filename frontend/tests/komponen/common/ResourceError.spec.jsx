import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ResourceError from '../../../src/components/Admin/common/ResourceError';

describe('ResourceError', () => {
  it('tampil sebagai alert berisi judul dan penjelasan bahwa data belum termuat (bukan kosong)', () => {
    render(<ResourceError title="Gagal memuat perusahaan" onRetry={() => {}} />);
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Gagal memuat perusahaan');
    expect(alert).toHaveTextContent('Data belum berhasil dimuat. Ini bukan berarti daftarnya kosong.');
  });

  it('stale: menjelaskan bahwa data terakhir tetap ditampilkan', () => {
    render(<ResourceError title="Gagal memperbarui" stale onRetry={() => {}} />);
    expect(screen.getByRole('alert')).toHaveTextContent('Data terakhir tetap ditampilkan dan belum berhasil diperbarui.');
  });

  it('deskripsi kustom menggantikan teks bawaan', () => {
    render(<ResourceError title="Galat" stale description="Server menolak permintaan." onRetry={() => {}} />);
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Server menolak permintaan.');
    expect(alert).not.toHaveTextContent('Data terakhir tetap ditampilkan');
  });

  it('"Coba lagi" memanggil onRetry', async () => {
    const onRetry = vi.fn();
    render(<ResourceError title="Galat" onRetry={onRetry} />);
    await userEvent.setup().click(screen.getByRole('button', { name: 'Coba lagi' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('saat busy tombol nonaktif sehingga tidak bisa dipicu berulang', async () => {
    const onRetry = vi.fn();
    render(<ResourceError title="Galat" busy onRetry={onRetry} />);
    const tombol = screen.getByRole('button', { name: 'Coba lagi' });
    expect(tombol).toBeDisabled();
    await userEvent.setup().click(tombol);
    expect(onRetry).not.toHaveBeenCalled();
  });
});
