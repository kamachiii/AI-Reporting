import { describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import useAktivasiSumber from '../../../src/components/Admin/kategori/useAktivasiSumber';

const ITEM = { id: 9, name: 'DB Aktif' };

function pasang({ tanya }) {
  let selesaiMode;
  const setModeSumber = vi.fn(() => new Promise((r) => { selesaiMode = r; }));
  const muatSumber = vi.fn(async () => {});
  const setVersi = vi.fn();
  const setSibuk = vi.fn();
  const hook = renderHook(() => useAktivasiSumber({
    layanan: { ambilPratinjauAktivasi: vi.fn(), setModeSumber },
    muatSumber, setVersi, setSibuk, tanya,
  }));
  return { hook, setModeSumber, muatSumber, setVersi, selesai: () => selesaiMode() };
}

describe('useAktivasiSumber.kembalikanKeLama', () => {
  it('baru selesai setelah mode berhasil diubah dan data dimuat ulang (ubahMode di-await)', async () => {
    const { hook, setModeSumber, muatSumber, setVersi, selesai } = pasang({ tanya: vi.fn(async () => true) });
    let kelar = false;
    let janji;
    act(() => { janji = hook.result.current.kembalikanKeLama(ITEM).then(() => { kelar = true; }); });
    await vi.waitFor(() => expect(setModeSumber).toHaveBeenCalledWith(9, 'lama'));
    // Permintaan mode masih berjalan: fungsi belum boleh dianggap selesai.
    await Promise.resolve();
    expect(kelar).toBe(false);
    expect(setVersi).not.toHaveBeenCalled();

    await act(async () => { selesai(); await janji; });
    expect(kelar).toBe(true);
    expect(muatSumber).toHaveBeenCalledTimes(1);
    expect(setVersi).toHaveBeenCalledTimes(1);
  });

  it('tidak mengubah mode bila pengguna membatalkan konfirmasi', async () => {
    const { hook, setModeSumber } = pasang({ tanya: vi.fn(async () => false) });
    await act(async () => { await hook.result.current.kembalikanKeLama(ITEM); });
    expect(setModeSumber).not.toHaveBeenCalled();
  });
});
