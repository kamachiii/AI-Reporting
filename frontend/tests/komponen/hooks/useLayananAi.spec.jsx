// Status layanan AI cabang: tanda "bermasalah" dari kegagalan penyedia pada permintaan pengguna sendiri tidak boleh
// dihapus oleh pemeriksaan yang lebih lama (sudah berjalan sebelum kegagalan) atau oleh balasan yang tidak
// menyatakan pulih secara eksplisit. Hanya balasan `bermasalah: false` dari pemeriksaan yang dimulai SESUDAH
// penandaan yang menghapusnya.
import { describe, expect, it } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';
import { server, http, HttpResponse, API } from '../server.js';
import { useLayananAi } from '../../../src/hooks/useLayananAi';

// Balasan /chat/layanan-ai dikendalikan tes: tiap panggilan menunggu `lepas(balasan)` dari tes.
function layananTerkendali() {
  const menunggu = [];
  server.use(http.get(`${API}/chat/layanan-ai`, () => new Promise((selesai) => { menunggu.push(selesai); })));
  return {
    menunggu,
    lepas: (indeks, badan) => menunggu[indeks](HttpResponse.json(badan)),
  };
}

async function siapkan() {
  const layanan = layananTerkendali();
  const hook = renderHook(() => useLayananAi('TST_01'));
  await waitFor(() => expect(layanan.menunggu).toHaveLength(1)); // pemeriksaan awal saat mount
  return { layanan, hook };
}

describe('useLayananAi', () => {
  it('pemeriksaan awal yang melaporkan masalah menyalakan peringatan', async () => {
    const { layanan, hook } = await siapkan();
    expect(hook.result.current.bermasalah).toBe(false);
    act(() => layanan.lepas(0, { bermasalah: true }));
    await waitFor(() => expect(hook.result.current.bermasalah).toBe(true));
  });

  it('pemeriksaan yang sudah berjalan sebelum kegagalan tidak menghapus tanda, walau melaporkan sehat', async () => {
    const { layanan, hook } = await siapkan();
    act(() => hook.result.current.tandaiBermasalah());
    expect(hook.result.current.bermasalah).toBe(true);
    act(() => layanan.lepas(0, { bermasalah: false })); // balasan pemeriksaan lama tiba terlambat
    await new Promise((r) => setTimeout(r, 50));
    expect(hook.result.current.bermasalah).toBe(true);
  });

  it('balasan tanpa pernyataan pulih yang eksplisit (kosong, bentuk lain) tidak menghapus tanda', async () => {
    const { layanan, hook } = await siapkan();
    act(() => layanan.lepas(0, { bermasalah: false }));
    act(() => hook.result.current.tandaiBermasalah());
    let pemeriksaan;
    act(() => { pemeriksaan = hook.result.current.periksa(); });
    await waitFor(() => expect(layanan.menunggu).toHaveLength(2));
    act(() => layanan.lepas(1, {}));
    await pemeriksaan;
    expect(hook.result.current.bermasalah).toBe(true);
  });

  it('pemeriksaan yang dimulai sesudah penandaan dan menyatakan bermasalah:false menghapus tanda', async () => {
    const { layanan, hook } = await siapkan();
    act(() => layanan.lepas(0, { bermasalah: false }));
    act(() => hook.result.current.tandaiBermasalah());
    expect(hook.result.current.bermasalah).toBe(true);
    let pemeriksaan;
    act(() => { pemeriksaan = hook.result.current.periksa(); });
    await waitFor(() => expect(layanan.menunggu).toHaveLength(2));
    act(() => layanan.lepas(1, { bermasalah: false }));
    await pemeriksaan;
    await waitFor(() => expect(hook.result.current.bermasalah).toBe(false));
  });
});
