import { useState, useMemo, useRef, useCallback } from 'react';
import { api } from '../services/api';
import useDebounce from './useDebounce';
import useResource from './useResource';
import { requireList, connectionStatuses } from '../utils/resourceStore';

const EMPTY = [];
async function loadCompanyBranches(signal) {
  const [companies, branches, dbConnections, tenants] = await Promise.all([
    api.getCompanies(signal), api.getBranches(signal), api.getDbConnections(signal), api.getTenants(signal),
  ]);
  return { companies: requireList(companies), branches: requireList(branches),
    dbConnections: requireList(dbConnections), tenants: requireList(tenants) };
}

/**
 * Sumber data tunggal untuk CompanyBranchesTab:
 * companies, branches (+ tenant & status koneksi nyata), search debounce,
 * filter/sort/pagination untuk kedua sub-tabel.
 *
 * Dipakai bersama CompaniesTable dan BranchesTable agar tidak ada
 * duplikasi state/logika antar dua tabel.
 */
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

  const tableContainerRef = useRef(null);
  const PAGE_SIZE = 15;

  // ---------- FILTER / SORT / PAGINATION ----------
  const companiesByCode = useMemo(() => {
    const map = {};
    companies.forEach(c => map[c.code] = c);
    return map;
  }, [companies]);

  const filteredCompanies = useMemo(() => {
    if (!debouncedSearch) return companies;
    const lower = debouncedSearch.toLowerCase();
    return companies.filter(c =>
      (c.code || '').toLowerCase().includes(lower) ||
      (c.name || '').toLowerCase().includes(lower)
    );
  }, [companies, debouncedSearch]);

  const filteredBranches = useMemo(() => {
    if (!debouncedSearch) return branches;
    const lower = debouncedSearch.toLowerCase();
    return branches.filter(b => {
      const companyName = companiesByCode[b.company_code]?.name || '';
      return (
        (b.code || '').toLowerCase().includes(lower) ||
        (b.name || '').toLowerCase().includes(lower) ||
        (b.company_code || '').toLowerCase().includes(lower) ||
        companyName.toLowerCase().includes(lower) ||
        (tenantData[b.code]?.db_host || '').toLowerCase().includes(lower)
      );
    });
  }, [branches, debouncedSearch, companiesByCode, tenantData]);

  // Company sort/paginate
  const [companySortConfig, setCompanySortConfig] = useState({ key: 'code', direction: 'asc' });
  const handleCompanySort = (key) => {
    let direction = 'asc';
    if (companySortConfig.key === key && companySortConfig.direction === 'asc') direction = 'desc';
    setCompanySortConfig({ key, direction });
  };
  const sortedCompanies = useMemo(() => {
    const sorted = [...filteredCompanies];
    return sorted.sort((a, b) => {
      const aVal = a[companySortConfig.key] ?? '';
      const bVal = b[companySortConfig.key] ?? '';
      if ((aVal === true || aVal === false)) {
        // boolean sort (is_active)
        const av = aVal ? 1 : 0, bv = bVal ? 1 : 0;
        return companySortConfig.direction === 'asc' ? av - bv : bv - av;
      }
      if (aVal < bVal) return companySortConfig.direction === 'asc' ? -1 : 1;
      if (aVal > bVal) return companySortConfig.direction === 'asc' ? 1 : -1;
      return 0;
    });
  }, [filteredCompanies, companySortConfig]);

  const [companyPage, setCompanyPage] = useState(1);
  const companyTotalPages = Math.max(1, Math.ceil(sortedCompanies.length / PAGE_SIZE));
  const safeCompanyPage = Math.min(companyPage, companyTotalPages);
  const paginatedCompanies = useMemo(() => {
    const start = (safeCompanyPage - 1) * PAGE_SIZE;
    return sortedCompanies.slice(start, start + PAGE_SIZE);
  }, [sortedCompanies, safeCompanyPage]);

  // Branch sort/paginate
  const [branchSortConfig, setBranchSortConfig] = useState({ key: 'code', direction: 'asc' });
  const handleBranchSort = (key) => {
    let direction = 'asc';
    if (branchSortConfig.key === key && branchSortConfig.direction === 'asc') direction = 'desc';
    setBranchSortConfig({ key, direction });
  };
  const sortedBranches = useMemo(() => {
    const sorted = [...filteredBranches];
    return sorted.sort((a, b) => {
      let aVal = a[branchSortConfig.key] ?? '';
      let bVal = b[branchSortConfig.key] ?? '';

      if (branchSortConfig.key === 'company_code') {
        aVal = companiesByCode[a.company_code]?.name || a.company_code;
        bVal = companiesByCode[b.company_code]?.name || b.company_code;
      }
      if (branchSortConfig.key === 'db') {
        aVal = tenantData[a.code]?.db_name_label || '';
        bVal = tenantData[b.code]?.db_name_label || '';
      }
      if (branchSortConfig.key === 'status_branch') {
        aVal = a.is_active ? 1 : 0;
        bVal = b.is_active ? 1 : 0;
      }

      if (aVal < bVal) return branchSortConfig.direction === 'asc' ? -1 : 1;
      if (aVal > bVal) return branchSortConfig.direction === 'asc' ? 1 : -1;
      return 0;
    });
  }, [filteredBranches, branchSortConfig, companiesByCode, tenantData]);

  const [branchPage, setBranchPage] = useState(1);
  const branchTotalPages = Math.max(1, Math.ceil(sortedBranches.length / PAGE_SIZE));
  const [previousSearch, setPreviousSearch] = useState(debouncedSearch);
  if (previousSearch !== debouncedSearch) {
    setPreviousSearch(debouncedSearch);
    setCompanyPage(1);
    setBranchPage(1);
  }
  const safeBranchPage = Math.min(branchPage, branchTotalPages);
  const paginatedBranches = useMemo(() => {
    const start = (safeBranchPage - 1) * PAGE_SIZE;
    return sortedBranches.slice(start, start + PAGE_SIZE);
  }, [sortedBranches, safeBranchPage]);

  return {
    // data
    companies, branches, data, error, loading, fetchData, health,
    tenantData, connectionStatus, dbConnections, dbConnectionsById,
    companiesByCode, tableContainerRef,
    // search
    searchTerm, setSearchTerm, debouncedSearch,
    // company list
    paginatedCompanies, companyPage: safeCompanyPage, setCompanyPage, companyTotalPages, filteredCompanies,
    companySortConfig, handleCompanySort,
    // branch list
    paginatedBranches, branchPage: safeBranchPage, setBranchPage, branchTotalPages, filteredBranches,
    branchSortConfig, handleBranchSort,
    PAGE_SIZE,
  };
}
