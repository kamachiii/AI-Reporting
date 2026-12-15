import { useState } from 'react';
import { Plus } from 'lucide-react';
import ConfirmationDialog from './common/ConfirmationDialog';
import SkeletonTable from './common/SkeletonTable';
import CompanyModal from './company/CompanyModal';
import CompanyDetailModal from './company/CompanyDetailModal';
import CompaniesTable from './company/CompaniesTable';
import BranchModal from './branch/BranchModal';
import BranchDetailModal from './branch/BranchDetailModal';
import BranchesTable from './branch/BranchesTable';
import ConnectDbModal from './tenants/ConnectDbModal';
import useCompanyBranchData from '../../hooks/useCompanyBranchData';
import useKelolaPerusahaanCabang from './useKelolaPerusahaanCabang';
import ResourceError from './common/ResourceError';
import TabGaris from './common/TabGaris';
import BilahCari from './common/BilahCari';
import Tombol from '../ui/Tombol';

/**
 * Orkestrator tipis: state data & tabel ada di useCompanyBranchData +
 * sub-komponen company/CompaniesTable & branch/BranchesTable; aksi tulis (CRUD, tenant, konfirmasi)
 * ada di useKelolaPerusahaanCabang. File ini hanya menyusun layout.
 */
export default function CompanyBranchesTab() {
  const data = useCompanyBranchData();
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
  const {
    showCompanyModal, setShowCompanyModal, editingCompany, showBranchModal, setShowBranchModal, editingBranch,
    connectDbBranch, setConnectDbBranch, saving, processingCode, confirmState, setConfirmState,
    bukaModalCompany, bukaModalBranch,
    handleSaveCompany, handleToggleCompany, handleDeleteCompany, handleSaveBranch, handleDeleteBranch,
    handleToggleBranchStatus, handleTestTenant, handleSaveConnectDb, handleDisconnectTenant,
  } = useKelolaPerusahaanCabang({ fetchData, branches: data.branches, tenantData });

  // ---- SUB-TAB ----
  const [activeTab, setActiveTab] = useState('companies');

  // ---- DETAIL MODALS ----
  const [detailCompany, setDetailCompany] = useState(null);
  const [detailBranch, setDetailBranch] = useState(null);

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
          <Tombol variasi="utama" onClick={() => bukaModalCompany(null)}>
            <Plus size={16} aria-hidden="true" /> Tambah Perusahaan
          </Tombol>
        ) : (
          <Tombol variasi="utama" onClick={() => bukaModalBranch(null)}>
            <Plus size={16} aria-hidden="true" /> Tambah Cabang
          </Tombol>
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
          onEdit={(c) => bukaModalCompany(c)}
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
          onEditBranch={(b) => bukaModalBranch(b)}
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
