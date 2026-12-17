import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';

const api = vi.hoisted(() => ({
  getCompanies: vi.fn(), getBranches: vi.fn(), getDbConnections: vi.fn(), getTenants: vi.fn(), testAllDbConnections: vi.fn(),
}));
vi.mock('../../../src/services/api', () => ({ api }));

import useCompanyBranchData from '../../../src/hooks/useCompanyBranchData';

const COMPANIES = [{ code: 'B1', name: 'Beta' }, { code: 'A1', name: 'Alfa' }];
const BRANCHES = [
  { code: 'JKT', name: 'Jakarta', company_code: 'B1', is_active: true },
  { code: 'BDG', name: 'Bandung', company_code: 'A1', is_active: false },
  { code: 'SBY', name: 'Surabaya', company_code: 'A1', is_active: true },
];
const DB = [{ id: 7, name: 'DB Utama' }];
const TENANTS = [{ branch_code: 'JKT', db_connection_id: 7, db_host: 'db.internal', db_name_label: 'DB Jakarta' }];

beforeEach(() => {
  vi.resetAllMocks();
  api.getCompanies.mockResolvedValue(COMPANIES);
  api.getBranches.mockResolvedValue(BRANCHES);
  api.getDbConnections.mockResolvedValue(DB);
  api.getTenants.mockResolvedValue(TENANTS);
  api.testAllDbConnections.mockResolvedValue({ 7: { status: 'connected' } });
});

async function pasang() {
  const hook = renderHook(() => useCompanyBranchData());
  await waitFor(() => expect(hook.result.current.loading).toBe(false));
  return hook;
}

describe('useCompanyBranchData', () => {
  it('memuat empat daftar sekaligus dan menyusun peta tenant, koneksi, dan perusahaan', async () => {
    const { result } = await pasang();
    expect(result.current.companies).toEqual(COMPANIES);
    expect(result.current.tenantData.JKT.db_host).toBe('db.internal');
    expect(result.current.dbConnectionsById[7].name).toBe('DB Utama');
    expect(result.current.companiesByCode.A1.name).toBe('Alfa');
  });

  it('status koneksi per cabang mengikuti uji kesehatan koneksi tenant-nya', async () => {
    const { result } = await pasang();
    await waitFor(() => expect(result.current.connectionStatus.JKT).toBe('connected'));
    expect(api.testAllDbConnections).toHaveBeenCalled();
  });

  it('tanpa koneksi database, uji kesehatan tidak dipanggil dan status tidak diketahui', async () => {
    api.getDbConnections.mockResolvedValue([]);
    const { result } = await pasang();
    await waitFor(() => expect(result.current.health.loading).toBe(false));
    expect(api.testAllDbConnections).not.toHaveBeenCalled();
    expect(result.current.connectionStatus.JKT).toBe('unknown');
  });

  it('respons yang bukan daftar ditolak sebagai galat, bukan dianggap kosong', async () => {
    api.getBranches.mockResolvedValue({ detail: 'salah' });
    const { result } = await pasang();
    expect(result.current.error).toBeTruthy();
    expect(result.current.branches).toEqual([]);
  });

  it('daftar perusahaan terurut menurut kode secara bawaan; klik kolom membalik arah', async () => {
    const { result } = await pasang();
    expect(result.current.paginatedCompanies.map(c => c.code)).toEqual(['A1', 'B1']);
    act(() => result.current.handleCompanySort('code'));
    expect(result.current.paginatedCompanies.map(c => c.code)).toEqual(['B1', 'A1']);
  });

  it('cabang bisa diurutkan menurut nama perusahaan induknya', async () => {
    const { result } = await pasang();
    act(() => result.current.handleBranchSort('company_code'));
    expect(result.current.paginatedBranches[0].company_code).toBe('A1');
  });

  it('pencarian cabang juga mencocokkan nama perusahaan dan host database tenant (setelah jeda ketik)', async () => {
    const { result } = await pasang();
    act(() => result.current.setSearchTerm('alfa'));
    await waitFor(() => expect(result.current.debouncedSearch).toBe('alfa'));
    expect(result.current.filteredBranches.map(b => b.code).sort()).toEqual(['BDG', 'SBY']);
    act(() => result.current.setSearchTerm('db.internal'));
    await waitFor(() => expect(result.current.filteredBranches.map(b => b.code)).toEqual(['JKT']));
  });

  it('ukuran halaman 15 dan total halaman dihitung dari hasil saringan', async () => {
    const { result } = await pasang();
    expect(result.current.PAGE_SIZE).toBe(15);
    expect(result.current.branchTotalPages).toBe(1);
    expect(result.current.branchPaginasi.totalItems).toBe(3);
  });
});
