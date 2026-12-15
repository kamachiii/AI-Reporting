import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import SortableHeader from '../../../src/components/Admin/common/SortableHeader';
import SortIcon from '../../../src/components/Admin/common/SortIcon';
import KolomUrut from '../../../src/components/Admin/common/KolomUrut';

// Judul kolom harus berada di dalam <table><thead><tr> agar jadi columnheader yang valid.
const dalamTabel = (isi) => render(<table><thead><tr>{isi}</tr></thead></table>);

describe('SortableHeader', () => {
  it('menjadi columnheader berisi tombol, dan klik memanggil onClick', async () => {
    const onClick = vi.fn();
    dalamTabel(<SortableHeader columnKey="nama" sortConfig={{ key: 'nama', direction: 'asc' }} onClick={onClick}>Nama</SortableHeader>);
    await userEvent.setup().click(screen.getByRole('button', { name: 'Nama' }));
    expect(onClick).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('columnheader')).toBeInTheDocument();
  });

  it('aria-sort mengikuti arah urutan hanya pada kolom yang sedang diurutkan', () => {
    dalamTabel(
      <>
        <SortableHeader columnKey="a" sortConfig={{ key: 'a', direction: 'asc' }}>A</SortableHeader>
        <SortableHeader columnKey="b" sortConfig={{ key: 'a', direction: 'asc' }}>B</SortableHeader>
        <SortableHeader columnKey="c" sortConfig={{ key: 'c', direction: 'desc' }}>C</SortableHeader>
        <SortableHeader columnKey="d">D</SortableHeader>
      </>,
    );
    expect(screen.getByRole('columnheader', { name: 'A' })).toHaveAttribute('aria-sort', 'ascending');
    expect(screen.getByRole('columnheader', { name: 'B' })).toHaveAttribute('aria-sort', 'none');
    expect(screen.getByRole('columnheader', { name: 'C' })).toHaveAttribute('aria-sort', 'descending');
    expect(screen.getByRole('columnheader', { name: 'D' })).toHaveAttribute('aria-sort', 'none');
  });
});

describe('SortIcon', () => {
  const ikon = (c) => c.querySelector('svg');

  it('menampilkan tiga bentuk berbeda: netral, naik, dan turun, semuanya tersembunyi dari pembaca layar', () => {
    const netral = render(<SortIcon columnKey="a" sortConfig={{ key: 'lain', direction: 'asc' }} />).container;
    const naik = render(<SortIcon columnKey="a" sortConfig={{ key: 'a', direction: 'asc' }} />).container;
    const turun = render(<SortIcon columnKey="a" sortConfig={{ key: 'a', direction: 'desc' }} />).container;
    const kelas = [netral, naik, turun].map((c) => ikon(c).getAttribute('class'));
    expect(new Set(kelas).size).toBe(3);
    [netral, naik, turun].forEach((c) => expect(ikon(c)).toHaveAttribute('aria-hidden', 'true'));
  });

  it('tanpa sortConfig tampil netral (sama dengan kolom yang tidak diurutkan)', () => {
    const a = render(<SortIcon columnKey="a" />).container;
    const b = render(<SortIcon columnKey="a" sortConfig={{ key: 'x', direction: 'desc' }} />).container;
    expect(ikon(a).getAttribute('class')).toBe(ikon(b).getAttribute('class'));
  });
});

describe('KolomUrut', () => {
  it('klik memanggil onUrut dengan kunci kolomnya', async () => {
    const onUrut = vi.fn();
    dalamTabel(<KolomUrut kunci="tanggal" urutan={{ key: 'nama', direction: 'asc' }} onUrut={onUrut}>Tanggal</KolomUrut>);
    await userEvent.setup().click(screen.getByRole('button', { name: 'Tanggal' }));
    expect(onUrut).toHaveBeenCalledWith('tanggal');
  });

  it('aria-sort ikut urutan aktif', () => {
    dalamTabel(<KolomUrut kunci="nama" urutan={{ key: 'nama', direction: 'desc' }} onUrut={() => {}}>Nama</KolomUrut>);
    expect(screen.getByRole('columnheader', { name: 'Nama' })).toHaveAttribute('aria-sort', 'descending');
  });
});
