import { useState, useMemo, useCallback } from 'react';
import { api } from '../services/api';
import useDebounce from './useDebounce';
import useResource from './useResource';
import useDaftarTabel from './useDaftarTabel';
import { requireList, connectionStatuses } from '../utils/resourceStore';

const EMPTY = [];
async function loadCompanyBranches(signal) {
  const [companies, branches, dbConnections, tenants] = await Promise.all([
    api.getCompanies(signal), api.getBranches(signal), api.getDbConnections(signal), api.getTenants(signal),
  ]);
  return { companies: requireList(companies), branches: requireList(branches),
    dbConnections: requireList(dbConnections), tenants: requireList(tenants) };
}

export default function useCompanyBranchData() {
  const { data, error, loading, reload: fetchData } = useResource(loadCompanyBranches);
  const companies = data?.companies || EMPTY;
  const branches = data?.branches || EMPTY;
  const dbConnections = data?.dbConnections || EMPTY;
  const tenantData = useMemo(() => Object.fromEntries((data?.tenants || EMPTY).map(tenant => [tenant.branch_code, tenant])), [data]);
  const dbConnectionsById = useMemo(() => Object.fromEntries(dbConnections.map(connection => [connection.id, connection])), [dbConnections]);
  const loadStatuses = useCallback(async signal => dbConnections.length ? api.testAllDbConnections(signal) : {}, [dbConnections]);
  const health = useResource(loadStatuses);
  const connectionStatus = useMemo(() => {
    const statuses = connectionStatuses(dbConnections, health.data, health.loading);
    return Object.fromEntries(Object.entries(tenantData).map(([code, tenant]) => [code, statuses[String(tenant.db_connection_id)]?.status || 'unknown']));
  }, [dbConnections, health.data, health.loading, tenantData]);
  const [searchTerm, setSearchTerm] = useState('');
  const debouncedSearch = useDebounce(searchTerm, 300);

  const PAGE_SIZE = 15;

  // ---------- FILTER / SORT / PAGINATION ----------
  const companiesByCode = useMemo(() => {
    const map = {};
    companies.forEach(c => map[c.code] = c);
    return map;
  }, [companies]);

  const nilaiCariPerusahaan = useCallback((c) => [c.code, c.name], []);
  const nilaiCariCabang = useCallback((b) => [
    b.code, b.name, b.company_code, companiesByCode[b.company_code]?.name, tenantData[b.code]?.db_host,
  ], [companiesByCode, tenantData]);
  const aksesCabang = useMemo(() => ({
    company_code: (b) => companiesByCode[b.company_code]?.name || b.company_code,
    db: (b) => tenantData[b.code]?.db_name_label || '',
    status_branch: (b) => b.is_active,
  }), [companiesByCode, tenantData]);

  const urutanAwal = { key: 'code', direction: 'asc' };
  const perusahaan = useDaftarTabel({
    items: companies, cari: debouncedSearch, nilaiCari: nilaiCariPerusahaan, urutanAwal, ukuranHalaman: PAGE_SIZE,
  });
  const cabang = useDaftarTabel({
    items: branches, cari: debouncedSearch, nilaiCari: nilaiCariCabang, akses: aksesCabang, urutanAwal, ukuranHalaman: PAGE_SIZE,
  });

  return {
    // data
    companies, branches, data, error, loading, fetchData, health,
    tenantData, connectionStatus, dbConnections, dbConnectionsById,
    companiesByCode,
    // search
    searchTerm, setSearchTerm, debouncedSearch,
    // company list
    paginatedCompanies: perusahaan.hasil.items, companyPage: perusahaan.halaman, setCompanyPage: perusahaan.setHalaman,
    companyTotalPages: perusahaan.hasil.totalPages, filteredCompanies: perusahaan.disaring,
    companySortConfig: perusahaan.urutan, handleCompanySort: perusahaan.ubahUrutan,
    companyPaginasi: perusahaan.paginasi,
    // branch list
    paginatedBranches: cabang.hasil.items, branchPage: cabang.halaman, setBranchPage: cabang.setHalaman,
    branchTotalPages: cabang.hasil.totalPages, filteredBranches: cabang.disaring,
    branchSortConfig: cabang.urutan, handleBranchSort: cabang.ubahUrutan,
    branchPaginasi: cabang.paginasi,
    PAGE_SIZE,
  };
}
