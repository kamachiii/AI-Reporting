import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import TabGaris from '../../../src/components/Admin/common/TabGaris';

const pilihan = [
  { value: 'ringkasan', label: 'Ringkasan', jumlah: 3 },
  { value: 'riwayat', label: 'Riwayat', judul: 'Riwayat pemakaian' },
  { value: 'kasus', label: 'Kasus', jumlah: 0 },
];

function Terkendali({ awal = 'ringkasan', onPilih }) {
  const [nilai, setNilai] = useState(awal);
  return (
    <TabGaris label="Bagian evaluasi" pilihan={pilihan} nilai={nilai} idDasar="ev" kontrol="panel-ev"
      onPilih={(v) => { onPilih?.(v); setNilai(v); }} />
  );
}

describe('TabGaris', () => {
  it('menampilkan tablist bernama dengan satu tab per pilihan dan hanya satu terpilih', () => {
    render(<Terkendali />);
    expect(screen.getByRole('tablist', { name: 'Bagian evaluasi' })).toBeInTheDocument();
    expect(screen.getAllByRole('tab')).toHaveLength(3);
    expect(screen.getByRole('tab', { name: /Ringkasan/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: /Riwayat/ })).toHaveAttribute('aria-selected', 'false');
  });

  it('menampilkan jumlah (termasuk 0) dan menghubungkan tab ke panelnya', () => {
    render(<Terkendali />);
    expect(screen.getByRole('tab', { name: /^Ringkasan\s*3$/ })).toHaveAttribute('aria-controls', 'panel-ev');
    expect(screen.getByRole('tab', { name: /^Kasus\s*0$/ })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Riwayat' })).toHaveAttribute('title', 'Riwayat pemakaian');
  });

  it('hanya tab terpilih yang masuk urutan Tab (roving tabindex)', () => {
    render(<Terkendali awal="riwayat" />);
    expect(screen.getByRole('tab', { name: 'Riwayat' })).toHaveAttribute('tabindex', '0');
    expect(screen.getByRole('tab', { name: /Ringkasan/ })).toHaveAttribute('tabindex', '-1');
  });

  it('klik pada tab memanggil onPilih dengan value-nya', async () => {
    const onPilih = vi.fn();
    render(<Terkendali onPilih={onPilih} />);
    await userEvent.setup().click(screen.getByRole('tab', { name: 'Riwayat' }));
    expect(onPilih).toHaveBeenCalledWith('riwayat');
    expect(screen.getByRole('tab', { name: 'Riwayat' })).toHaveAttribute('aria-selected', 'true');
  });

  it('panah kanan/kiri berpindah tab dan memindahkan fokus, berputar di ujung', async () => {
    const onPilih = vi.fn();
    const pengguna = userEvent.setup();
    render(<Terkendali onPilih={onPilih} />);
    screen.getByRole('tab', { name: /Ringkasan/ }).focus();

    await pengguna.keyboard('{ArrowRight}');
    expect(onPilih).toHaveBeenLastCalledWith('riwayat');
    await waitFor(() => expect(screen.getByRole('tab', { name: 'Riwayat' })).toHaveFocus());

    // Fokus berpindah lewat requestAnimationFrame, jadi tunggu tiap langkah sebelum menekan lagi.
    await pengguna.keyboard('{ArrowLeft}');
    expect(onPilih).toHaveBeenLastCalledWith('ringkasan');
    await waitFor(() => expect(screen.getByRole('tab', { name: /^Ringkasan/ })).toHaveFocus());
    await pengguna.keyboard('{ArrowLeft}'); // berputar dari tab pertama ke terakhir
    expect(onPilih).toHaveBeenLastCalledWith('kasus');
    await waitFor(() => expect(screen.getByRole('tab', { name: /^Kasus\s*0$/ })).toHaveFocus());

    await pengguna.keyboard('{ArrowRight}');
    expect(onPilih).toHaveBeenLastCalledWith('ringkasan');
  });

  it('Home dan End melompat ke tab pertama dan terakhir', async () => {
    const onPilih = vi.fn();
    const pengguna = userEvent.setup();
    render(<Terkendali awal="riwayat" onPilih={onPilih} />);
    screen.getByRole('tab', { name: 'Riwayat' }).focus();
    await pengguna.keyboard('{End}');
    expect(onPilih).toHaveBeenLastCalledWith('kasus');
    await waitFor(() => expect(screen.getByRole('tab', { name: /^Kasus\s*0$/ })).toHaveFocus());
    await pengguna.keyboard('{Home}');
    expect(onPilih).toHaveBeenLastCalledWith('ringkasan');
  });

  it('tanpa idDasar tetap menghasilkan id tab yang unik antar-instans', () => {
    render(<><TabGaris label="A" pilihan={pilihan} nilai="kasus" onPilih={() => {}} /><TabGaris label="B" pilihan={pilihan} nilai="kasus" onPilih={() => {}} /></>);
    const id = screen.getAllByRole('tab', { name: /Kasus/ }).map((t) => t.id);
    expect(id[0]).toBeTruthy();
    expect(id[0]).not.toBe(id[1]);
  });

  it('tombol geser muncul hanya bila ada tab di luar layar dan menggulirkan daftar', async () => {
    render(<Terkendali />);
    expect(screen.queryByTitle('Tab lainnya')).not.toBeInTheDocument();

    const daftar = screen.getByRole('tablist');
    Object.defineProperty(daftar, 'clientWidth', { configurable: true, value: 200 });
    Object.defineProperty(daftar, 'scrollWidth', { configurable: true, value: 600 });
    daftar.scrollBy = vi.fn();
    fireEvent.scroll(daftar);

    const kanan = await screen.findByTitle('Tab lainnya');
    expect(screen.queryByTitle('Tab sebelumnya')).not.toBeInTheDocument();
    await userEvent.setup().click(kanan);
    expect(daftar.scrollBy).toHaveBeenCalledTimes(1);
    expect(daftar.scrollBy.mock.calls[0][0].left).toBeGreaterThan(0);

    // Setelah tergulir ke kanan penuh, tombol kiri muncul dan tombol kanan hilang.
    daftar.scrollLeft = 400;
    fireEvent.scroll(daftar);
    expect(await screen.findByTitle('Tab sebelumnya')).toBeInTheDocument();
    expect(screen.queryByTitle('Tab lainnya')).not.toBeInTheDocument();
  });
});
