import { describe, expect, it } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import useDaftarTabel from '../../../src/hooks/useDaftarTabel';

const items = [
  { id: 1, nama: 'Cabang Jakarta', status: 'aktif' },
  { id: 2, nama: 'Cabang Bandung', status: 'nonaktif' },
  { id: 3, nama: 'Cabang Surabaya', status: 'aktif' },
  { id: 4, nama: 'Toko Medan', status: 'aktif' },
  { id: 5, nama: 'Toko Makassar', status: 'nonaktif' },
];
// Harus stabil antar-render (kontrak hook).
const nilaiCari = (i) => [i.nama, i.status];
const hanyaAktif = (i) => i.status === 'aktif';
const urutanAwal = { key: 'nama', direction: 'asc' };

const pasang = (props) => renderHook((p) => useDaftarTabel({ items, nilaiCari, urutanAwal, ukuranHalaman: 2, ...p }), { initialProps: props });
const namaHalaman = (r) => r.current.hasil.items.map((i) => i.nama);

describe('useDaftarTabel', () => {
  it('mengurutkan sesuai urutan awal dan membagi per halaman', () => {
    const { result } = pasang({});
    expect(namaHalaman(result)).toEqual(['Cabang Bandung', 'Cabang Jakarta']);
    expect(result.current.halaman).toBe(1);
    expect(result.current.paginasi).toMatchObject({ page: 1, totalPages: 3, totalItems: 5, pageSize: 2 });
  });

  it('ubahUrutan: kolom baru naik, kolom sama berbalik turun', () => {
    const { result } = pasang({});
    act(() => result.current.ubahUrutan('id'));
    expect(result.current.urutan).toEqual({ key: 'id', direction: 'asc' });
    expect(namaHalaman(result)).toEqual(['Cabang Jakarta', 'Cabang Bandung']);
    act(() => result.current.ubahUrutan('id'));
    expect(result.current.urutan).toEqual({ key: 'id', direction: 'desc' });
    expect(namaHalaman(result)).toEqual(['Toko Makassar', 'Toko Medan']);
  });

  it('akses memetakan kolom turunan ke pengambil nilainya', () => {
    const akses = { panjang: (i) => i.nama.length };
    const { result } = pasang({ akses, urutanAwal: { key: 'panjang', direction: 'asc' } });
    expect(result.current.terurut[0].nama).toBe('Toko Medan');
  });

  it('pencarian menyaring (tanpa membedakan huruf) dan total halaman menyesuaikan', () => {
    const { result } = pasang({ cari: 'TOKO' });
    expect(result.current.disaring.map((i) => i.id)).toEqual([4, 5]);
    expect(result.current.paginasi).toMatchObject({ totalItems: 2, totalPages: 1 });
  });

  it('pencarian mencocokkan semua nilai yang dikembalikan nilaiCari (mis. status)', () => {
    const { result } = pasang({ cari: 'nonaktif' });
    expect(result.current.disaring.map((i) => i.id)).toEqual([2, 5]);
  });

  it('saring tambahan digabung dengan pencarian', () => {
    const { result } = pasang({ cari: 'cabang', saring: hanyaAktif, kunciSaring: 'aktif' });
    expect(result.current.disaring.map((i) => i.id)).toEqual([1, 3]);
  });

  it('tanpa pencarian dan saringan, semua item lolos', () => {
    const { result } = pasang({});
    expect(result.current.disaring).toHaveLength(5);
  });

  it('setHalaman berpindah halaman', () => {
    const { result } = pasang({});
    act(() => result.current.setHalaman(2));
    expect(result.current.halaman).toBe(2);
    expect(namaHalaman(result)).toEqual(['Cabang Surabaya', 'Toko Makassar']);
    act(() => result.current.paginasi.onChange(3));
    expect(namaHalaman(result)).toEqual(['Toko Medan']);
  });

  it('halaman kembali ke 1 saat kata cari berubah', () => {
    const { result, rerender } = pasang({});
    act(() => result.current.setHalaman(3));
    expect(result.current.halaman).toBe(3);
    rerender({ cari: 'cabang' });
    expect(result.current.halaman).toBe(1);
  });

  it('halaman kembali ke 1 saat kunciSaring berubah', () => {
    const { result, rerender } = pasang({ saring: hanyaAktif, kunciSaring: 'aktif' });
    act(() => result.current.setHalaman(2));
    expect(result.current.halaman).toBe(2);
    rerender({ saring: () => true, kunciSaring: 'semua' });
    expect(result.current.halaman).toBe(1);
  });

  it('halaman dijepit ke rentang yang ada saat daftar menyusut', () => {
    const { result, rerender } = pasang({});
    act(() => result.current.setHalaman(3));
    rerender({ items: items.slice(0, 2) });
    expect(result.current.halaman).toBe(1);
    expect(result.current.hasil.items).toHaveLength(2);
  });

  it('item kosong menghasilkan satu halaman kosong', () => {
    const { result } = pasang({ items: [] });
    expect(result.current.hasil.items).toEqual([]);
    expect(result.current.paginasi).toMatchObject({ page: 1, totalPages: 1, totalItems: 0 });
  });

  it('tidak mengubah array sumber saat mengurutkan', () => {
    const sumber = [...items].reverse();
    const salinan = [...sumber];
    pasang({ items: sumber });
    expect(sumber).toEqual(salinan);
  });
});
