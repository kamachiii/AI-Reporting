import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';

const notify = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }));
vi.mock('../../../src/utils/notification', () => ({ notify }));

import useEditKategori from '../../../src/components/Admin/kategori/useEditKategori';

const POHON = [
  { id: 1, nama: 'Keuangan', kode: 'finance', children: [{ id: 2, nama: 'Jurnal', kode: 'finance/jurnal', children: [] }] },
];
const galat = (detail) => Object.assign(new Error('x'), { response: { data: { detail } } });

function pasang(tanya = vi.fn(async () => true)) {
  const layanan = { buatKategori: vi.fn(async () => ({})), ubahKategori: vi.fn(async () => ({})), hapusKategoriDiServer: vi.fn(async () => ({})) };
  const muatKategori = vi.fn(async () => {});
  const muatSumber = vi.fn(async () => {});
  const setSibuk = vi.fn();
  const hook = renderHook(() => useEditKategori({ pohon: POHON, layanan, muatKategori, muatSumber, setSibuk, tanya }));
  return { ...hook, layanan, muatKategori, muatSumber, setSibuk, tanya };
}
const kirim = () => ({ preventDefault: vi.fn() });

beforeEach(() => vi.resetAllMocks());

describe('tambah kategori', () => {
  it('tambahSub membuka form dengan induk terisi; bukaTambah dan tutupTambah mengosongkannya', () => {
    const { result } = pasang();
    act(() => result.current.tambahSub({ id: 7 }));
    expect(result.current.tambahTerbuka).toBe(true);
    expect(result.current.baru).toEqual({ nama: '', kode: '', parent: '7' });
    act(() => result.current.bukaTambah());
    expect(result.current.baru.parent).toBe('');
    act(() => result.current.setBaru({ nama: 'x', kode: 'y', parent: '1' }));
    act(() => result.current.tutupTambah());
    expect(result.current.tambahTerbuka).toBe(false);
    expect(result.current.baru).toEqual({ nama: '', kode: '', parent: '' });
  });

  it('nama kosong tidak dikirim ke server', async () => {
    const { result, layanan } = pasang();
    act(() => result.current.setBaru({ nama: '   ', kode: '', parent: '' }));
    const peristiwa = kirim();
    await act(async () => { await result.current.tambahKategori(peristiwa); });
    expect(peristiwa.preventDefault).toHaveBeenCalled();
    expect(layanan.buatKategori).not.toHaveBeenCalled();
  });

  it('mengirim badan yang dirapikan, lalu menutup form, memuat ulang, dan memberi tahu', async () => {
    const { result, layanan, muatKategori, setSibuk } = pasang();
    act(() => result.current.tambahSub({ id: 1 }));
    act(() => result.current.setBaru({ nama: '  Piutang  ', kode: '', parent: '1' }));
    await act(async () => { await result.current.tambahKategori(kirim()); });
    expect(layanan.buatKategori).toHaveBeenCalledWith({ nama: 'Piutang', kode: null, parent_id: 1 });
    expect(result.current.tambahTerbuka).toBe(false);
    expect(muatKategori).toHaveBeenCalledTimes(1);
    expect(notify.success).toHaveBeenCalledWith('Kategori ditambahkan.');
    expect(setSibuk.mock.calls.map((c) => c[0])).toEqual([true, false]);
  });

  it('gagal: form tetap terbuka berisi isian, galat server ditampilkan, status sibuk dilepas', async () => {
    const { result, layanan, muatKategori, setSibuk } = pasang();
    layanan.buatKategori.mockRejectedValue(galat('Kode sudah ada.'));
    act(() => result.current.bukaTambah());
    act(() => result.current.setBaru({ nama: 'Kas', kode: 'kas', parent: '' }));
    await act(async () => { await result.current.tambahKategori(kirim()); });
    expect(notify.error).toHaveBeenCalledWith('Kode sudah ada.');
    expect(result.current.tambahTerbuka).toBe(true);
    expect(result.current.baru.nama).toBe('Kas');
    expect(muatKategori).not.toHaveBeenCalled();
    expect(setSibuk).toHaveBeenLastCalledWith(false);
  });
});

describe('ubah nama', () => {
  it('nama kosong diabaikan; nama valid dikirim terpangkas lalu mode ubah ditutup', async () => {
    const { result, layanan } = pasang();
    act(() => result.current.setUbah({ id: 2, nama: '  ' }));
    await act(async () => { await result.current.simpanUbah(); });
    expect(layanan.ubahKategori).not.toHaveBeenCalled();
    act(() => result.current.setUbah({ id: 2, nama: ' Jurnal Umum ' }));
    await act(async () => { await result.current.simpanUbah(); });
    expect(layanan.ubahKategori).toHaveBeenCalledWith(2, { nama: 'Jurnal Umum' });
    expect(result.current.ubah).toBeNull();
    expect(notify.success).toHaveBeenCalledWith('Nama kategori diperbarui.');
  });

  it('Escape menutup mode ubah hanya selama mode itu aktif', () => {
    const { result } = pasang();
    act(() => result.current.setUbah({ id: 2, nama: 'A' }));
    act(() => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' })); });
    expect(result.current.ubah).not.toBeNull();
    act(() => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); });
    expect(result.current.ubah).toBeNull();
  });

  it('gagal ubah: mode ubah tetap terbuka dan galat memakai kalimat bawaan tanpa detail', async () => {
    const { result, layanan } = pasang();
    layanan.ubahKategori.mockRejectedValue(new Error('x'));
    act(() => result.current.setUbah({ id: 2, nama: 'Baru' }));
    await act(async () => { await result.current.simpanUbah(); });
    expect(notify.error).toHaveBeenCalledWith('Kategori gagal diubah.');
    expect(result.current.ubah).not.toBeNull();
  });
});

describe('hapus', () => {
  it('menunggu konfirmasi; ditolak berarti tidak ada permintaan ke server', async () => {
    const { result, layanan } = pasang(vi.fn(async () => false));
    await act(async () => { await result.current.hapusKategori({ id: 2, nama: 'Jurnal' }); });
    expect(layanan.hapusKategoriDiServer).not.toHaveBeenCalled();
  });

  it('konfirmasi menyebut nama kategori dan syarat hapus, lalu menyegarkan kategori dan sumber sekaligus', async () => {
    const { result, layanan, muatKategori, muatSumber, tanya } = pasang();
    await act(async () => { await result.current.hapusKategori({ id: 2, nama: 'Jurnal' }); });
    const arg = tanya.mock.calls[0][0];
    expect(arg.pesan).toContain('"Jurnal"');
    expect(arg.pesan).toMatch(/permanen/);
    expect(layanan.hapusKategoriDiServer).toHaveBeenCalledWith(2);
    expect(muatKategori).toHaveBeenCalledTimes(1);
    expect(muatSumber).toHaveBeenCalledTimes(1);
    expect(notify.success).toHaveBeenCalledWith('Kategori dihapus.');
  });

  it('penolakan server (kategori masih dipakai) ditampilkan apa adanya dan data tidak disegarkan', async () => {
    const { result, layanan, muatKategori, setSibuk } = pasang();
    layanan.hapusKategoriDiServer.mockRejectedValue(galat('Kategori masih memiliki sub-kategori.'));
    await act(async () => { await result.current.hapusKategori({ id: 1, nama: 'Keuangan' }); });
    expect(notify.error).toHaveBeenCalledWith('Kategori masih memiliki sub-kategori.');
    expect(muatKategori).not.toHaveBeenCalled();
    expect(setSibuk).toHaveBeenLastCalledWith(false);
  });
});

describe('pencarian pohon', () => {
  it('menyaring pohon tetapi mempertahankan induk dari baris yang cocok', () => {
    const { result } = pasang();
    expect(result.current.datar).toHaveLength(2);
    act(() => result.current.setCariPohon('jurnal'));
    expect(result.current.pohonTampil).toHaveLength(1);
    expect(result.current.pohonTampil[0].children.map((n) => n.id)).toEqual([2]);
  });
});
