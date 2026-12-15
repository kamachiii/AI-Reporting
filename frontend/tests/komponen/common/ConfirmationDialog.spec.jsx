import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ConfirmationDialog from '../../../src/components/Admin/common/ConfirmationDialog';

const dasar = { isOpen: true, title: 'Hapus kategori', message: 'Kategori akan hilang.' };

describe('ConfirmationDialog', () => {
  it('menampilkan judul, pesan, dan tombol Batal serta Hapus (bawaan)', async () => {
    render(<ConfirmationDialog {...dasar} onClose={() => {}} onConfirm={() => {}} />);
    const dialog = await screen.findByRole('dialog', { name: 'Hapus kategori' });
    expect(dialog).toHaveTextContent('Kategori akan hilang.');
    expect(screen.getByRole('button', { name: 'Batal' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Hapus' })).toBeInTheDocument();
  });

  it('memakai judul "Konfirmasi" bila title kosong dan teks tombol kustom', async () => {
    render(<ConfirmationDialog isOpen message="Lanjut?" confirmText="Ya, lanjutkan" onClose={() => {}} onConfirm={() => {}} />);
    await screen.findByRole('dialog', { name: 'Konfirmasi' });
    expect(screen.getByRole('button', { name: 'Ya, lanjutkan' })).toBeInTheDocument();
  });

  it('tidak tampil selagi isOpen=false', () => {
    render(<ConfirmationDialog {...dasar} isOpen={false} onClose={() => {}} onConfirm={() => {}} />);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('tombol konfirmasi memanggil onConfirm, bukan onClose', async () => {
    const onClose = vi.fn();
    const onConfirm = vi.fn();
    render(<ConfirmationDialog {...dasar} onClose={onClose} onConfirm={onConfirm} />);
    await screen.findByRole('dialog');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Hapus' }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onClose).not.toHaveBeenCalled();
  });

  it('Batal, tombol X, dan Escape semuanya memanggil onClose', async () => {
    const onClose = vi.fn();
    const pengguna = userEvent.setup();
    render(<ConfirmationDialog {...dasar} onClose={onClose} onConfirm={() => {}} />);
    await screen.findByRole('dialog');
    await pengguna.click(screen.getByRole('button', { name: 'Batal' }));
    await pengguna.click(screen.getByRole('button', { name: 'Tutup' }));
    await pengguna.keyboard('{Escape}');
    expect(onClose).toHaveBeenCalledTimes(3);
  });

  it('menerima onCancel sebagai pengganti onClose', async () => {
    const onCancel = vi.fn();
    render(<ConfirmationDialog {...dasar} onCancel={onCancel} onConfirm={() => {}} />);
    await screen.findByRole('dialog');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Batal' }));
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it('saat isLoading semua tombol nonaktif dan Escape tidak menutup', async () => {
    const onClose = vi.fn();
    const onConfirm = vi.fn();
    const pengguna = userEvent.setup();
    render(<ConfirmationDialog {...dasar} isLoading onClose={onClose} onConfirm={onConfirm} />);
    await screen.findByRole('dialog');
    expect(screen.getByRole('button', { name: 'Batal' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Hapus' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Tutup' })).toBeDisabled();
    await pengguna.keyboard('{Escape}');
    expect(onClose).not.toHaveBeenCalled();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it('menahan teks terakhir selama animasi keluar walau pemanggil mengosongkan title/message', async () => {
    const { rerender } = render(<ConfirmationDialog {...dasar} onClose={() => {}} onConfirm={() => {}} />);
    await screen.findByRole('dialog', { name: 'Hapus kategori' });
    rerender(<ConfirmationDialog isOpen={false} title="" message="" onClose={() => {}} onConfirm={() => {}} />);
    // Selagi memudar, isi tidak berkedip menjadi "Konfirmasi" kosong.
    const dialog = screen.getByRole('dialog');
    expect(dialog).toHaveTextContent('Hapus kategori');
    expect(dialog).toHaveTextContent('Kategori akan hilang.');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });
});
