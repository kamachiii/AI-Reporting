import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Pencil } from 'lucide-react';
import TombolIkon from '../../../src/components/Admin/common/TombolIkon';
import TombolMuatUlang from '../../../src/components/Admin/common/TombolMuatUlang';

describe('TombolIkon', () => {
  it('bernama lewat aria-label, memanggil onClick, dan meneruskan title', async () => {
    const onClick = vi.fn();
    render(<TombolIkon aria-label="Ubah Acme" title="Ubah" onClick={onClick}><Pencil size={14} aria-hidden="true" /></TombolIkon>);
    const tombol = screen.getByRole('button', { name: 'Ubah Acme' });
    expect(tombol).toHaveAttribute('title', 'Ubah');
    await userEvent.setup().click(tombol);
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it('bawaannya type="button" sehingga tidak mengirim formulir, dan type bisa diganti', async () => {
    const onSubmit = vi.fn((e) => e.preventDefault());
    render(
      <form onSubmit={onSubmit}>
        <TombolIkon aria-label="Biasa" />
        <TombolIkon aria-label="Kirim" type="submit" />
      </form>,
    );
    const pengguna = userEvent.setup();
    await pengguna.click(screen.getByRole('button', { name: 'Biasa' }));
    expect(onSubmit).not.toHaveBeenCalled();
    await pengguna.click(screen.getByRole('button', { name: 'Kirim' }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it('tidak memanggil onClick saat disabled', async () => {
    const onClick = vi.fn();
    render(<TombolIkon aria-label="X" disabled onClick={onClick} />);
    await userEvent.setup().click(screen.getByRole('button', { name: 'X' }));
    expect(onClick).not.toHaveBeenCalled();
  });
});

describe('TombolMuatUlang', () => {
  it('bentuk teks: menampilkan "Muat ulang" dan memanggil onClick', async () => {
    const onClick = vi.fn();
    render(<TombolMuatUlang onClick={onClick} />);
    await userEvent.setup().click(screen.getByRole('button', { name: 'Muat ulang' }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it('saat sibuk menampilkan label sibuk, dan tombol nonaktif', async () => {
    const onClick = vi.fn();
    render(<TombolMuatUlang onClick={onClick} sibuk />);
    const tombol = screen.getByRole('button', { name: 'Memuat…' });
    expect(tombol).toBeDisabled();
    await userEvent.setup().click(tombol);
    expect(onClick).not.toHaveBeenCalled();
  });

  it('label dan labelSibuk dapat diganti', () => {
    const { rerender } = render(<TombolMuatUlang onClick={() => {}} label="Segarkan" labelSibuk="Menyegarkan…" />);
    expect(screen.getByRole('button', { name: 'Segarkan' })).toBeInTheDocument();
    rerender(<TombolMuatUlang onClick={() => {}} label="Segarkan" labelSibuk="Menyegarkan…" sibuk />);
    expect(screen.getByRole('button', { name: 'Menyegarkan…' })).toBeInTheDocument();
  });

  it('bentuk ringkas: hanya ikon, namanya dari label atau ariaLabel, title bawaan label', async () => {
    const onClick = vi.fn();
    const { rerender } = render(<TombolMuatUlang ringkas onClick={onClick} />);
    const tombol = screen.getByRole('button', { name: 'Muat ulang' });
    expect(tombol).toHaveAttribute('title', 'Muat ulang');
    expect(tombol).toHaveTextContent('');
    await userEvent.setup().click(tombol);
    expect(onClick).toHaveBeenCalledTimes(1);

    rerender(<TombolMuatUlang ringkas onClick={onClick} ariaLabel="Muat ulang log" title="Segarkan log" />);
    expect(screen.getByRole('button', { name: 'Muat ulang log' })).toHaveAttribute('title', 'Segarkan log');
  });

  it('bentuk ringkas yang sibuk nonaktif', () => {
    render(<TombolMuatUlang ringkas sibuk onClick={() => {}} />);
    expect(screen.getByRole('button', { name: 'Muat ulang' })).toBeDisabled();
  });
});
