import { describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import useAksi from '../../../src/hooks/useAksi';
import { notify } from '../../../src/utils/notification';

describe('useAksi', () => {
  it('sukses: status sedang naik lalu turun, toast sukses, hasil dikembalikan', async () => {
    const sukses = vi.spyOn(notify, 'success').mockImplementation(() => {});
    const { result } = renderHook(() => useAksi());
    let lepas; const tertahan = new Promise((r) => { lepas = r; });
    let balasan;
    act(() => { balasan = result.current.jalankan(() => tertahan, { sukses: (d) => `ok ${d}` }); });
    expect(result.current.sedang).toBe(true);
    await act(async () => { lepas(7); await balasan; });
    expect(result.current.sedang).toBe(false);
    expect(await balasan).toEqual({ ok: true, data: 7 });
    expect(sukses).toHaveBeenCalledWith('ok 7');
  });

  it('galat: memakai detail dari backend, lalu pesan bawaan; tidak melempar', async () => {
    const galat = vi.spyOn(notify, 'error').mockImplementation(() => {});
    const { result } = renderHook(() => useAksi());
    let hasil;
    await act(async () => { hasil = await result.current.jalankan(() => Promise.reject({ response: { data: { detail: 'Nama dipakai' } } }), { gagal: 'Gagal menyimpan' }); });
    expect(galat).toHaveBeenLastCalledWith('Nama dipakai');
    expect(hasil.ok).toBe(false);
    await act(async () => { await result.current.jalankan(() => Promise.reject(new Error('putus')), { gagal: 'Gagal menyimpan' }); });
    expect(galat).toHaveBeenLastCalledWith('Gagal menyimpan');
    expect(result.current.sedang).toBe(false);
  });

  it('tanpa pesan: tidak ada toast sama sekali', async () => {
    const sukses = vi.spyOn(notify, 'success').mockImplementation(() => {});
    const galat = vi.spyOn(notify, 'error').mockImplementation(() => {});
    const { result } = renderHook(() => useAksi());
    await act(async () => { await result.current.jalankan(async () => 1); });
    await act(async () => { await result.current.jalankan(() => Promise.reject(new Error('x'))); });
    expect(sukses).not.toHaveBeenCalled();
    expect(galat).not.toHaveBeenCalled();
  });

  it('gagal sebagai fungsi menerima galat', async () => {
    const galat = vi.spyOn(notify, 'error').mockImplementation(() => {});
    const { result } = renderHook(() => useAksi());
    await act(async () => { await result.current.jalankan(() => Promise.reject(new Error('putus')), { gagal: (e) => `Gagal: ${e.message}` }); });
    expect(galat).toHaveBeenCalledWith('Gagal: putus');
  });
});
