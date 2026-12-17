import { describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import useHakKategori from '../../../src/components/Admin/kategori/useHakKategori';

// Referensi pohon dan grant harus stabil antar-render: hook menyinkronkan pilihan saat identitasnya berganti.
const POHON = [
  { id: 1, nama: 'Keuangan', kode: 'finance', children: [
    { id: 2, nama: 'Jurnal', kode: 'finance/jurnal', children: [] },
    { id: 3, nama: 'Kas', kode: 'finance/kas', children: [] },
  ] },
  { id: 4, nama: 'Servis', kode: 'servis', children: [
    { id: 5, nama: 'Piutang Servis', kode: 'servis/piutang', children: [] },
  ] },
];
const node = (id) => ({ id });
const GRANT = { semua_cabang: { izin: [1] }, per_cabang: { JKT: { izin: [5], tolak: [3] } } };

const pasang = (props = {}) => renderHook((p) => useHakKategori({ kategori: POHON, grant: GRANT, branch: '', tanya: vi.fn(async () => true), ...p }), { initialProps: props });
const urut = (set) => [...set].sort((a, b) => a - b);

describe('sinkron dari grant', () => {
  it('menyimpan induk berarti seluruh turunannya tercentang, dan belum dianggap berubah', () => {
    const { result } = pasang();
    expect(urut(result.current.dipilih)).toEqual([1, 2, 3]);
    expect(result.current.kotor).toBe(false);
    expect(result.current.simpanIds).toEqual([1]);
    expect(result.current.totalDipilih).toBe(3);
    expect(result.current.totalEfektif).toBe(3);
  });

  it('berpindah cabang memuat ulang pilihan cabang itu, termasuk yang dicabut', () => {
    const { result, rerender } = pasang();
    rerender({ branch: 'JKT' });
    expect(urut(result.current.dipilih)).toEqual([5]);
    expect(urut(result.current.ditolak)).toEqual([3]);
    expect(result.current.kotor).toBe(false);
  });

  it('efek cabang = hak semua cabang + hak cabang, dikurangi yang dicabut di cabang itu', () => {
    // semua cabang memberi 1,2,3; cabang menambah 5 dan mencabut 3.
    const { result } = pasang({ branch: 'JKT' });
    expect(urut(result.current.efektifCabang)).toEqual([1, 2, 5]);
    expect(result.current.totalEfektif).toBe(3);
  });

  it('angka efektif cabang ikut berubah saat hak cabang diubah di layar', () => {
    const { result } = pasang({ branch: 'JKT' });
    act(() => result.current.toggleNode(node(4)));
    expect(urut(result.current.efektifCabang)).toEqual([1, 2, 4, 5]);
    expect(result.current.totalEfektif).toBe(4);
  });

  it('memasang hook dengan grant yang sudah ada langsung memuat pilihannya (bukan kosong)', () => {
    const { result } = pasang({ branch: '' });
    expect(result.current.dipilih.size).toBeGreaterThan(0);
  });

  it('tanpa grant, pilihan tetap kosong', () => {
    const { result } = pasang({ grant: null });
    expect(result.current.dipilih.size).toBe(0);
    expect(result.current.kotor).toBe(false);
  });
});

describe('centang dan cabut', () => {
  it('mencentang anak sebagian membuat induk berstatus sebagian; menandai ulang mengembalikannya tidak kotor', () => {
    const { result } = pasang();
    act(() => result.current.toggleNode(node(2)));
    expect(urut(result.current.dipilih)).toEqual([1, 3]);
    expect(result.current.statusNode({ id: 1 })).toBe('sebagian');
    expect(result.current.kotor).toBe(true);
    act(() => result.current.toggleNode(node(2)));
    expect(result.current.kotor).toBe(false);
  });

  it('klik induk penuh mengosongkan seluruh subtree; klik induk sebagian melengkapinya', () => {
    const { result } = pasang();
    act(() => result.current.toggleNode(node(1)));
    expect(result.current.dipilih.size).toBe(0);
    act(() => result.current.toggleNode(node(2)));
    expect(result.current.statusNode({ id: 1 })).toBe('sebagian');
    act(() => result.current.toggleNode(node(1)));
    expect(urut(result.current.dipilih)).toEqual([1, 2, 3]);
  });

  it('menghitung turunan dan yang terpilih per simpul', () => {
    const { result } = pasang();
    expect(result.current.jumlahTurunan(node(1))).toBe(2);
    expect(result.current.jumlahTerpilih(node(1))).toBe(3);
    expect(result.current.jumlahTerpilih(node(4))).toBe(0);
    expect(result.current.statusNode({ id: 4 })).toBe('kosong');
  });

  it('mencabut di cabang menutup kategori itu sekaligus melepas centang pemberiannya', () => {
    const { result } = pasang({ branch: 'JKT' });
    act(() => result.current.toggleNode(node(4)));
    expect(urut(result.current.dipilih)).toEqual([4, 5]);
    act(() => result.current.toggleTolak(node(4)));
    expect(urut(result.current.ditolak)).toEqual([3, 4, 5]);
    expect(result.current.dipilih.size).toBe(0);
    act(() => result.current.toggleTolak(node(4)));
    expect(urut(result.current.ditolak)).toEqual([3]);
  });

  it('induk yang belum diberikan penuh mulai terlipat; lipat dan buka simpul pohon bisa dibalik', () => {
    const { result } = pasang();
    expect(result.current.lipat.has(4)).toBe(true);
    expect(result.current.lipat.has(1)).toBe(false);
    act(() => result.current.toggleLipat(node(1)));
    expect(result.current.lipat.has(1)).toBe(true);
    act(() => result.current.toggleLipat(node(1)));
    expect(result.current.lipat.has(1)).toBe(false);
  });
});

describe('pencarian dan aksi massal', () => {
  it('hasil cari hanya baris yang cocok, tanpa leluhur yang cuma jadi konteks', () => {
    const { result } = pasang();
    act(() => result.current.setCari('piutang'));
    expect(result.current.hasilCari.map((n) => n.id)).toEqual([5]);
    expect(result.current.tampilKategori.map((n) => n.id)).toEqual([4, 5]);
  });

  it('pilihSemuaHasil memberi hasil pencarian beserta turunannya; tanpa hasil tidak mengubah apa pun', () => {
    const { result } = pasang();
    act(() => result.current.pilihSemuaHasil());
    expect(urut(result.current.dipilih)).toEqual([1, 2, 3]);
    act(() => result.current.setCari('servis'));
    act(() => result.current.pilihSemuaHasil());
    expect(urut(result.current.dipilih)).toEqual([1, 2, 3, 4, 5]);
  });

  it('kosongkanHasil meminta konfirmasi; ditolak berarti tidak ada yang dilepas', async () => {
    const tanya = vi.fn(async () => false);
    const { result } = pasang({ tanya });
    act(() => result.current.setCari('jurnal'));
    await act(async () => { await result.current.kosongkanHasil(); });
    expect(tanya).toHaveBeenCalledWith(expect.objectContaining({ judul: 'Kosongkan hasil pencarian?', teksYa: 'Kosongkan' }));
    expect(urut(result.current.dipilih)).toEqual([1, 2, 3]);
  });

  it('kosongkanHasil yang disetujui melepas baris yang cocok saja', async () => {
    const { result } = pasang();
    act(() => result.current.setCari('jurnal'));
    await act(async () => { await result.current.kosongkanHasil(); });
    expect(urut(result.current.dipilih)).toEqual([1, 3]);
  });

  it('kosongkanHasil tanpa hasil tidak bertanya', async () => {
    const tanya = vi.fn(async () => true);
    const { result } = pasang({ tanya });
    await act(async () => { await result.current.kosongkanHasil(); });
    expect(tanya).not.toHaveBeenCalled();
  });

  it('saringan "hanya yang diberikan" menampilkan baris tercentang saja', () => {
    const { result } = pasang();
    act(() => result.current.setHanyaDiberikan(true));
    expect(result.current.tampilKategori.map((n) => n.id)).toEqual([1, 2, 3]);
  });
});
