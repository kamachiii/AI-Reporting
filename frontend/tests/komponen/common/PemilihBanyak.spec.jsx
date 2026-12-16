import { describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import PemilihBanyak from '../../../src/components/Admin/common/PemilihBanyak';

const pilihan = [
  { value: 'JKT', label: 'Jakarta', hint: 'cab_jkt' },
  { value: 'BDG', label: 'Bandung', hint: 'cab_bdg' },
  { value: 'SBY', label: 'Surabaya', hint: 'cab_sby' },
];

function siapkan(props = {}) {
  const onTerapkan = vi.fn();
  const pengguna = userEvent.setup();
  render(<PemilihBanyak label="Cabang" satuan="cabang" nilai={[]} pilihan={pilihan} onTerapkan={onTerapkan} {...props} />);
  return { onTerapkan, pengguna, pemicu: screen.getByRole('button', { name: /^Cabang:/ }) };
}

const buka = async (pengguna, pemicu) => {
  await pengguna.click(pemicu);
  return screen.findByRole('dialog', { name: 'Cabang' });
};
const centang = (dialog, nama) => within(dialog).getByRole('checkbox', { name: new RegExp(nama) });

describe('PemilihBanyak', () => {
  it('pemicu menunjukkan "Semua" bila kosong, nama bila satu, dan jumlah bila lebih dari satu', () => {
    const { unmount } = render(<PemilihBanyak label="Cabang" satuan="cabang" nilai={[]} pilihan={pilihan} />);
    expect(screen.getByRole('button', { name: 'Cabang: Semua' })).toBeInTheDocument();
    unmount();
    const { unmount: u2 } = render(<PemilihBanyak label="Cabang" satuan="cabang" nilai={['BDG']} pilihan={pilihan} />);
    expect(screen.getByRole('button', { name: 'Cabang: Bandung' })).toBeInTheDocument();
    u2();
    render(<PemilihBanyak label="Cabang" satuan="cabang" nilai={['BDG', 'SBY']} pilihan={pilihan} />);
    expect(screen.getByRole('button', { name: 'Cabang: 2 cabang dipilih' })).toBeInTheDocument();
  });

  it('membuka dialog dengan daftar centang yang mengikuti nilai saat ini', async () => {
    const { pengguna, pemicu } = siapkan({ nilai: ['SBY'] });
    const dialog = await buka(pengguna, pemicu);
    expect(within(dialog).getAllByRole('checkbox')).toHaveLength(3);
    expect(centang(dialog, 'Surabaya')).toBeChecked();
    expect(centang(dialog, 'Jakarta')).not.toBeChecked();
    expect(within(dialog).getByText('1 cabang dipilih · Surabaya')).toBeInTheDocument();
  });

  it('tanpa centang ringkasan berbunyi "Semua cabang (3)"', async () => {
    const { pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    expect(within(dialog).getByText('Semua cabang (3)')).toBeInTheDocument();
  });

  it('mencentang belum berlaku sebelum "Terapkan": tombol Batal membuang draf', async () => {
    const { onTerapkan, pengguna, pemicu } = siapkan();
    let dialog = await buka(pengguna, pemicu);
    await pengguna.click(centang(dialog, 'Jakarta'));
    expect(centang(dialog, 'Jakarta')).toBeChecked();
    expect(onTerapkan).not.toHaveBeenCalled();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(onTerapkan).not.toHaveBeenCalled();

    // Dibuka lagi: draf kembali ke nilai yang berlaku (kosong).
    dialog = await buka(pengguna, pemicu);
    expect(centang(dialog, 'Jakarta')).not.toBeChecked();
  });

  it('"Terapkan" memanggil onTerapkan dengan urutan daftar sumber (bukan urutan klik) dan menutup', async () => {
    const { onTerapkan, pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    await pengguna.click(centang(dialog, 'Surabaya'));
    await pengguna.click(centang(dialog, 'Jakarta'));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan' }));
    expect(onTerapkan).toHaveBeenCalledTimes(1);
    expect(onTerapkan).toHaveBeenCalledWith(['JKT', 'SBY']);
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('klik kedua pada item yang sama membatalkan centangnya', async () => {
    const { onTerapkan, pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    await pengguna.click(centang(dialog, 'Bandung'));
    await pengguna.click(centang(dialog, 'Bandung'));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan' }));
    expect(onTerapkan).toHaveBeenCalledWith([]);
  });

  it('kosong berarti semua: Terapkan tanpa centang mengirim daftar kosong', async () => {
    const { onTerapkan, pengguna, pemicu } = siapkan({ nilai: ['JKT'] });
    const dialog = await buka(pengguna, pemicu);
    await pengguna.click(within(dialog).getByRole('button', { name: 'Kosongkan' }));
    expect(within(dialog).getByText('Semua cabang (3)')).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Kosongkan' })).toBeDisabled();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan' }));
    expect(onTerapkan).toHaveBeenCalledWith([]);
  });

  it('"Pilih semua" mencentang seluruh daftar', async () => {
    const { onTerapkan, pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    await pengguna.click(within(dialog).getByRole('button', { name: 'Pilih semua' }));
    expect(within(dialog).getByText('3 cabang dipilih')).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan' }));
    expect(onTerapkan).toHaveBeenCalledWith(['JKT', 'BDG', 'SBY']);
  });

  it('pencarian menyaring daftar dan "Pilih hasil pencarian" hanya mencentang yang tersaring', async () => {
    const { onTerapkan, pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    await pengguna.type(within(dialog).getByRole('searchbox'), 'sby');
    expect(within(dialog).getAllByRole('checkbox')).toHaveLength(1);
    await pengguna.click(within(dialog).getByRole('button', { name: 'Pilih hasil pencarian' }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan' }));
    expect(onTerapkan).toHaveBeenCalledWith(['SBY']);
  });

  it('centang yang tersembunyi oleh pencarian tetap ikut diterapkan', async () => {
    const { onTerapkan, pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    await pengguna.click(centang(dialog, 'Jakarta'));
    await pengguna.type(within(dialog).getByRole('searchbox'), 'bandung');
    await pengguna.click(centang(dialog, 'Bandung'));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan' }));
    expect(onTerapkan).toHaveBeenCalledWith(['JKT', 'BDG']);
  });

  it('tanpa hasil pencarian: pesan tampil dan tombol "Pilih hasil pencarian" nonaktif', async () => {
    const { pengguna, pemicu } = siapkan();
    const dialog = await buka(pengguna, pemicu);
    await pengguna.type(within(dialog).getByRole('searchbox'), 'zzz');
    expect(within(dialog).getByText(/Tidak ada yang cocok dengan/)).toHaveTextContent('zzz');
    expect(within(dialog).getByRole('button', { name: 'Pilih hasil pencarian' })).toBeDisabled();
  });

  it('daftar kosong menampilkan teks "kosong"', async () => {
    const { pengguna, pemicu } = siapkan({ pilihan: [], kosong: 'Belum ada cabang.' });
    const dialog = await buka(pengguna, pemicu);
    expect(within(dialog).getByText('Belum ada cabang.')).toBeInTheDocument();
  });

  it('Escape dan tombol X menutup tanpa menerapkan', async () => {
    const { onTerapkan, pengguna, pemicu } = siapkan();
    let dialog = await buka(pengguna, pemicu);
    await pengguna.click(centang(dialog, 'Jakarta'));
    await pengguna.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    dialog = await buka(pengguna, pemicu);
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(onTerapkan).not.toHaveBeenCalled();
  });

  it('nonaktif saat disabled', async () => {
    const { pengguna, pemicu } = siapkan({ disabled: true });
    expect(pemicu).toBeDisabled();
    await pengguna.click(pemicu);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('dialog bernama dan id judulnya valid walau label berisi spasi dan karakter khusus', async () => {
    const pengguna = userEvent.setup();
    render(
      <>
        <PemilihBanyak label="Cabang Utama (Jakarta) #1" satuan="cabang" nilai={[]} pilihan={pilihan} />
        <PemilihBanyak label="Cabang Utama (Jakarta) #1" satuan="cabang" nilai={[]} pilihan={pilihan} />
      </>,
    );
    const ids = [];
    for (const pemicu of screen.getAllByRole('button', { name: /^Cabang Utama/ })) {
      await pengguna.click(pemicu);
      const dialog = await screen.findByRole('dialog', { name: 'Cabang Utama (Jakarta) #1' });
      const id = dialog.getAttribute('aria-labelledby');
      expect(id).not.toMatch(/\s/);
      ids.push(id);
      await pengguna.keyboard('{Escape}');
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    }
    expect(new Set(ids).size).toBe(2);
  });

  it('fokus awal lewat requestAnimationFrame, bukan timer 60 ms, dan frame yang menunggu dibatalkan saat unmount', async () => {
    vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame'] });
    const setTimeoutSpy = vi.spyOn(window, 'setTimeout');
    try {
      const { unmount } = render(<PemilihBanyak label="Cabang" satuan="cabang" nilai={[]} pilihan={pilihan} />);
      fireEvent.click(screen.getByRole('button', { name: /^Cabang:/ }));
      for (let i = 0; i < 20; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(20); });
      expect(screen.getByRole('searchbox')).toHaveFocus();
      expect(setTimeoutSpy.mock.calls.filter(([, tunda]) => tunda === 60)).toEqual([]);
      unmount();
      expect(vi.getTimerCount()).toBe(0);
    } finally {
      vi.useRealTimers();
    }
  });
});
