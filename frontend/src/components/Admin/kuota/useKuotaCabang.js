import { useEffect, useMemo, useState } from 'react';
import useKuotaAI from './useKuotaAI';
import { opsiCabang, opsiPerusahaan, rapikanCabang, saringTenant } from '../../../utils/aiQuotaOverview';
import { createQuotaDraft } from '../../../utils/aiQuotaForm';
import { errorMessage, payloadSeksi } from '../../../utils/aiQuotaTampil';

const EMPTY = [];

// Data dan keadaan halaman Kuota AI: daftar cabang, filter cakupan, cabang terpilih beserta draf
// isiannya, seksi aktif, simpan, dan reset jendela. Tampilannya ada di AIQuotasPage dan komponen kuota/.
export default function useKuotaCabang() {
  const { muatKuota, simpanKuota, resetKuota } = useKuotaAI();
  const [tenants, setTenants] = useState(EMPTY);
  const [selectedBranch, setSelectedBranch] = useState('');
  const [filterPerusahaan, setFilterPerusahaan] = useState(EMPTY);
  const [filterCabang, setFilterCabang] = useState(EMPTY);
  const [draftState, setDraftState] = useState({ branchCode: '', values: createQuotaDraft() });
  const [section, setSection] = useState('overview');
  const [loading, setLoading] = useState(true);
  const [reloadKey, setReloadKey] = useState(0);
  const [loadError, setLoadError] = useState('');
  const [saving, setSaving] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [message, setMessage] = useState(null);
  const [formError, setFormError] = useState('');
  const [confirmReset, setConfirmReset] = useState(false);

  const selectedTenant = tenants.find(tenant => tenant.branch_code === selectedBranch) || null;
  const draft = selectedTenant && draftState.branchCode === selectedTenant.branch_code
    ? draftState.values
    : createQuotaDraft(selectedTenant || {});
  const dalamCakupan = useMemo(
    () => saringTenant(tenants, { perusahaan: filterPerusahaan, cabang: filterCabang }),
    [tenants, filterPerusahaan, filterCabang],
  );
  // Tanpa filter, riwayat mencakup seluruh cabang tanpa menyebut kodenya satu
  // per satu. Referensinya distabilkan supaya perubahan lain tidak memicu muat ulang.
  const kodeCabangRiwayat = useMemo(
    () => (filterPerusahaan.length || filterCabang.length ? dalamCakupan.map(tenant => tenant.branch_code) : EMPTY),
    [dalamCakupan, filterPerusahaan, filterCabang],
  );
  const pilihanPerusahaan = useMemo(() => opsiPerusahaan(tenants), [tenants]);
  const pilihanCabang = useMemo(() => opsiCabang(tenants, filterPerusahaan), [tenants, filterPerusahaan]);

  useEffect(() => {
    const controller = new AbortController();
    async function loadTenants() {
      try {
        const records = await muatKuota(controller.signal);
        if (controller.signal.aborted) return;
        setTenants(records);
        // Tanpa cabang terpilih = ringkasan semua cabang; detail hanya dibuka
        // lewat tombol Kelola dan tetap bertahan selama cabangnya masih ada.
        setSelectedBranch(current => records.some(tenant => tenant.branch_code === current) ? current : '');
        setLoadError('');
      } catch (error) {
        if (controller.signal.aborted || error.name === 'AbortError' || error.code === 'ERR_CANCELED') return;
        // error.message axios ("Network Error") bukan kalimat untuk pengguna; detail server tetap diutamakan.
        setLoadError(errorMessage(error, 'Daftar cabang gagal dimuat. Periksa koneksi, lalu coba lagi.'));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    loadTenants();
    return () => controller.abort();
  }, [reloadKey, muatKuota]);

  const reloadTenants = () => {
    setLoading(true);
    setLoadError('');
    setReloadKey(current => current + 1);
  };

  const kembaliKeRingkasan = () => {
    setSelectedBranch('');
    setSection('overview');
    setFormError('');
    setMessage(null);
  };

  const ubahPerusahaan = nilai => {
    setFilterPerusahaan(nilai);
    setFilterCabang(current => rapikanCabang(current, tenants, nilai));
  };

  const aturUlangFilter = () => { setFilterPerusahaan(EMPTY); setFilterCabang(EMPTY); };

  const selectTenant = branchCode => {
    const tenant = tenants.find(item => item.branch_code === branchCode);
    setSelectedBranch(branchCode);
    setDraftState({ branchCode, values: createQuotaDraft(tenant || {}) });
    setSection('overview');
    setFormError('');
    setMessage(null);
  };

  // Pindah seksi (Ringkasan / Kuota / Langganan): galat dan pesan seksi sebelumnya dibersihkan.
  const pilihSeksi = id => {
    setSection(id);
    setFormError('');
    setMessage(null);
  };

  const setField = (field, value) => {
    setDraftState(current => {
      const values = current.branchCode === selectedTenant?.branch_code
        ? current.values
        : createQuotaDraft(selectedTenant || {});
      return { branchCode: selectedTenant?.branch_code || '', values: { ...values, [field]: value } };
    });
    setFormError('');
    setMessage(null);
  };

  const handleSave = async event => {
    event.preventDefault();
    if (!selectedTenant) return;
    setFormError('');
    setMessage(null);
    let payload;
    try {
      payload = payloadSeksi(section, draft);
    } catch (error) {
      setFormError(error.message);
      return;
    }

    setSaving(true);
    try {
      await simpanKuota(selectedTenant.branch_code, payload);
      const savedLabel = section === 'quota' ? 'Kuota dan jadwal reset' : 'Masa langganan AI';
      setMessage({ type: 'success', text: `${savedLabel} untuk ${selectedTenant.branch_name || selectedTenant.branch_code} berhasil disimpan.` });
      reloadTenants();
    } catch (error) {
      setFormError(errorMessage(error, 'Pengaturan belum tersimpan. Periksa nilai dan coba lagi.'));
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    if (!selectedTenant) return;
    setResetting(true);
    setMessage(null);
    try {
      await resetKuota(selectedTenant.branch_code);
      setConfirmReset(false);
      setMessage({ type: 'success', text: 'Jendela pemakaian baru dimulai. Riwayat pemakaian tetap tersimpan.' });
      reloadTenants();
    } catch (error) {
      setMessage({ type: 'error', text: errorMessage(error, 'Jendela kuota tidak berhasil direset. Riwayat tidak diubah.') });
    } finally {
      setResetting(false);
    }
  };

  const mintaReset = () => { setMessage(null); setConfirmReset(true); };

  return {
    tenants, selectedTenant, draft, section, loading, loadError, saving, resetting, message, formError, confirmReset,
    filterPerusahaan, filterCabang, dalamCakupan, kodeCabangRiwayat, pilihanPerusahaan, pilihanCabang,
    reloadTenants, kembaliKeRingkasan, ubahPerusahaan, setFilterCabang, aturUlangFilter, selectTenant, pilihSeksi,
    setField, handleSave, handleReset, mintaReset, setConfirmReset,
  };
}
