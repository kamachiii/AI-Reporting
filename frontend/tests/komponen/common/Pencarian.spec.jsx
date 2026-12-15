import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import BilahCari from '../../../src/components/Admin/common/BilahCari';
import KolomCari from '../../../src/components/Admin/common/KolomCari';

function BilahTerkendali({ awal = '', onUbah, onBersihkan, children }) {
  const [nilai, setNilai] = useState(awal);
  return (
    <BilahCari id="cari-uji" label="Cari perusahaan" placeholder="Nama atau kode…" nilai={nilai}
      onUbah={(v) => { onUbah?.(v); setNilai(v); }}
      onBersihkan={() => { onBersihkan?.(); setNilai(''); }}>
      {children}
    </BilahCari>
  );
}

describe('BilahCari', () => {
  it('kolom cari bernama dari label, memakai placeholder, dan id yang diberikan', () => {
    render(<BilahCari id="cari-uji" label="Cari perusahaan" placeholder="Nama atau kode…" nilai="" onUbah={() => {}} />);
    const kolom = screen.getByRole('searchbox', { name: 'Cari perusahaan' });
    expect(kolom).toHaveAttribute('placeholder', 'Nama atau kode…');
    expect(kolom).toHaveAttribute('id', 'cari-uji');
    expect(screen.getByRole('region', { name: 'Pencarian dan aksi' })).toBeInTheDocument();
  });

  it('mengetik memanggil onUbah dengan teks terbaru', async () => {
    const onUbah = vi.fn();
    render(<BilahTerkendali onUbah={onUbah} />);
    await userEvent.setup().type(screen.getByRole('searchbox'), 'acme');
    expect(onUbah).toHaveBeenLastCalledWith('acme');
    expect(screen.getByRole('searchbox')).toHaveValue('acme');
  });

  it('tombol bersihkan hanya ada saat kolom berisi dan memanggil onBersihkan', async () => {
    const onBersihkan = vi.fn();
    const pengguna = userEvent.setup();
    render(<BilahTerkendali onBersihkan={onBersihkan} />);
    expect(screen.queryByRole('button', { name: 'Bersihkan pencarian' })).not.toBeInTheDocument();
    await pengguna.type(screen.getByRole('searchbox'), 'x');
    await pengguna.click(screen.getByRole('button', { name: 'Bersihkan pencarian' }));
    expect(onBersihkan).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('searchbox')).toHaveValue('');
    expect(screen.queryByRole('button', { name: 'Bersihkan pencarian' })).not.toBeInTheDocument();
  });

  it('menampilkan aksi halaman (children) di samping kolom cari', () => {
    render(<BilahTerkendali><button type="button">Tambah perusahaan</button></BilahTerkendali>);
    expect(screen.getByRole('button', { name: 'Tambah perusahaan' })).toBeInTheDocument();
  });
});

describe('KolomCari', () => {
  function Terkendali({ onUbah, onBersihkan, awal = '', ...sisa }) {
    const [nilai, setNilai] = useState(awal);
    return <KolomCari nilai={nilai} onUbah={(v) => { onUbah?.(v); setNilai(v); }} onBersihkan={onBersihkan && (() => { onBersihkan(); setNilai(''); })} {...sisa} />;
  }

  it('namanya dari label, atau dari placeholder bila label tidak diberikan', () => {
    const { rerender } = render(<KolomCari nilai="" onUbah={() => {}} placeholder="Cari model…" />);
    expect(screen.getByRole('searchbox', { name: 'Cari model…' })).toBeInTheDocument();
    rerender(<KolomCari nilai="" onUbah={() => {}} placeholder="Cari…" label="Cari model AI" />);
    expect(screen.getByRole('searchbox', { name: 'Cari model AI' })).toBeInTheDocument();
  });

  it('mengetik memanggil onUbah', async () => {
    const onUbah = vi.fn();
    render(<Terkendali onUbah={onUbah} placeholder="Cari…" />);
    await userEvent.setup().type(screen.getByRole('searchbox'), 'ab');
    expect(onUbah).toHaveBeenNthCalledWith(1, 'a');
    expect(onUbah).toHaveBeenNthCalledWith(2, 'ab');
  });

  it('tombol "Kosongkan pencarian" hanya muncul bila ada onBersihkan dan teks', async () => {
    const onBersihkan = vi.fn();
    const pengguna = userEvent.setup();
    const { unmount } = render(<Terkendali placeholder="Cari…" awal="abc" />);
    expect(screen.queryByRole('button', { name: 'Kosongkan pencarian' })).not.toBeInTheDocument(); // tanpa onBersihkan
    unmount();

    render(<Terkendali placeholder="Cari…" onBersihkan={onBersihkan} />);
    expect(screen.queryByRole('button', { name: 'Kosongkan pencarian' })).not.toBeInTheDocument(); // kosong
    await pengguna.type(screen.getByRole('searchbox'), 'abc');
    await pengguna.click(screen.getByRole('button', { name: 'Kosongkan pencarian' }));
    expect(onBersihkan).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('searchbox')).toHaveValue('');
  });

  it('meneruskan onKeyDown dan inputRef ke <input>', async () => {
    const onKeyDown = vi.fn();
    const inputRef = { current: null };
    render(<KolomCari nilai="" onUbah={() => {}} placeholder="Cari…" onKeyDown={onKeyDown} inputRef={inputRef} />);
    expect(inputRef.current).toBe(screen.getByRole('searchbox'));
    await userEvent.setup().type(screen.getByRole('searchbox'), '{Enter}');
    expect(onKeyDown).toHaveBeenCalledWith(expect.objectContaining({ key: 'Enter' }));
  });
});
