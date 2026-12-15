// Pemilih sumber data chat: kelompok per perusahaan, pencarian, pilihan, dan penutupan tanpa mengubah pilihan.
import { describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import BranchPickerModal from '../../../src/components/User/BranchPickerModal';
import { CABANG_TST_01, CABANG_TST_02 } from './bantuChat.jsx';

const CABANG_MATI = { code: 'TST_03', name: 'Cabang Tiga', company_code: 'PT_B', company_name: 'PT Beta', source_engine: 'mssql', connected: false };

function renderPemilih(props = {}) {
  const pengguna = userEvent.setup();
  const onClose = vi.fn();
  const onPilih = vi.fn();
  const semua = { open: true, onClose, onPilih, kodeTersedia: ['TST_01', 'TST_02'], cabangServer: [CABANG_TST_01, CABANG_TST_02], aktif: 'TST_01', ...props };
  const hasil = render(<BranchPickerModal {...semua} />);
  return { pengguna, onClose, onPilih, ...hasil };
}

// Tombol X ber-title "Tutup"; tombol Tutup di kaki modal tidak punya title.
const tombolX = () => screen.getAllByRole('button', { name: 'Tutup' }).find((b) => b.getAttribute('title') === 'Tutup');

describe('BranchPickerModal', () => {
  it('tertutup: tidak ada dialog di halaman', () => {
    renderPemilih({ open: false });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('terbuka: judul, cabang dikelompokkan per perusahaan, engine, dan penanda cabang aktif', async () => {
    renderPemilih();
    const dialog = await screen.findByRole('dialog', { name: 'Pilih sumber data' });
    expect(within(dialog).getByText('Pertanyaan berikutnya dijawab dari data cabang yang Anda pilih.')).toBeInTheDocument();
    expect(within(dialog).getByRole('region', { name: 'PT Alfa' })).toBeInTheDocument();
    expect(within(dialog).getByRole('region', { name: 'PT Beta' })).toBeInTheDocument();
    const satu = within(dialog).getByRole('option', { name: /Cabang Satu/ });
    const dua = within(dialog).getByRole('option', { name: /Cabang Dua/ });
    expect(satu).toHaveAttribute('aria-selected', 'true');
    expect(dua).toHaveAttribute('aria-selected', 'false');
    expect(satu).toHaveTextContent('postgresql');
    expect(dua).toHaveTextContent('mysql');
    expect(within(dialog).getByText('2 cabang')).toBeInTheDocument();
  });

  it('memilih cabang memanggil onPilih dengan kodenya lalu menutup', async () => {
    const { pengguna, onPilih, onClose } = renderPemilih();
    await pengguna.click(await screen.findByRole('option', { name: /Cabang Dua/ }));
    expect(onPilih).toHaveBeenCalledExactlyOnceWith('TST_02');
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('tombol X, tombol Tutup, dan Escape menutup tanpa mengubah pilihan', async () => {
    const { pengguna, onPilih, onClose } = renderPemilih();
    await screen.findByRole('dialog');
    await pengguna.click(tombolX());
    expect(onClose).toHaveBeenCalledTimes(1);
    await pengguna.click(screen.getAllByRole('button', { name: 'Tutup' }).find((b) => b !== tombolX()));
    expect(onClose).toHaveBeenCalledTimes(2);
    await pengguna.keyboard('{Escape}');
    expect(onClose).toHaveBeenCalledTimes(3);
    expect(onPilih).not.toHaveBeenCalled();
  });

  it('pencarian menyaring cabang dan menunjukkan jumlahnya; tanpa hasil ada jalan kembali', async () => {
    const { pengguna } = renderPemilih();
    const kotak = await screen.findByRole('searchbox', { name: 'Cari nama atau kode cabang' });
    await pengguna.type(kotak, 'dua');
    expect(screen.getAllByRole('option')).toHaveLength(1);
    expect(screen.getByText('1 dari 2 cabang')).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'PT Alfa' })).not.toBeInTheDocument();
    await pengguna.clear(kotak);
    await pengguna.type(kotak, 'zzz');
    expect(screen.getByText(/Tidak ada yang cocok dengan/)).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: 'Tampilkan semua' }));
    expect(screen.getAllByRole('option')).toHaveLength(2);
  });

  it('Enter di kotak cari memilih hasil pertama', async () => {
    const { pengguna, onPilih } = renderPemilih();
    const kotak = await screen.findByRole('searchbox', { name: 'Cari nama atau kode cabang' });
    await pengguna.type(kotak, 'TST_02{Enter}');
    expect(onPilih).toHaveBeenCalledExactlyOnceWith('TST_02');
  });

  it('cabang yang belum terhubung tidak bisa dipilih', async () => {
    const { pengguna, onPilih, onClose } = renderPemilih({ kodeTersedia: ['TST_01', 'TST_03'], cabangServer: [CABANG_TST_01, CABANG_MATI] });
    const mati = await screen.findByRole('option', { name: /Cabang Tiga/ });
    expect(mati).toHaveAttribute('aria-disabled', 'true');
    expect(mati).toHaveTextContent('Belum terhubung');
    await pengguna.click(mati);
    expect(onPilih).not.toHaveBeenCalled();
    expect(onClose).not.toHaveBeenCalled();
  });

  it('sebelum daftar server dimuat, kode dari login tetap bisa dipilih', async () => {
    const { pengguna, onPilih } = renderPemilih({ cabangServer: null, kodeTersedia: ['TST_01', 'TST_02'] });
    await pengguna.click(await screen.findByRole('option', { name: /TST_02/ }));
    expect(onPilih).toHaveBeenCalledWith('TST_02');
  });

  it('tanpa cabang menampilkan keadaan kosong', async () => {
    renderPemilih({ kodeTersedia: [], cabangServer: [] });
    expect(await screen.findByText('Belum ada cabang yang bisa dipilih.')).toBeInTheDocument();
  });
});
