import { describe, expect, it, vi } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';
import useResource from '../../../src/hooks/useResource';

describe('useResource', () => {
  it('mulai dalam keadaan memuat lalu berisi data setelah loader selesai', async () => {
    const loader = vi.fn().mockResolvedValue([1, 2, 3]);
    const { result } = renderHook(() => useResource(loader));
    expect(result.current).toMatchObject({ loading: true, data: null, error: null });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.data).toEqual([1, 2, 3]);
    expect(result.current.error).toBeNull();
    expect(loader).toHaveBeenCalledTimes(1);
  });

  it('loader menerima AbortSignal', async () => {
    const loader = vi.fn().mockResolvedValue('ok');
    const { result } = renderHook(() => useResource(loader));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(loader.mock.calls[0][0]).toBeInstanceOf(AbortSignal);
  });

  it('galat disimpan di error dan tidak mengisi data', async () => {
    const galat = new Error('gagal');
    const loader = vi.fn().mockRejectedValue(galat); // identitas loader harus stabil antar-render
    const { result } = renderHook(() => useResource(loader));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.error).toBe(galat);
    expect(result.current.data).toBeNull();
  });

  it('reload memuat ulang, menghapus galat, dan mempertahankan data lama selama memuat', async () => {
    const loader = vi.fn()
      .mockResolvedValueOnce('pertama')
      .mockRejectedValueOnce(new Error('putus'))
      .mockResolvedValueOnce('ketiga');
    const { result } = renderHook(() => useResource(loader));
    await waitFor(() => expect(result.current.data).toBe('pertama'));

    await act(async () => { await result.current.reload(); });
    // Gagal memuat ulang: data terakhir tetap ada, galat tercatat.
    expect(result.current.error).toBeInstanceOf(Error);
    expect(result.current.data).toBe('pertama');

    let selesai;
    await act(async () => { selesai = result.current.reload(); });
    await act(async () => { await selesai; });
    expect(result.current.data).toBe('ketiga');
    expect(result.current.error).toBeNull();
    expect(loader).toHaveBeenCalledTimes(3);
  });

  it('autoLoad=false tidak memanggil loader sampai reload dipanggil', async () => {
    const loader = vi.fn().mockResolvedValue('data');
    const { result } = renderHook(() => useResource(loader, { autoLoad: false }));
    await act(async () => { await Promise.resolve(); });
    expect(loader).not.toHaveBeenCalled();
    await act(async () => { await result.current.reload(); });
    expect(loader).toHaveBeenCalledTimes(1);
    expect(result.current.data).toBe('data');
  });

  it('updateData mengubah data yang sudah dimuat tanpa memanggil loader lagi', async () => {
    const loader = vi.fn().mockResolvedValue([{ id: 1 }]);
    const { result } = renderHook(() => useResource(loader));
    await waitFor(() => expect(result.current.data).toEqual([{ id: 1 }]));
    act(() => result.current.updateData((lama) => [...lama, { id: 2 }]));
    expect(result.current.data).toEqual([{ id: 1 }, { id: 2 }]);
    expect(loader).toHaveBeenCalledTimes(1);
  });

  it('hasil lama diabaikan bila loader diganti (sumber berbeda tidak menampilkan data sumber sebelumnya)', async () => {
    let lepasLama;
    const lama = vi.fn(() => new Promise((resolve) => { lepasLama = resolve; }));
    const baru = vi.fn().mockResolvedValue('baru');
    const { result, rerender } = renderHook(({ loader }) => useResource(loader), { initialProps: { loader: lama } });
    await waitFor(() => expect(lama).toHaveBeenCalled());
    rerender({ loader: baru });
    await waitFor(() => expect(result.current.data).toBe('baru'));
    await act(async () => { lepasLama('lama'); await Promise.resolve(); });
    expect(result.current.data).toBe('baru');
  });

  it('melepas (membatalkan) permintaan saat komponen dilepas: hasil terlambat tidak menimbulkan galat', async () => {
    let selesaikan;
    const loader = vi.fn((signal) => new Promise((resolve) => { selesaikan = () => resolve({ batal: signal.aborted }); }));
    const { unmount } = renderHook(() => useResource(loader));
    await waitFor(() => expect(loader).toHaveBeenCalled());
    const signal = loader.mock.calls[0][0];
    unmount();
    expect(signal.aborted).toBe(true);
    await act(async () => { selesaikan(); await Promise.resolve(); });
  });
});
