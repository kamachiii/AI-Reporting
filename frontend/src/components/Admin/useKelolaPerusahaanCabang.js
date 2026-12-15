import { useState } from 'react';
import { notify } from '../../utils/notification';
import useAdminShortcuts from '../../hooks/useAdminShortcuts';
import useCompanyBranchAksi from './useCompanyBranchAksi';
import tampilkanToastTenant from './company/tampilkanToastTenant';
import {
  cabangUntukPutus, galatMenyebutTenant, konfirmasiHapusCabang, konfirmasiHapusCompany, konfirmasiPutusTenant,
  konfirmasiToggleCabang, konfirmasiToggleCompany, payloadToggleCompany, pesanToggleCabang, pesanToggleCompany,
} from '../../utils/perusahaanCabangTeks';

// Aksi tulis halaman Perusahaan & Cabang: modal tambah/ubah, konfirmasi, uji dan hubungkan database tenant.
// Data dimuat oleh useCompanyBranchData; `fetchData` memuat ulang setelah tiap aksi berhasil.
// Props: fetchData, branches (daftar cabang, untuk nama di dialog putus koneksi), tenantData (peta kode -> tenant).
export default function useKelolaPerusahaanCabang({ fetchData, branches, tenantData }) {
  const aksi = useCompanyBranchAksi();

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

  // Pembuka modal (null = tambah baru).
  const bukaModalCompany = (company) => { setEditingCompany(company); setShowCompanyModal(true); };
  const bukaModalBranch = (branch) => { setEditingBranch(branch); setShowBranchModal(true); };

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
      ...konfirmasiToggleCompany(company),
      onConfirm: async () => {
        setProcessingCode(company.code);
        try {
          await aksi.ubahPerusahaan(company.code, payloadToggleCompany(company));
          notify.success(pesanToggleCompany(company));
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
      ...konfirmasiHapusCompany(code),
      onConfirm: async () => {
        setProcessingCode(code);
        try {
          await aksi.hapusPerusahaan(code);
          notify.success('Perusahaan berhasil dihapus');
          await fetchData();
        } catch (e) {
          const detail = e.response?.data?.detail || 'Gagal menghapus perusahaan';
          if (galatMenyebutTenant(detail)) tampilkanToastTenant(detail);
          else notify.error(detail);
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
      ...konfirmasiHapusCabang(code),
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

  const handleToggleBranchStatus = (b) => {
    setConfirmState({
      ...konfirmasiToggleCabang(b),
      onConfirm: async () => {
        setProcessingCode(b.code);
        try {
          await aksi.ubahStatusCabang(b.code, !b.is_active);
          notify.success(pesanToggleCabang(b));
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
    const { code, name } = cabangUntukPutus(branch, branches);
    const dbLabel = tenantData[code]?.db_name_label || 'database';

    setConfirmState({
      ...konfirmasiPutusTenant({ code, name, dbLabel }),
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

  return {
    showCompanyModal, setShowCompanyModal, editingCompany, showBranchModal, setShowBranchModal, editingBranch,
    connectDbBranch, setConnectDbBranch, saving, processingCode, confirmState, setConfirmState,
    bukaModalCompany, bukaModalBranch,
    handleSaveCompany, handleToggleCompany, handleDeleteCompany, handleSaveBranch, handleDeleteBranch,
    handleToggleBranchStatus, handleTestTenant, handleSaveConnectDb, handleDisconnectTenant,
  };
}
