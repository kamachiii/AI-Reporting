import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';

const m = vi.hoisted(() => ({
  aksi: {
    buatPerusahaan: vi.fn(), ubahPerusahaan: vi.fn(), hapusPerusahaan: vi.fn(), buatCabang: vi.fn(), ubahCabang: vi.fn(),
    hapusCabang: vi.fn(), ubahStatusCabang: vi.fn(), ujiKoneksiTenant: vi.fn(), ubahDbTenant: vi.fn(), buatTenant: vi.fn(),
    hapusTenant: vi.fn(),
  },
  notify: { success: vi.fn(), error: vi.fn() },
  toastTenant: vi.fn(),
  pintasan: vi.fn(),
}));
vi.mock('../../../src/components/Admin/useCompanyBranchAksi', () => ({ default: () => m.aksi }));
vi.mock('../../../src/utils/notification', () => ({ notify: m.notify }));
vi.mock('../../../src/components/Admin/company/tampilkanToastTenant', () => ({ default: m.toastTenant }));
vi.mock('../../../src/hooks/useAdminShortcuts', () => ({ default: (props) => m.pintasan(props) }));

import useKelolaPerusahaanCabang from '../../../src/components/Admin/useKelolaPerusahaanCabang';

const galat = (detail) => Object.assign(new Error('Request failed'), { response: { data: { detail } } });
const BRANCHES = [{ code: 'JKT', name: 'Cabang Jakarta' }];
const TENANTS = { JKT: { db_name_label: 'DB Jakarta' } };

function pasang() {
  const fetchData = vi.fn(async () => {});
  const hook = renderHook(() => useKelolaPerusahaanCabang({ fetchData, branches: BRANCHES, tenantData: TENANTS }));
  const pintasanTerakhir = () => m.pintasan.mock.calls.at(-1)[0];
  return { ...hook, fetchData, pintasanTerakhir };
}

beforeEach(() => {
  vi.resetAllMocks();
  for (const fn of Object.values(m.aksi)) fn.mockResolvedValue({});
});

describe('perusahaan', () => {
  it('modal tanpa argumen berarti tambah baru; simpan membuat perusahaan, menutup modal, dan memuat ulang', async () => {
    const { result, fetchData } = pasang();
    act(() => result.current.bukaModalCompany(null));
    expect(result.current.showCompanyModal).toBe(true);
    await act(async () => { await result.current.handleSaveCompany({ name: 'PT Baru' }); });
    expect(m.aksi.buatPerusahaan).toHaveBeenCalledWith({ name: 'PT Baru' });
    expect(m.aksi.ubahPerusahaan).not.toHaveBeenCalled();
    expect(m.notify.success).toHaveBeenCalledWith('Perusahaan berhasil ditambahkan!');
    expect(result.current.showCompanyModal).toBe(false);
    expect(result.current.saving).toBe(false);
    expect(fetchData).toHaveBeenCalledTimes(1);
  });

  it('modal berisi perusahaan berarti ubah: memakai kode perusahaan yang sedang diedit', async () => {
    const { result } = pasang();
    act(() => result.current.bukaModalCompany({ code: 'PT1' }));
    await act(async () => { await result.current.handleSaveCompany({ name: 'Nama Baru' }); });
    expect(m.aksi.ubahPerusahaan).toHaveBeenCalledWith('PT1', { name: 'Nama Baru' });
    expect(m.notify.success).toHaveBeenCalledWith('Perusahaan berhasil diperbarui!');
    expect(result.current.editingCompany).toBeNull();
  });

  it('gagal simpan: modal tetap terbuka, data tidak dimuat ulang, galat server ditampilkan', async () => {
    m.aksi.buatPerusahaan.mockRejectedValue(galat('Kode sudah dipakai.'));
    const { result, fetchData } = pasang();
    act(() => result.current.bukaModalCompany(null));
    await act(async () => { await result.current.handleSaveCompany({}); });
    expect(m.notify.error).toHaveBeenCalledWith('Kode sudah dipakai.');
    expect(result.current.showCompanyModal).toBe(true);
    expect(result.current.saving).toBe(false);
    expect(fetchData).not.toHaveBeenCalled();
  });

  it('hapus perusahaan baru dijalankan setelah konfirmasi, dan konfirmasi ditutup sesudahnya', async () => {
    const { result, fetchData } = pasang();
    act(() => result.current.handleDeleteCompany('PT1'));
    expect(result.current.confirmState).toBeTruthy();
    expect(m.aksi.hapusPerusahaan).not.toHaveBeenCalled();
    await act(async () => { await result.current.confirmState.onConfirm(); });
    expect(m.aksi.hapusPerusahaan).toHaveBeenCalledWith('PT1');
    expect(m.notify.success).toHaveBeenCalledWith('Perusahaan berhasil dihapus');
    expect(fetchData).toHaveBeenCalledTimes(1);
    expect(result.current.confirmState).toBeNull();
    expect(result.current.processingCode).toBeNull();
  });

  it('galat hapus yang menyebut tenant memakai toast khusus tenant, bukan toast galat biasa', async () => {
    m.aksi.hapusPerusahaan.mockRejectedValue(galat('Perusahaan masih punya tenant aktif.'));
    const { result } = pasang();
    act(() => result.current.handleDeleteCompany('PT1'));
    await act(async () => { await result.current.confirmState.onConfirm(); });
    expect(m.toastTenant).toHaveBeenCalledWith('Perusahaan masih punya tenant aktif.');
    expect(m.notify.error).not.toHaveBeenCalled();
    expect(result.current.confirmState).toBeNull();
  });

  it('galat hapus lain memakai toast galat biasa', async () => {
    m.aksi.hapusPerusahaan.mockRejectedValue(galat('Gagal total.'));
    const { result } = pasang();
    act(() => result.current.handleDeleteCompany('PT1'));
    await act(async () => { await result.current.confirmState.onConfirm(); });
    expect(m.notify.error).toHaveBeenCalledWith('Gagal total.');
    expect(m.toastTenant).not.toHaveBeenCalled();
  });

  it('galat tanpa detail memakai kalimat bawaan', async () => {
    m.aksi.hapusPerusahaan.mockRejectedValue(new Error('x'));
    const { result } = pasang();
    act(() => result.current.handleDeleteCompany('PT1'));
    await act(async () => { await result.current.confirmState.onConfirm(); });
    expect(m.notify.error).toHaveBeenCalledWith('Gagal menghapus perusahaan');
  });

  it('ubah status perusahaan memanggil ubah dengan payload dari helper, bukan hapus', async () => {
    const { result } = pasang();
    act(() => result.current.handleToggleCompany({ code: 'PT1', is_active: true }));
    await act(async () => { await result.current.confirmState.onConfirm(); });
    expect(m.aksi.ubahPerusahaan).toHaveBeenCalledTimes(1);
    expect(m.aksi.ubahPerusahaan.mock.calls[0][0]).toBe('PT1');
    expect(m.aksi.hapusPerusahaan).not.toHaveBeenCalled();
  });
});

describe('cabang', () => {
  it('tambah dan ubah cabang memakai aksi yang berbeda', async () => {
    const { result } = pasang();
    act(() => result.current.bukaModalBranch(null));
    await act(async () => { await result.current.handleSaveBranch({ name: 'Baru' }); });
    expect(m.aksi.buatCabang).toHaveBeenCalledWith({ name: 'Baru' });
    act(() => result.current.bukaModalBranch({ code: 'JKT' }));
    await act(async () => { await result.current.handleSaveBranch({ name: 'Ubah' }); });
    expect(m.aksi.ubahCabang).toHaveBeenCalledWith('JKT', { name: 'Ubah' });
    expect(result.current.showBranchModal).toBe(false);
  });

  it('hapus cabang dan ubah status cabang menunggu konfirmasi; status dibalik dari nilai sekarang', async () => {
    const { result, fetchData } = pasang();
    act(() => result.current.handleDeleteCompany('X'));
    act(() => result.current.setConfirmState(null));
    act(() => result.current.handleDeleteBranch('JKT'));
    expect(m.aksi.hapusCabang).not.toHaveBeenCalled();
    await act(async () => { await result.current.confirmState.onConfirm(); });
    expect(m.aksi.hapusCabang).toHaveBeenCalledWith('JKT');

    act(() => result.current.handleToggleBranchStatus({ code: 'JKT', is_active: true }));
    await act(async () => { await result.current.confirmState.onConfirm(); });
    expect(m.aksi.ubahStatusCabang).toHaveBeenCalledWith('JKT', false);
    act(() => result.current.handleToggleBranchStatus({ code: 'JKT', is_active: false }));
    await act(async () => { await result.current.confirmState.onConfirm(); });
    expect(m.aksi.ubahStatusCabang).toHaveBeenLastCalledWith('JKT', true);
    expect(fetchData).toHaveBeenCalledTimes(3);
  });
});

describe('database tenant', () => {
  it('uji koneksi mengembalikan hasil server; galat apa pun menjadi status terputus, bukan pengecualian', async () => {
    m.aksi.ujiKoneksiTenant.mockResolvedValueOnce({ status: 'connected' });
    const { result } = pasang();
    let hasil;
    await act(async () => { hasil = await result.current.handleTestTenant('JKT'); });
    expect(hasil).toEqual({ status: 'connected' });
    m.aksi.ujiKoneksiTenant.mockRejectedValueOnce(new Error('boom'));
    await act(async () => { hasil = await result.current.handleTestTenant('JKT'); });
    expect(hasil).toEqual({ status: 'disconnected', message: 'Terjadi kesalahan saat uji koneksi' });
  });

  it('menghubungkan database baru membuat tenant; mengganti memakai ubahDbTenant', async () => {
    const { result, fetchData } = pasang();
    act(() => result.current.setConnectDbBranch({ code: 'JKT' }));
    await act(async () => { await result.current.handleSaveConnectDb({ branch_code: 'JKT', db_connection_id: 5, isChange: false }); });
    expect(m.aksi.buatTenant).toHaveBeenCalledWith({ branch_code: 'JKT', db_connection_id: 5 });
    expect(result.current.connectDbBranch).toBeNull();
    await act(async () => { await result.current.handleSaveConnectDb({ branch_code: 'JKT', db_connection_id: 6, isChange: true }); });
    expect(m.aksi.ubahDbTenant).toHaveBeenCalledWith('JKT', 6);
    expect(fetchData).toHaveBeenCalledTimes(2);
  });

  it('gagal menghubungkan: panel tetap terbuka dan galat server ditampilkan', async () => {
    m.aksi.buatTenant.mockRejectedValue(galat('Koneksi tidak bisa dijangkau.'));
    const { result } = pasang();
    act(() => result.current.setConnectDbBranch({ code: 'JKT' }));
    await act(async () => { await result.current.handleSaveConnectDb({ branch_code: 'JKT', db_connection_id: 5, isChange: false }); });
    expect(m.notify.error).toHaveBeenCalledWith('Koneksi tidak bisa dijangkau.');
    expect(result.current.connectDbBranch).toEqual({ code: 'JKT' });
  });

  it('putus koneksi menerima kode atau objek cabang, memutus setelah konfirmasi, lalu menutup panel', async () => {
    const { result } = pasang();
    act(() => result.current.setConnectDbBranch({ code: 'JKT' }));
    act(() => result.current.handleDisconnectTenant('JKT'));
    expect(m.aksi.hapusTenant).not.toHaveBeenCalled();
    await act(async () => { await result.current.confirmState.onConfirm(); });
    expect(m.aksi.hapusTenant).toHaveBeenCalledWith('JKT');
    expect(m.notify.success).toHaveBeenCalledWith('Koneksi database cabang JKT berhasil diputus');
    expect(result.current.connectDbBranch).toBeNull();
    act(() => result.current.handleDisconnectTenant({ code: 'MDN', name: 'Cabang Medan' }));
    await act(async () => { await result.current.confirmState.onConfirm(); });
    expect(m.aksi.hapusTenant).toHaveBeenLastCalledWith('MDN');
  });
});

describe('pintasan keyboard', () => {
  it('Escape menutup lapisan paling atas lebih dulu: konfirmasi, lalu modal perusahaan, cabang, dan panel database', () => {
    const { result, pintasanTerakhir } = pasang();
    act(() => result.current.bukaModalCompany(null));
    act(() => result.current.handleDeleteCompany('PT1'));
    act(() => pintasanTerakhir().onEscape());
    expect(result.current.confirmState).toBeNull();
    expect(result.current.showCompanyModal).toBe(true);
    act(() => pintasanTerakhir().onEscape());
    expect(result.current.showCompanyModal).toBe(false);

    act(() => result.current.bukaModalBranch(null));
    act(() => pintasanTerakhir().onEscape());
    expect(result.current.showBranchModal).toBe(false);

    act(() => result.current.setConnectDbBranch({ code: 'JKT' }));
    act(() => pintasanTerakhir().onEscape());
    expect(result.current.connectDbBranch).toBeNull();
  });

  it('pintasan menganggap halaman sibuk saat menyimpan atau memproses', async () => {
    let selesai;
    m.aksi.buatPerusahaan.mockImplementation(() => new Promise((r) => { selesai = r; }));
    const { result, pintasanTerakhir } = pasang();
    expect(pintasanTerakhir().isBusy).toBe(false);
    let janji;
    act(() => { janji = result.current.handleSaveCompany({}); });
    expect(pintasanTerakhir().isBusy).toBe(true);
    await act(async () => { selesai({}); await janji; });
    expect(pintasanTerakhir().isBusy).toBe(false);
    expect(pintasanTerakhir().searchInputId).toBe('cb-search');
  });
});
