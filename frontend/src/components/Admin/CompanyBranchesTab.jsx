import { useState } from 'react';
import { X, Search , Plus,} from 'lucide-react';
import toast from 'react-hot-toast';
import { api } from '../../services/api';
import { notify } from '../../utils/notification';

import ConfirmationDialog from './common/ConfirmationDialog';
import SkeletonTable from './common/SkeletonTable';
import CompanyModal from './company/CompanyModal';
import CompanyDetailModal from './company/CompanyDetailModal';
import CompaniesTable from './company/CompaniesTable';
import BranchModal from './branch/BranchModal';
import BranchDetailModal from './branch/BranchDetailModal';
import BranchesTable from './branch/BranchesTable';
import ConnectDbModal from './tenants/ConnectDbModal';
import useAdminShortcuts from '../../hooks/useAdminShortcuts';
import useCompanyBranchData from '../../hooks/useCompanyBranchData';
import ResourceError from './common/ResourceError';

/**
 * Orkestrator tipis: state data & tabel ada di useCompanyBranchData +
 * sub-komponen company/CompaniesTable & branch/BranchesTable.
 * File ini hanya menampung handler aksi (CRUD, tenant, confirm) dan layout.
 */
export default function CompanyBranchesTab() {
  const data = useCompanyBranchData();
  const {
    companies, branches, loading, fetchData, error, health,
    tenantData, connectionStatus, companiesByCode, tableContainerRef,
    dbConnectionsById,
    searchTerm, setSearchTerm,
    paginatedCompanies, companyPage, setCompanyPage, companyTotalPages, filteredCompanies,
    companySortConfig, handleCompanySort,
    paginatedBranches, branchPage, setBranchPage, branchTotalPages, filteredBranches,
    branchSortConfig, handleBranchSort,
    PAGE_SIZE,
  } = data;

  // ---- SUB-TAB ----
  const [activeTab, setActiveTab] = useState('companies');

  // ---- MODAL STATES ----
  const [showCompanyModal, setShowCompanyModal] = useState(false);
  const [showBranchModal, setShowBranchModal] = useState(false);
  const [editingCompany, setEditingCompany] = useState(null);
  const [editingBranch, setEditingBranch] = useState(null);
  const [connectDbBranch, setConnectDbBranch] = useState(null);

  // ---- PROCESSING / CONFIRM ----
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [processingCode, setProcessingCode] = useState(null);
  const [confirmState, setConfirmState] = useState(null);

  // ---- DETAIL MODALS ----
  const [detailCompany, setDetailCompany] = useState(null);
  const [detailBranch, setDetailBranch] = useState(null);

  // ---- DROPDOWN ----
  const [dropdownOpen, setDropdownOpen] = useState(null);
  const [dropdownPos, setDropdownPos] = useState({ top: 0, left: 0 });

  // Keyboard standar admin
  useAdminShortcuts({
    onEscape: () => {
      if (confirmState) setConfirmState(null);
      else if (showCompanyModal) setShowCompanyModal(false);
      else if (showBranchModal) setShowBranchModal(false);
      else if (connectDbBranch) setConnectDbBranch(null);
      else if (dropdownOpen) setDropdownOpen(null);
    },
    isBusy: !!processingCode || saving || testing,
    searchInputId: 'cb-search',
  });

  // ==========================================
  // HANDLERS: COMPANY
  // ==========================================
  const handleSaveCompany = async (form) => {
    setSaving(true);
    try {
      if (editingCompany) {
        await api.updateCompany(editingCompany.code, form);
        notify.success('Perusahaan berhasil diperbarui!');
      } else {
        await api.createCompany(form);
        notify.success('Perusahaan berhasil ditambahkan!');
      }
      setShowCompanyModal(false);
      setEditingCompany(null);
      await fetchData();
    } catch (e) {
      notify.error(e.response?.data?.detail || 'Gagal menyimpan perusahaan');
    } finally {
      setSaving(false);
    }
  };

  const handleToggleCompany = (company) => {
    setConfirmState({
      title: company.is_active ? 'Nonaktifkan Perusahaan?' : 'Aktifkan Perusahaan?',
      message: company.is_active
        ? `Akses ke semua cabang ${company.name} akan dijeda. Status aktif/nonaktif tiap cabang tetap tersimpan. Lanjutkan?`
        : `Akses cabang ${company.name} akan dibuka kembali. Cabang yang statusnya sendiri nonaktif akan tetap nonaktif. Lanjutkan?`,
      confirmText: company.is_active ? 'Jeda perusahaan' : 'Aktifkan perusahaan',
      confirmVariant: company.is_active ? 'danger' : 'primary',
      onConfirm: async () => {
        setProcessingCode(company.code);
        try {
          await api.updateCompany(company.code, {
            name: company.name,
            address: company.address || '',
            is_active: !company.is_active,
          });
          notify.success(`Perusahaan berhasil ${!company.is_active ? 'diaktifkan' : 'dinonaktifkan'}`);
          await fetchData();
        } catch (e) {
          notify.error(e.response?.data?.detail || 'Gagal mengubah status perusahaan');
        } finally {
          setProcessingCode(null);
          setConfirmState(null);
        }
      },
    });
  };

  const handleDeleteCompany = (code) => {
    setConfirmState({
      title: 'Hapus Perusahaan?',
      message: `Perusahaan ${code} beserta semua cabang di bawahnya akan dihapus permanen. Tindakan ini tidak bisa dibatalkan.`,
      onConfirm: async () => {
        setProcessingCode(code);
        try {
          await api.deleteCompany(code);
          notify.success('Perusahaan berhasil dihapus');
          await fetchData();
        } catch (e) {
          const detail = e.response?.data?.detail || 'Gagal menghapus perusahaan';
          if (String(detail).toLowerCase().includes('tenant')) {
            toast.custom((t) => (
              <div className="bg-surface border border-hairline shadow-lg rounded-lg p-4 flex items-start gap-3 max-w-md">
                <div className="flex-1 text-sm text-body">{detail}</div>
                <button
                  onClick={() => { toast.dismiss(t.id); window.dispatchEvent(new CustomEvent('dms-navigate', { detail: 'tenants' })); }}
                  className="px-3 py-1.5 bg-primary text-on-primary rounded-md text-xs font-medium hover:bg-primary-active whitespace-nowrap"
                >
                  Ke menu Tenant
                </button>
              </div>
            ), { duration: 8000 });
          } else {
            notify.error(detail);
          }
        } finally {
          setProcessingCode(null);
          setConfirmState(null);
        }
      },
    });
  };

  // ==========================================
  // HANDLERS: BRANCH
  // ==========================================
  const handleSaveBranch = async (form) => {
    setSaving(true);
    try {
      if (editingBranch) {
        await api.updateBranch(editingBranch.code, form);
        notify.success('Cabang berhasil diperbarui!');
      } else {
        await api.createBranch(form);
        notify.success('Cabang berhasil ditambahkan!');
      }
      setShowBranchModal(false);
      setEditingBranch(null);
      await fetchData();
    } catch (e) {
      notify.error(e.response?.data?.detail || 'Gagal menyimpan cabang');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteBranch = (code) => {
    setConfirmState({
      title: 'Hapus Cabang?',
      message: `Cabang ${code} akan dihapus permanen. Tindakan ini tidak bisa dibatalkan.`,
      onConfirm: async () => {
        setProcessingCode(code);
        try {
          await api.deleteBranch(code);
          notify.success('Cabang berhasil dihapus');
          await fetchData();
        } catch (e) {
          notify.error(e.response?.data?.detail || 'Gagal menghapus cabang');
        } finally {
          setProcessingCode(null);
          setConfirmState(null);
        }
      },
    });
  };

  // ==========================================
  // HANDLERS: TENANT (DATABASE CONNECTION)
  // ==========================================
  const handleTestTenant = async (branch_code) => {
    setTesting(true);
    try {
      return await api.testTenantConnection(branch_code);
    } catch {
      return { status: 'disconnected', message: 'Terjadi kesalahan saat uji koneksi' };
    } finally {
      setTesting(false);
    }
  };

  const handleSaveConnectDb = async ({ branch_code, db_connection_id, isChange }) => {
    setSaving(true);
    try {
      if (isChange) {
        await api.updateTenantDb(branch_code, db_connection_id);
        notify.success('Database cabang berhasil diganti');
      } else {
        await api.createTenant({ branch_code, db_connection_id });
        notify.success('Database berhasil dihubungkan ke cabang');
      }
      setConnectDbBranch(null);
      await fetchData();
    } catch (e) {
      notify.error(e.response?.data?.detail || 'Gagal menghubungkan database');
    } finally {
      setSaving(false);
    }
  };

  const handleDisconnectTenant = (branch) => {
    const code = typeof branch === 'string' ? branch : branch.code;
    const branchName = typeof branch === 'object' ? branch.name : (data.branches?.find(b => b.code === code)?.name || code);
    const dbLabel = tenantData[code]?.db_name_label || 'database';

    setConfirmState({
      title: 'Putuskan Koneksi Database?',
      message: `Koneksi antara cabang ${code} (${branchName}) dan "${dbLabel}" akan diputus. Cabang tidak lagi terhubung ke database ini. Tindakan ini aman dan database dapat dihubungkan kembali kapan saja.`,
      confirmText: 'Putuskan',
      confirmVariant: 'danger',
      onConfirm: async () => {
        setProcessingCode(code);
        try {
          await api.deleteTenant(code);
          notify.success(`Koneksi database cabang ${code} berhasil diputus`);
          setConnectDbBranch(null);
          await fetchData();
        } catch (e) {
          notify.error(e.response?.data?.detail || 'Gagal memutuskan koneksi database');
        } finally {
          setProcessingCode(null);
          setConfirmState(null);
        }
      },
    });
  };

  const handleToggleBranchStatus = (b) => {
    setConfirmState({
      title: b.is_active ? 'Nonaktifkan Cabang?' : 'Aktifkan Cabang?',
      message: b.is_active
        ? `Akses cabang ${b.code} - ${b.name} akan dijeda. Data dan pemetaan database tetap tersimpan. Lanjutkan?`
        : `Akses cabang ${b.code} - ${b.name} akan dibuka kembali jika perusahaan induknya aktif. Lanjutkan?`,
      confirmText: b.is_active ? 'Jeda cabang' : 'Aktifkan cabang',
      confirmVariant: b.is_active ? 'danger' : 'primary',
      onConfirm: async () => {
        setProcessingCode(b.code);
        try {
          await api.setBranchStatus(b.code, !b.is_active);
          notify.success(`Cabang ${b.code} berhasil ${!b.is_active ? 'diaktifkan' : 'dinonaktifkan'}`);
          await fetchData();
        } catch (e) {
          notify.error(e.response?.data?.detail || 'Gagal mengubah status cabang');
        } finally {
          setProcessingCode(null);
          setConfirmState(null);
        }
      },
    });
  };



  // ==========================================
  // RENDER
  // ==========================================
  if (loading && !data.data) return <SkeletonTable rows={5} columns={4} />;
  if (error && !data.data) return <ResourceError title="Gagal memuat perusahaan & cabang" onRetry={fetchData} busy={loading} />;

  return (
    <div className="space-y-5">
      {error && <ResourceError title="Gagal memuat perusahaan & cabang" stale onRetry={fetchData} busy={loading} />}
      {health.error && <ResourceError title="Status koneksi belum dapat diperiksa" description="Daftar cabang tetap tersedia. Kegagalan pemeriksaan belum membuktikan database terputus." onRetry={health.reload} busy={health.loading} />}

      <section className="flex flex-col gap-3 border-b border-hairline pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h3 className="font-serif text-lg text-ink">Struktur bisnis</h3>
          <p className="mt-1 text-sm text-muted">Kelola identitas perusahaan, cabang, dan hubungan database-nya.</p>
        </div>
        <div className="flex flex-wrap gap-2 text-xs tabular-nums">
          <span className="rounded-md border border-hairline bg-surface px-3 py-2 text-body">{companies.length} perusahaan</span>
          <span className="rounded-md border border-hairline bg-surface px-3 py-2 text-body">{branches.length} cabang</span>
        </div>
      </section>

      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-end">
          <div className="w-full sm:w-72">
            <label htmlFor="cb-search" className="mb-1.5 block text-sm font-medium text-body">Cari {activeTab === 'companies' ? 'perusahaan' : 'cabang'}</label>
            <span className="relative block">
              <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={16} aria-hidden="true" />
              <input
                id="cb-search"
                type="search"
                aria-label={`Cari ${activeTab === 'companies' ? 'perusahaan' : 'cabang'}`}
                placeholder={activeTab === 'companies' ? 'Kode atau nama perusahaan' : 'Kode, nama, atau host'}
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="min-h-11 w-full rounded-md border border-hairline bg-surface py-2 pl-9 pr-9 text-sm text-ink placeholder:text-muted focus-visible:ring-2 focus-visible:ring-primary/40"
              />
              {searchTerm && (
                <button type="button" onClick={() => setSearchTerm('')} aria-label="Bersihkan pencarian" className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
                  <X size={16} />
                </button>
              )}
            </span>
          </div>

          <div role="group" aria-label="Jenis data" className="flex w-full border-b border-hairline sm:w-auto">
            <button type="button" aria-pressed={activeTab === 'companies'} onClick={() => { setActiveTab('companies'); setSearchTerm(''); }} className={`min-h-11 whitespace-nowrap border-b-2 px-3 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${activeTab === 'companies' ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-ink'}`}>
              Perusahaan <span className="ml-1 text-xs tabular-nums">{companies.length}</span>
            </button>
            <button type="button" aria-pressed={activeTab === 'branches'} onClick={() => { setActiveTab('branches'); setSearchTerm(''); }} className={`min-h-11 whitespace-nowrap border-b-2 px-3 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 ${activeTab === 'branches' ? 'border-primary text-primary' : 'border-transparent text-muted hover:text-ink'}`}>
              Cabang / Dealer <span className="ml-1 text-xs tabular-nums">{branches.length}</span>
            </button>
          </div>
        </div>

        {activeTab === 'companies' ? (
          <button onClick={() => { setEditingCompany(null); setShowCompanyModal(true); }} className="inline-flex min-h-11 items-center justify-center gap-2 self-start rounded-md bg-primary px-4 py-2 text-sm font-medium text-on-primary transition-colors hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40 lg:self-auto">
            <Plus size={16} aria-hidden="true" /> Tambah Perusahaan
          </button>
        ) : (
          <button onClick={() => { setEditingBranch(null); setShowBranchModal(true); }} className="inline-flex min-h-11 items-center justify-center gap-2 self-start rounded-md bg-primary px-4 py-2 text-sm font-medium text-on-primary transition-colors hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40 lg:self-auto">
            <Plus size={16} aria-hidden="true" /> Tambah Cabang
          </button>
        )}
      </div>

      {activeTab === 'companies' && (
        <CompaniesTable
          paginatedCompanies={paginatedCompanies}
          totalCount={companies.length}
          filteredCount={filteredCompanies.length}
          page={companyPage}
          totalPages={companyTotalPages}
          onPageChange={setCompanyPage}
          pageSize={PAGE_SIZE}
          sortConfig={companySortConfig}
          onSort={handleCompanySort}
          processingCode={processingCode}
          onToggleRequest={handleToggleCompany}
          onEdit={(c) => { setEditingCompany(c); setShowCompanyModal(true); }}
          onDelete={handleDeleteCompany}
          onViewDetail={(c) => setDetailCompany(c)}
        />
      )}

      {activeTab === 'branches' && (
        <BranchesTable
          paginatedBranches={paginatedBranches}
          filteredBranches={filteredBranches}
          companiesByCode={companiesByCode}
          connectionStatus={connectionStatus}
          tenantData={tenantData}
          page={branchPage}
          totalPages={branchTotalPages}
          onPageChange={setBranchPage}
          pageSize={PAGE_SIZE}
          sortConfig={branchSortConfig}
          onSort={handleBranchSort}
          processingCode={processingCode}
          tableContainerRef={tableContainerRef}
          onTestConnection={handleTestTenant}
          onConnectDb={(b) => setConnectDbBranch(b.code)}
          onDisconnectDb={handleDisconnectTenant}
          onViewDetail={(b) => setDetailBranch(b)}
          onToggleStatusRequest={handleToggleBranchStatus}
          dbConnectionsById={dbConnectionsById}
          onEditBranch={(b) => { setEditingBranch(b); setShowBranchModal(true); }}
          onDeleteBranch={handleDeleteBranch}
          dropdownOpen={dropdownOpen}
          setDropdownOpen={setDropdownOpen}
          dropdownPos={dropdownPos}
          setDropdownPos={setDropdownPos}
        />
      )}

      {/* ===== MODALS ===== */}
      {/* Modal selalu ter-mount: kalau pemanggil memakai {kondisi && <Modal/>},
          komponennya dilepas seketika saat ditutup dan animasi keluarnya tidak
          pernah sempat berjalan. */}
      <CompanyModal
        isOpen={showCompanyModal}
        onClose={() => setShowCompanyModal(false)}
        onSave={handleSaveCompany}
        company={editingCompany}
        isSaving={saving}
      />

      <BranchModal
        isOpen={showBranchModal}
        onClose={() => setShowBranchModal(false)}
        onSave={handleSaveBranch}
        branch={editingBranch}
        companies={companies}
        isSaving={saving}
      />

      {/* Selalu ter-mount (prop open yang mengatur): kalau pemanggil memakai
          {kondisi && <Modal/>}, komponennya dilepas seketika saat ditutup dan
          animasi keluarnya tidak pernah sempat berjalan. */}
      <ConnectDbModal
        isOpen={!!connectDbBranch}
        onClose={() => setConnectDbBranch(null)}
        branchCode={connectDbBranch}
        currentConnId={tenantData[connectDbBranch]?.db_connection_id}
        onSaved={handleSaveConnectDb}
        onDisconnect={handleDisconnectTenant}
        bolehTambahDatabase={false}
      />

      <CompanyDetailModal
        isOpen={!!detailCompany}
        onClose={() => setDetailCompany(null)}
        company={detailCompany}
        branches={data.branches}
        connectionStatus={connectionStatus}
      />

      <BranchDetailModal
        isOpen={!!detailBranch}
        onClose={() => setDetailBranch(null)}
        branch={detailBranch}
        companyName={companiesByCode[detailBranch?.company_code]?.name}
        companyActive={companiesByCode[detailBranch?.company_code]?.is_active !== false}
        tenantData={tenantData}
        connectionStatus={connectionStatus}
      />

      <ConfirmationDialog
        isOpen={!!confirmState}
        onClose={() => setConfirmState(null)}
        onConfirm={confirmState?.onConfirm}
        title={confirmState?.title}
        message={confirmState?.message}
        confirmText={confirmState?.confirmText || 'Hapus'}
        confirmVariant={confirmState?.confirmVariant || 'danger'}
        isLoading={!!processingCode}
      />
    </div>
  );
}
