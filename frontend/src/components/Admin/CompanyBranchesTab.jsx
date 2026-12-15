import { useState } from 'react';
import { Plus } from 'lucide-react';
import toast from 'react-hot-toast';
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
import useCompanyBranchAksi from './useCompanyBranchAksi';
import ResourceError from './common/ResourceError';
import TabGaris from './common/TabGaris';
import BilahCari from './common/BilahCari';
import { tombolUtama } from '../../utils/adminUi';

/**
 * Orkestrator tipis: state data & tabel ada di useCompanyBranchData +
 * sub-komponen company/CompaniesTable & branch/BranchesTable.
 * File ini hanya menampung handler aksi (CRUD, tenant, confirm) dan layout.
 */
export default function CompanyBranchesTab() {
  const data = useCompanyBranchData();
  const aksi = useCompanyBranchAksi();
  const {
    companies, branches, loading, fetchData, error, health,
    tenantData, connectionStatus, companiesByCode,
    dbConnectionsById,
    searchTerm, setSearchTerm,
    paginatedCompanies, companyPaginasi, filteredCompanies,
    companySortConfig, handleCompanySort,
    paginatedBranches, branchPaginasi, filteredBranches,
    branchSortConfig, handleBranchSort,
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

  // Keyboard standar admin
  useAdminShortcuts({
    onEscape: () => {
      if (confirmState) setConfirmState(null);
      else if (showCompanyModal) setShowCompanyModal(false);
      else if (showBranchModal) setShowBranchModal(false);
      else if (connectDbBranch) setConnectDbBranch(null);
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
        await aksi.ubahPerusahaan(editingCompany.code, form);
        notify.success('Perusahaan berhasil diperbarui!');
      } else {
        await aksi.buatPerusahaan(form);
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
          await aksi.ubahPerusahaan(company.code, {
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
          await aksi.hapusPerusahaan(code);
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
        await aksi.ubahCabang(editingBranch.code, form);
        notify.success('Cabang berhasil diperbarui!');
      } else {
        await aksi.buatCabang(form);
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
          await aksi.hapusCabang(code);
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
      return await aksi.ujiKoneksiTenant(branch_code);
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
        await aksi.ubahDbTenant(branch_code, db_connection_id);
        notify.success('Database cabang berhasil diganti');
      } else {
        await aksi.buatTenant({ branch_code, db_connection_id });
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
          await aksi.hapusTenant(code);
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
          await aksi.ubahStatusCabang(b.code, !b.is_active);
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
  if (loading && !data.data) return <SkeletonTable rows={5} columns={4} kepala={false} tabLebar bilah="kartu" />;
  if (error && !data.data) return <ResourceError title="Gagal memuat perusahaan & cabang" onRetry={fetchData} busy={loading} />;

  return (
    <div className="space-y-4">
      {error && <ResourceError title="Gagal memuat perusahaan & cabang" stale onRetry={fetchData} busy={loading} />}
      {health.error && <ResourceError title="Status koneksi belum dapat diperiksa" description="Daftar cabang tetap tersedia. Kegagalan pemeriksaan belum membuktikan database terputus." onRetry={health.reload} busy={health.loading} />}

      <TabGaris label="Jenis data" className="w-full" nilai={activeTab} onPilih={(v) => { setActiveTab(v); setSearchTerm(''); }}
        pilihan={[{ value: 'companies', label: 'Perusahaan', jumlah: companies.length }, { value: 'branches', label: 'Cabang / Dealer', jumlah: branches.length }]} />

      <BilahCari id="cb-search" label={`Cari ${activeTab === 'companies' ? 'perusahaan' : 'cabang'}`}
        placeholder={activeTab === 'companies' ? 'Cari kode atau nama perusahaan…' : 'Cari kode, nama, atau host…'}
        nilai={searchTerm} onUbah={setSearchTerm} onBersihkan={() => setSearchTerm('')}>
        {activeTab === 'companies' ? (
          <button onClick={() => { setEditingCompany(null); setShowCompanyModal(true); }} className={tombolUtama}>
            <Plus size={16} aria-hidden="true" /> Tambah Perusahaan
          </button>
        ) : (
          <button onClick={() => { setEditingBranch(null); setShowBranchModal(true); }} className={tombolUtama}>
            <Plus size={16} aria-hidden="true" /> Tambah Cabang
          </button>
        )}
      </BilahCari>

      {activeTab === 'companies' && (
        <CompaniesTable
          paginatedCompanies={paginatedCompanies}
          totalCount={companies.length}
          filteredCount={filteredCompanies.length}
          paginasi={companyPaginasi}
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
          totalCount={branches.length}
          companiesByCode={companiesByCode}
          connectionStatus={connectionStatus}
          tenantData={tenantData}
          paginasi={branchPaginasi}
          sortConfig={branchSortConfig}
          onSort={handleBranchSort}
          processingCode={processingCode}
          onTestConnection={handleTestTenant}
          onConnectDb={(b) => setConnectDbBranch(b.code)}
          onDisconnectDb={handleDisconnectTenant}
          onViewDetail={(b) => setDetailBranch(b)}
          onToggleStatusRequest={handleToggleBranchStatus}
          dbConnectionsById={dbConnectionsById}
          onEditBranch={(b) => { setEditingBranch(b); setShowBranchModal(true); }}
          onDeleteBranch={handleDeleteBranch}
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
