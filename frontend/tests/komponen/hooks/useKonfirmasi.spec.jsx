import { describe, expect, it, vi } from 'vitest';
import { render, renderHook, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import useKonfirmasi from '../../../src/hooks/useKonfirmasi';

function Uji({ onJawab, opsi = { judul: 'Hapus kategori', pesan: 'Yakin dihapus?', teksYa: 'Ya, hapus' } }) {
  const { tanya, dialog } = useKonfirmasi();
  return (
    <>
      <button type="button" onClick={async () => onJawab(await tanya(opsi))}>Mulai</button>
      {dialog}
    </>
  );
}

describe('useKonfirmasi', () => {
  it('dialog tidak tampil sampai tanya dipanggil', () => {
    render(<Uji onJawab={() => {}} />);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('tanya membuka dialog dengan judul, pesan, dan teks tombol dari opsi', async () => {
    render(<Uji onJawab={() => {}} />);
    await userEvent.setup().click(screen.getByRole('button', { name: 'Mulai' }));
    const dialog = await screen.findByRole('dialog', { name: 'Hapus kategori' });
    expect(dialog).toHaveTextContent('Yakin dihapus?');
    expect(screen.getByRole('button', { name: 'Ya, hapus' })).toBeInTheDocument();
  });

  it('Promise berisi true bila pengguna menyetujui, lalu dialog ditutup', async () => {
    const onJawab = vi.fn();
    const pengguna = userEvent.setup();
    render(<Uji onJawab={onJawab} />);
    await pengguna.click(screen.getByRole('button', { name: 'Mulai' }));
    await screen.findByRole('dialog');
    expect(onJawab).not.toHaveBeenCalled(); // masih menunggu jawaban
    await pengguna.click(screen.getByRole('button', { name: 'Ya, hapus' }));
    await waitFor(() => expect(onJawab).toHaveBeenCalledWith(true));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('Promise berisi false bila pengguna menekan Batal', async () => {
    const onJawab = vi.fn();
    const pengguna = userEvent.setup();
    render(<Uji onJawab={onJawab} />);
    await pengguna.click(screen.getByRole('button', { name: 'Mulai' }));
    await screen.findByRole('dialog');
    await pengguna.click(screen.getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(onJawab).toHaveBeenCalledWith(false));
  });

  it('Promise berisi false bila ditutup lewat Escape atau tombol X', async () => {
    const onJawab = vi.fn();
    const pengguna = userEvent.setup();
    render(<Uji onJawab={onJawab} />);
    await pengguna.click(screen.getByRole('button', { name: 'Mulai' }));
    await screen.findByRole('dialog');
    await pengguna.keyboard('{Escape}');
    await waitFor(() => expect(onJawab).toHaveBeenLastCalledWith(false));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    await pengguna.click(screen.getByRole('button', { name: 'Mulai' }));
    await screen.findByRole('dialog');
    await pengguna.click(screen.getByRole('button', { name: 'Tutup' }));
    await waitFor(() => expect(onJawab).toHaveBeenCalledTimes(2));
    expect(onJawab).toHaveBeenLastCalledWith(false);
  });

  it('opsi kosong memakai teks bawaan: judul "Konfirmasi" dan tombol "Lanjutkan"', async () => {
    render(<Uji onJawab={() => {}} opsi={{}} />);
    await userEvent.setup().click(screen.getByRole('button', { name: 'Mulai' }));
    await screen.findByRole('dialog', { name: 'Konfirmasi' });
    expect(screen.getByRole('button', { name: 'Lanjutkan' })).toBeInTheDocument();
  });

  it('bisa dipakai berulang: setiap pertanyaan punya Promise sendiri', async () => {
    const onJawab = vi.fn();
    const pengguna = userEvent.setup();
    render(<Uji onJawab={onJawab} />);
    await pengguna.click(screen.getByRole('button', { name: 'Mulai' }));
    await pengguna.click(await screen.findByRole('button', { name: 'Ya, hapus' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    await pengguna.click(screen.getByRole('button', { name: 'Mulai' }));
    await pengguna.click(await screen.findByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(onJawab).toHaveBeenCalledTimes(2));
    expect(onJawab.mock.calls.map((c) => c[0])).toEqual([true, false]);
  });

  it('tanya stabil antar-render (aman dipakai sebagai dependensi)', () => {
    const { result, rerender } = renderHook(() => useKonfirmasi());
    const pertama = result.current.tanya;
    rerender();
    expect(result.current.tanya).toBe(pertama);
  });
});
