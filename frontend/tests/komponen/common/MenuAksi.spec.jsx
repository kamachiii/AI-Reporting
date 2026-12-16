import { describe, expect, it, vi } from 'vitest';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Trash2 } from 'lucide-react';
import MenuAksi from '../../../src/components/Admin/common/MenuAksi';

function siapkan(props = {}) {
  const ubah = vi.fn();
  const hapus = vi.fn();
  const sembunyi = vi.fn();
  const item = [
    { teks: 'Ubah', onPilih: ubah },
    { teks: 'Hapus', ikon: Trash2, nada: 'bahaya', onPilih: hapus },
    { teks: 'Rahasia', onPilih: sembunyi, tampil: false },
  ];
  render(<MenuAksi label="Aksi untuk Acme" item={item} {...props} />);
  return { ubah, hapus, sembunyi, pemicu: screen.getByRole('button', { name: 'Aksi untuk Acme' }) };
}

describe('MenuAksi', () => {
  it('awalnya tertutup dan pemicunya menandai aria-expanded=false', () => {
    const { pemicu } = siapkan();
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    expect(pemicu).toHaveAttribute('aria-haspopup', 'menu');
    expect(pemicu).toHaveAttribute('aria-expanded', 'false');
  });

  it('membuka menu berisi item yang tampil saja, dan menyembunyikan item tampil:false', async () => {
    const { pemicu } = siapkan();
    await userEvent.setup().click(pemicu);
    expect(screen.getByRole('menu')).toBeInTheDocument();
    expect(pemicu).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getAllByRole('menuitem').map((e) => e.textContent)).toEqual(['Ubah', 'Hapus']);
    expect(screen.queryByRole('menuitem', { name: 'Rahasia' })).not.toBeInTheDocument();
  });

  it('memilih item memanggil onPilih miliknya dan menutup menu', async () => {
    const pengguna = userEvent.setup();
    const { hapus, ubah, pemicu } = siapkan();
    await pengguna.click(pemicu);
    await pengguna.click(screen.getByRole('menuitem', { name: 'Hapus' }));
    expect(hapus).toHaveBeenCalledTimes(1);
    expect(ubah).not.toHaveBeenCalled();
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });

  it('mengeklik pemicu lagi menutup menu', async () => {
    const pengguna = userEvent.setup();
    const { pemicu } = siapkan();
    await pengguna.click(pemicu);
    await pengguna.click(pemicu);
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });

  it('Escape menutup menu', async () => {
    const pengguna = userEvent.setup();
    const { pemicu } = siapkan();
    await pengguna.click(pemicu);
    await pengguna.keyboard('{Escape}');
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });

  it('klik di luar menu (pada lapisan penutup) menutup tanpa memilih apa pun', async () => {
    const pengguna = userEvent.setup();
    const { pemicu, ubah, hapus } = siapkan();
    await pengguna.click(pemicu);
    const lapisan = screen.getByRole('menu').previousElementSibling;
    await pengguna.pointer([{ target: lapisan }, { keys: '[MouseLeft]', target: lapisan }]);
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    expect(ubah).not.toHaveBeenCalled();
    expect(hapus).not.toHaveBeenCalled();
  });

  it('menutup saat jendela diubah ukurannya atau digulir', async () => {
    const pengguna = userEvent.setup();
    const { pemicu } = siapkan();
    await pengguna.click(pemicu);
    act(() => { window.dispatchEvent(new Event('resize')); });
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();

    await pengguna.click(pemicu);
    expect(screen.getByRole('menu')).toBeInTheDocument();
    act(() => { window.dispatchEvent(new Event('scroll')); });
    await waitFor(() => expect(screen.queryByRole('menu')).not.toBeInTheDocument());
  });

  it('tidak bisa dibuka saat disabled', async () => {
    const { pemicu } = siapkan({ disabled: true });
    expect(pemicu).toBeDisabled();
    await userEvent.setup().click(pemicu);
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });

  it('dua aksi berteks sama tetap tampil keduanya, tanpa peringatan kunci kembar, dan masing-masing memanggil onPilih sendiri', async () => {
    const galat = vi.spyOn(console, 'error').mockImplementation(() => {});
    const pertama = vi.fn();
    const kedua = vi.fn();
    render(<MenuAksi label="Aksi" item={[{ teks: 'Buka', onPilih: pertama }, { teks: 'Buka', onPilih: kedua }]} />);
    const pengguna = userEvent.setup();
    await pengguna.click(screen.getByRole('button', { name: 'Aksi' }));
    const butir = screen.getAllByRole('menuitem', { name: 'Buka' });
    expect(butir).toHaveLength(2);
    expect(galat.mock.calls.map((c) => c.join(' ')).filter((t) => /same key|unique "key"/.test(t))).toEqual([]);
    await pengguna.click(butir[1]);
    expect(kedua).toHaveBeenCalledTimes(1);
    expect(pertama).not.toHaveBeenCalled();
  });
});
