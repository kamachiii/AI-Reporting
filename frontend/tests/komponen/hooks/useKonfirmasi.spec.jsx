import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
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


  it('tanya kedua saat yang pertama masih terbuka menyelesaikan yang pertama dengan false', async () => {
    const jawaban = [];
    function DuaKali() {
      const { tanya, dialog } = useKonfirmasi();
      return (
        <>
          <button type="button" onClick={async () => { jawaban.push(['pertama', await tanya({ judul: 'Satu', teksYa: 'Ya satu' })]); }}>Tanya satu</button>
          <button type="button" onClick={async () => { jawaban.push(['kedua', await tanya({ judul: 'Dua', teksYa: 'Ya dua' })]); }}>Tanya dua</button>
          {dialog}
        </>
      );
    }
    const pengguna = userEvent.setup();
    render(<DuaKali />);
    await pengguna.click(screen.getByRole('button', { name: 'Tanya satu' }));
    await screen.findByRole('dialog', { name: 'Satu' });
    // fireEvent: dialog modal menahan klik pengguna di belakangnya, tetapi kode pemanggil bisa memanggil tanya kapan saja.
    fireEvent.click(screen.getByRole('button', { name: 'Tanya dua' }));
    await screen.findByRole('dialog', { name: 'Dua' });
    await waitFor(() => expect(jawaban).toEqual([['pertama', false]]));

    await pengguna.click(screen.getByRole('button', { name: 'Ya dua' }));
    await waitFor(() => expect(jawaban).toEqual([['pertama', false], ['kedua', true]]));
  });

  it('tanya stabil antar-render (aman dipakai sebagai dependensi)', () => {
    const { result, rerender } = renderHook(() => useKonfirmasi());
    const pertama = result.current.tanya;
    rerender();
    expect(result.current.tanya).toBe(pertama);
  });
});
