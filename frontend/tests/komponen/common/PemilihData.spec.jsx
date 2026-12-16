import { describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import PemilihData from '../../../src/components/Admin/common/PemilihData';

const pilihan = [
  { value: 'CMP_01', label: 'AutoDealer Corp', hint: 'db_auto', keterangan: 'PostgreSQL' },
  { value: 'CMP_02', label: 'Toko Sepatu', hint: 'db_sepatu', keterangan: 'MySQL' },
  { value: 'CMP_03', label: 'Warung Kopi', hint: 'db_kopi' },
];

function siapkan(props = {}) {
  const onPilih = vi.fn();
  const pengguna = userEvent.setup();
  render(<PemilihData label="Perusahaan" judul="Pilih perusahaan" nilai="CMP_01" pilihan={pilihan} onPilih={onPilih} {...props} />);
  return { onPilih, pengguna, pemicu: screen.getByRole('button', { name: /^Perusahaan:/ }) };
}

const buka = async (pengguna, pemicu) => {
  await pengguna.click(pemicu);
  return screen.findByRole('dialog', { name: 'Pilih perusahaan' });
};

describe('PemilihData', () => {
  it('pemicu menampilkan label pilihan saat ini, atau cadangan bila kosong', () => {
    const { pemicu } = siapkan();
    expect(pemicu).toHaveAccessibleName('Perusahaan: AutoDealer Corp');
  });

  it('memakai teks cadangan bila nilai kosong atau tidak ada dalam daftar', () => {
    const { unmount } = render(<PemilihData label="Cabang" nilai="" pilihan={pilihan} cadangan="Semua cabang" />);
    expect(screen.getByRole('button', { name: 'Cabang: Semua cabang' })).toBeInTheDocument();
    unmount();
    render(<PemilihData label="Cabang" nilai="XYZ" pilihan={pilihan} />);
    expect(screen.getByRole('button', { name: 'Cabang: Pilih…' })).toBeInTheDocument();
  });

  it('membuka dialog berisi semua pilihan, menandai yang terpilih, dan menghitung jumlahnya', async () => {
    const { pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    const daftar = within(dialog).getByRole('listbox', { name: 'Pilih perusahaan' });
    const opsi = within(daftar).getAllByRole('option');
    expect(opsi).toHaveLength(3);
    expect(within(daftar).getByRole('option', { name: /AutoDealer Corp/ })).toHaveAttribute('aria-selected', 'true');
    expect(within(daftar).getByRole('option', { name: /Toko Sepatu/ })).toHaveAttribute('aria-selected', 'false');
    expect(within(dialog).getByText('3 pilihan')).toBeInTheDocument();
  });

  it('menampilkan nama, hint, dan keterangan pada kartu pilihan', async () => {
    const { pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    const kartu = within(dialog).getByRole('option', { name: /Toko Sepatu/ });
    expect(kartu).toHaveTextContent('db_sepatu');
    expect(kartu).toHaveTextContent('MySQL');
  });

  it('pencarian menyaring menurut nama dan juga menurut kode, tanpa membedakan huruf', async () => {
    const { pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    const kolom = within(dialog).getByRole('searchbox', { name: 'Cari…' });
    await pengguna.type(kolom, 'SEPATU');
    expect(within(dialog).getAllByRole('option')).toHaveLength(1);
    expect(within(dialog).getByText('1 dari 3 pilihan')).toBeInTheDocument();
    await pengguna.clear(kolom);
    await pengguna.type(kolom, 'cmp_03');
    expect(within(dialog).getByRole('option', { name: /Warung Kopi/ })).toBeInTheDocument();
    expect(within(dialog).getAllByRole('option')).toHaveLength(1);
  });

  it('bila tidak ada yang cocok tampil pesan dan "Tampilkan semua" mengembalikan seluruh daftar', async () => {
    const { pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    await pengguna.type(within(dialog).getByRole('searchbox'), 'zzz');
    expect(within(dialog).getByText(/Tidak ada yang cocok dengan/)).toHaveTextContent('zzz');
    expect(within(dialog).queryByRole('option')).not.toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tampilkan semua' }));
    expect(within(dialog).getAllByRole('option')).toHaveLength(3);
  });

  it('menampilkan teks "kosong" bila daftar pilihan memang kosong', async () => {
    const { pengguna, pemicu } = siapkan({ pilihan: [], nilai: '', kosong: 'Belum ada perusahaan.' });
    const dialog = await buka(pengguna, pemicu);
    expect(within(dialog).getByText('Belum ada perusahaan.')).toBeInTheDocument();
    expect(within(dialog).getByText('0 pilihan')).toBeInTheDocument();
  });

  it('klik pada satu pilihan memanggil onPilih(value, item) lalu menutup dialog', async () => {
    const { onPilih, pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    await pengguna.click(within(dialog).getByRole('option', { name: /Toko Sepatu/ }));
    expect(onPilih).toHaveBeenCalledTimes(1);
    expect(onPilih).toHaveBeenCalledWith('CMP_02', pilihan[1]);
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('Enter di kotak cari memilih hasil pertama dari daftar yang sudah tersaring', async () => {
    const { onPilih, pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    await pengguna.type(within(dialog).getByRole('searchbox'), 'o{Enter}');
    // "o" cocok dengan ketiganya; hasil pertama menurut urutan sumber adalah AutoDealer Corp.
    expect(onPilih).toHaveBeenCalledWith('CMP_01', pilihan[0]);

    // Dibuka lagi: sekarang saringan mempersempit sehingga hasil pertamanya Warung Kopi.
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    onPilih.mockClear();
    const dialog2 = await buka(pengguna, pemicu);
    await pengguna.type(within(dialog2).getByRole('searchbox'), 'kopi{Enter}');
    expect(onPilih).toHaveBeenCalledTimes(1);
    expect(onPilih).toHaveBeenCalledWith('CMP_03', pilihan[2]);
  });

  it('Enter tanpa hasil pencarian tidak memilih apa pun dan dialog tetap terbuka', async () => {
    const { onPilih, pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    await pengguna.type(within(dialog).getByRole('searchbox'), 'zzz{Enter}');
    expect(onPilih).not.toHaveBeenCalled();
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('Escape, tombol X, dan tombol "Tutup" menutup tanpa memilih', async () => {
    const { onPilih, pengguna, pemicu } = siapkan();
    await buka(pengguna, pemicu);
    await pengguna.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    let dialog = await buka(pengguna, pemicu);
    await pengguna.click(within(dialog).getAllByRole('button', { name: 'Tutup' })[0]);
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    dialog = await buka(pengguna, pemicu);
    const tutup = within(dialog).getAllByRole('button', { name: 'Tutup' });
    await pengguna.click(tutup[tutup.length - 1]);
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(onPilih).not.toHaveBeenCalled();
  });

  it('kata pencarian dikosongkan setiap kali dialog dibuka lagi', async () => {
    const { pengguna, pemicu } = siapkan();
    let dialog = await buka(pengguna, pemicu);
    await pengguna.type(within(dialog).getByRole('searchbox'), 'kopi');
    await pengguna.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    dialog = await buka(pengguna, pemicu);
    expect(within(dialog).getByRole('searchbox')).toHaveValue('');
    expect(within(dialog).getAllByRole('option')).toHaveLength(3);
  });

  it('fokus berpindah ke kotak cari setelah dibuka (autoFokus bawaan)', async () => {
    // Waktu dipalsukan agar urutan "panel terpasang (rAF) lalu fokus 60 ms" deterministik, tidak bergantung beban mesin.
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'requestAnimationFrame', 'cancelAnimationFrame'] });
    try {
      render(<PemilihData label="Perusahaan" judul="Pilih perusahaan" nilai="CMP_01" pilihan={pilihan} />);
      fireEvent.click(screen.getByRole('button', { name: /^Perusahaan:/ }));
      // Maju bertahap: React baru memasang panel saat act selesai, jadi tiap langkah diberi act sendiri.
      for (let i = 0; i < 20; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(20); });
      expect(screen.getByRole('searchbox')).toHaveFocus();
    } finally {
      vi.useRealTimers();
    }
  });

  it('fokus awal lewat requestAnimationFrame, bukan timer 60 ms, dan frame yang menunggu dibatalkan saat unmount', async () => {
    vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame'] });
    const setTimeoutSpy = vi.spyOn(window, 'setTimeout');
    try {
      const { unmount } = render(<PemilihData label="Perusahaan" judul="Pilih perusahaan" nilai="CMP_01" pilihan={pilihan} />);
      fireEvent.click(screen.getByRole('button', { name: /^Perusahaan:/ }));
      for (let i = 0; i < 20; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(20); });
      expect(screen.getByRole('searchbox')).toHaveFocus();
      expect(setTimeoutSpy.mock.calls.filter(([, tunda]) => tunda === 60)).toEqual([]);
      unmount();
      expect(vi.getTimerCount()).toBe(0);
    } finally {
      vi.useRealTimers();
    }
  });

  it('unmount tepat setelah dibuka tidak meninggalkan frame yang menunggu', () => {
    vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'setTimeout', 'clearTimeout'] });
    try {
      const { unmount } = render(<PemilihData label="Perusahaan" judul="Pilih perusahaan" nilai="CMP_01" pilihan={pilihan} />);
      fireEvent.click(screen.getByRole('button', { name: /^Perusahaan:/ }));
      unmount();
      expect(vi.getTimerCount()).toBe(0);
    } finally {
      vi.useRealTimers();
    }
  });

  it('id judul dialog valid dan unik antar-instans walau label berisi spasi dan karakter khusus', async () => {
    const pengguna = userEvent.setup();
    render(
      <>
        <PemilihData label="Cabang Utama (Jakarta) #1" nilai="" pilihan={pilihan} />
        <PemilihData label="Cabang Utama (Jakarta) #1" nilai="" pilihan={pilihan} />
      </>,
    );
    const ids = [];
    for (const pemicu of screen.getAllByRole('button', { name: /^Cabang Utama/ })) {
      await pengguna.click(pemicu);
      const dialog = await screen.findByRole('dialog', { name: 'Cabang Utama (Jakarta) #1' });
      const id = dialog.getAttribute('aria-labelledby');
      expect(id).not.toMatch(/\s/);
      expect(document.getElementById(id)).toHaveTextContent('Cabang Utama (Jakarta) #1');
      ids.push(id);
      await pengguna.keyboard('{Escape}');
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    }
    expect(new Set(ids).size).toBe(2);
  });

  it('autoFokus=false tidak memindahkan fokus ke kotak cari', async () => {
    const { pengguna, pemicu } = siapkan({ autoFokus: false });
    const dialog = await buka(pengguna, pemicu);
    await new Promise((selesai) => setTimeout(selesai, 120)); // lebih lama dari jeda fokus 60 ms
    expect(within(dialog).getByRole('searchbox')).not.toHaveFocus();
  });

  it('nonaktif saat disabled', async () => {
    const { pengguna, pemicu } = siapkan({ disabled: true });
    expect(pemicu).toBeDisabled();
    await pengguna.click(pemicu);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('judul dialog memakai label bila judul tidak diberikan', async () => {
    const pengguna = userEvent.setup();
    render(<PemilihData label="Model AI" nilai="" pilihan={pilihan} />);
    await pengguna.click(screen.getByRole('button', { name: /^Model AI:/ }));
    expect(await screen.findByRole('dialog', { name: 'Model AI' })).toBeInTheDocument();
  });
});
