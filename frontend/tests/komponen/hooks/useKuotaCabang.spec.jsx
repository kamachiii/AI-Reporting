import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';

// Objek aksi harus stabil antar-render (dipakai sebagai dependensi effect), sama seperti useKuotaAI asli.
const aksi = vi.hoisted(() => ({ muatKuota: vi.fn(), simpanKuota: vi.fn(), resetKuota: vi.fn() }));
vi.mock('../../../src/components/Admin/kuota/useKuotaAI', () => ({ default: () => aksi }));

import useKuotaCabang from '../../../src/components/Admin/kuota/useKuotaCabang';

const TENANTS = [
  { branch_code: 'JKT', branch_name: 'Cabang Jakarta', company_name: 'PT Satu', quota_period: 'daily' },
  { branch_code: 'BDG', branch_name: 'Cabang Bandung', company_name: 'PT Satu', quota_period: 'daily' },
  { branch_code: 'MDN', branch_name: 'Cabang Medan', company_name: 'PT Dua', quota_period: 'daily' },
];
const galat = (detail) => Object.assign(new Error('Network Error'), { response: { data: { detail } } });
const submit = () => ({ preventDefault: vi.fn() });

async function pasang() {
  const hook = renderHook(() => useKuotaCabang());
  await waitFor(() => expect(hook.result.current.loading).toBe(false));
  return hook;
}

beforeEach(() => {
  vi.resetAllMocks();
  aksi.muatKuota.mockResolvedValue(TENANTS);
  aksi.simpanKuota.mockResolvedValue({});
  aksi.resetKuota.mockResolvedValue({});
});

describe('useKuotaCabang: memuat', () => {
  it('memuat daftar cabang dan membuka ringkasan semua cabang (belum ada yang dipilih)', async () => {
    const { result } = await pasang();
    expect(result.current.tenants).toEqual(TENANTS);
    expect(result.current.selectedTenant).toBeNull();
    expect(result.current.section).toBe('overview');
    expect(result.current.loadError).toBe('');
  });

  it('pesan galat memakai detail server, bukan "Network Error" milik axios', async () => {
    aksi.muatKuota.mockRejectedValue(galat('Hanya admin yang boleh melihat kuota.'));
    const { result } = await pasang();
    expect(result.current.loadError).toBe('Hanya admin yang boleh melihat kuota.');
  });

  it('tanpa detail server, galat muat memakai kalimat cadangan untuk pengguna', async () => {
    aksi.muatKuota.mockRejectedValue(new Error('Network Error'));
    const { result } = await pasang();
    expect(result.current.loadError).toMatch(/gagal dimuat/);
  });

  it('muat ulang mengosongkan galat lama dan mengambil data baru', async () => {
    aksi.muatKuota.mockRejectedValueOnce(new Error('x'));
    const { result } = await pasang();
    expect(result.current.loadError).not.toBe('');
    act(() => result.current.reloadTenants());
    expect(result.current.loading).toBe(true);
    expect(result.current.loadError).toBe('');
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.tenants).toEqual(TENANTS);
    expect(aksi.muatKuota).toHaveBeenCalledTimes(2);
  });

  it('cabang terpilih yang hilang setelah muat ulang kembali ke ringkasan', async () => {
    const { result } = await pasang();
    act(() => result.current.selectTenant('MDN'));
    expect(result.current.selectedTenant.branch_code).toBe('MDN');
    aksi.muatKuota.mockResolvedValue(TENANTS.slice(0, 2));
    act(() => result.current.reloadTenants());
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.selectedTenant).toBeNull();
  });
});

describe('useKuotaCabang: filter', () => {
  it('perusahaan menyaring cabang, dan mengganti perusahaan membuang cabang di luarnya', async () => {
    const { result } = await pasang();
    act(() => result.current.ubahPerusahaan(['PT Satu']));
    expect(result.current.dalamCakupan.map(t => t.branch_code)).toEqual(['JKT', 'BDG']);
    act(() => result.current.setFilterCabang(['JKT']));
    expect(result.current.kodeCabangRiwayat).toEqual(['JKT']);
    act(() => result.current.ubahPerusahaan(['PT Dua']));
    expect(result.current.filterCabang).toEqual([]);
    expect(result.current.dalamCakupan.map(t => t.branch_code)).toEqual(['MDN']);
  });

  it('tanpa filter, riwayat mencakup semua cabang tanpa menyebut kodenya; reset filter mengembalikannya', async () => {
    const { result } = await pasang();
    expect(result.current.kodeCabangRiwayat).toEqual([]);
    act(() => result.current.ubahPerusahaan(['PT Dua']));
    expect(result.current.kodeCabangRiwayat).toEqual(['MDN']);
    act(() => result.current.aturUlangFilter());
    expect(result.current.filterPerusahaan).toEqual([]);
    expect(result.current.kodeCabangRiwayat).toEqual([]);
  });
});

describe('useKuotaCabang: simpan', () => {
  async function bukaKuota() {
    const hook = await pasang();
    act(() => hook.result.current.selectTenant('JKT'));
    act(() => hook.result.current.pilihSeksi('quota'));
    return hook;
  }

  it('menyimpan hanya kolom seksi kuota untuk cabang terpilih, lalu memuat ulang', async () => {
    const { result } = await bukaKuota();
    act(() => result.current.setField('dailyTokenQuota', '5000'));
    await act(async () => { await result.current.handleSave(submit()); });
    expect(aksi.simpanKuota).toHaveBeenCalledTimes(1);
    const [kode, payload] = aksi.simpanKuota.mock.calls[0];
    expect(kode).toBe('JKT');
    expect(payload).toMatchObject({ daily_token_quota: 5000, quota_period: 'daily', quota_reset_time: '00:00' });
    expect(Object.keys(payload)).not.toContain('subscription_grace_days');
    expect(result.current.message).toEqual({ type: 'success', text: 'Kuota dan jadwal reset untuk Cabang Jakarta berhasil disimpan.' });
    expect(result.current.saving).toBe(false);
    await waitFor(() => expect(aksi.muatKuota).toHaveBeenCalledTimes(2));
  });

  it('seksi langganan menyimpan kolom langganan saja', async () => {
    const { result } = await pasang();
    act(() => result.current.selectTenant('JKT'));
    act(() => result.current.pilihSeksi('subscription'));
    act(() => result.current.setField('graceDays', '7'));
    await act(async () => { await result.current.handleSave(submit()); });
    const payload = aksi.simpanKuota.mock.calls[0][1];
    expect(payload).toMatchObject({ subscription_grace_days: 7, subscription_suspended: false });
    expect(Object.keys(payload)).not.toContain('daily_token_quota');
    expect(result.current.message.text).toMatch(/^Masa langganan AI untuk Cabang Jakarta/);
  });

  it('isian tidak valid ditolak di sisi klien tanpa memanggil server', async () => {
    const { result } = await bukaKuota();
    act(() => result.current.setField('dailyTokenQuota', '5'));
    await act(async () => { await result.current.handleSave(submit()); });
    expect(aksi.simpanKuota).not.toHaveBeenCalled();
    expect(result.current.formError).toMatch(/Batas token harus bilangan bulat/);
  });

  it('galat server ditampilkan dari detailnya dan tidak memuat ulang daftar', async () => {
    aksi.simpanKuota.mockRejectedValue(galat('Kuota melebihi paket.'));
    const { result } = await bukaKuota();
    await act(async () => { await result.current.handleSave(submit()); });
    expect(result.current.formError).toBe('Kuota melebihi paket.');
    expect(result.current.message).toBeNull();
    expect(result.current.saving).toBe(false);
    expect(aksi.muatKuota).toHaveBeenCalledTimes(1);
  });

  it('tanpa cabang terpilih, simpan tidak melakukan apa pun', async () => {
    const { result } = await pasang();
    await act(async () => { await result.current.handleSave(submit()); });
    expect(aksi.simpanKuota).not.toHaveBeenCalled();
  });

  it('pindah seksi membersihkan galat dan pesan seksi sebelumnya', async () => {
    const { result } = await bukaKuota();
    act(() => result.current.setField('dailyTokenQuota', '5'));
    await act(async () => { await result.current.handleSave(submit()); });
    expect(result.current.formError).not.toBe('');
    act(() => result.current.pilihSeksi('subscription'));
    expect(result.current.formError).toBe('');
    expect(result.current.message).toBeNull();
  });

  it('draf cabang lain tidak bocor: berpindah cabang memulai draf dari data cabang itu', async () => {
    const { result } = await bukaKuota();
    act(() => result.current.setField('dailyTokenQuota', '9999'));
    act(() => result.current.selectTenant('BDG'));
    expect(result.current.draft.dailyTokenQuota).toBe('');
  });
});

describe('useKuotaCabang: reset jendela', () => {
  async function pilihJakarta() {
    const hook = await pasang();
    act(() => hook.result.current.selectTenant('JKT'));
    return hook;
  }

  it('meminta konfirmasi dulu, lalu mereset cabang terpilih dan menutup konfirmasi', async () => {
    const { result } = await pilihJakarta();
    act(() => result.current.mintaReset());
    expect(result.current.confirmReset).toBe(true);
    expect(aksi.resetKuota).not.toHaveBeenCalled();
    await act(async () => { await result.current.handleReset(); });
    expect(aksi.resetKuota).toHaveBeenCalledWith('JKT');
    expect(result.current.confirmReset).toBe(false);
    expect(result.current.message.type).toBe('success');
    expect(result.current.resetting).toBe(false);
  });

  it('galat reset muncul sebagai pesan galat dan konfirmasi tetap terbuka', async () => {
    aksi.resetKuota.mockRejectedValue(galat('Reset ditolak.'));
    const { result } = await pilihJakarta();
    act(() => result.current.mintaReset());
    await act(async () => { await result.current.handleReset(); });
    expect(result.current.message).toEqual({ type: 'error', text: 'Reset ditolak.' });
    expect(result.current.confirmReset).toBe(true);
    expect(result.current.resetting).toBe(false);
  });

  it('kembali ke ringkasan melepas cabang, seksi, dan pesan', async () => {
    const { result } = await pilihJakarta();
    act(() => result.current.pilihSeksi('quota'));
    act(() => result.current.kembaliKeRingkasan());
    expect(result.current.selectedTenant).toBeNull();
    expect(result.current.section).toBe('overview');
  });
});
