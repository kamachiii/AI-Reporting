import { useState, useEffect, useId } from 'react';
import { CheckCircle, XCircle, Eye, EyeOff, RefreshCw, Loader2, Info, Zap, Cpu, Wifi, ChevronDown } from 'lucide-react';
import ModalFrame from '../common/ModalFrame';
import ModelPickerModal from './ModelPickerModal';
import TargetPicker from './TargetPicker';
import PemilihData from '../common/PemilihData';
import TombolTutupModal from '../common/TombolTutupModal';
import toast from 'react-hot-toast';
import { formAwalAiConfig, kunciSesiAiConfig, placeholderBaseUrl, tarifAwalAiConfig } from '../../../utils/aiConfigForm';
import useAIConfigModal from './useAIConfigModal';
import { pesanGalat } from '../../../utils/pesanGalat';

/**
 * Modal tambah/edit konfigurasi AI.
 * State form dimiliki modal ini; parent menerima hasil via onSave(payload).
 * editing (object | null) menentukan mode edit/tambah.
 */
export default function AIConfigModal({ isOpen, onClose, onSave, editing }) {
  const isEdit = !!editing;
  const idDasar = useId();
  const id = (nama) => `${idDasar}-${nama}`;
  const { muatOpsiTarget, ujiDraft, ambilModel } = useAIConfigModal();

  const [form, setForm] = useState(() => formAwalAiConfig(editing));
  const [pricing, setPricing] = useState(() => tarifAwalAiConfig(editing));
  const [showPass, setShowPass] = useState(false);
  const [fetchingModels, setFetchingModels] = useState(false);
  const [models, setModels] = useState([]);
  const [isTesting, setIsTesting] = useState(false);
  const [testResult, setTestResult] = useState(null);
  const [isModelPickerOpen, setIsModelPickerOpen] = useState(false);
  const [targetOptions, setTargetOptions] = useState([]);

  // Muat ulang isi form setiap kali modal dibuka (lihat utils/aiConfigForm.js).
  // Disesuaikan saat render, bukan lewat effect, agar tidak ada satu frame
  // yang menampilkan isi konfigurasi sebelumnya.
  const kunciSesi = kunciSesiAiConfig(isOpen, editing);
  const [sesiTerakhir, setSesiTerakhir] = useState(kunciSesi);
  if (kunciSesi !== sesiTerakhir) {
    setSesiTerakhir(kunciSesi);
    if (kunciSesi !== null) {
      setForm(formAwalAiConfig(editing));
      setPricing(tarifAwalAiConfig(editing));
      setModels([]);
      setTestResult(null);
      setShowPass(false);
      setTargetOptions([]);
    }
  }

  // Muat opsi TargetPicker sesuai scope (sekali per perubahan scope)
  useEffect(() => {
    if (!isOpen || form.scope === 'global') return;
    let cancelled = false;
    const dimuat = muatOpsiTarget(form.scope);
    if (dimuat) {
      dimuat.then((opsi) => {
        if (cancelled) return;
        setTargetOptions(opsi);
      }).catch(() => setTargetOptions([]));
    }
    return () => { cancelled = true; };
  }, [isOpen, form.scope, muatOpsiTarget]);


  const handleTestDraft = async () => {
    if (!isEdit && !form.api_key) {
      toast.error('Masukkan API Key terlebih dahulu');
      return;
    }
    if (form.api_type === 'openai' && !form.base_url) {
      toast.error('Base URL wajib diisi');
      return;
    }
    setTestResult(null);
    setIsTesting(true);
    try {
      const result = await ujiDraft(form.api_type, form.base_url, form.api_key, isEdit ? editing.id : null);
      setTestResult(result);
    } catch {
      setTestResult({ status: 'disconnected', message: 'Gagal melakukan uji koneksi' });
    } finally {
      setIsTesting(false);
    }
  };

  const handleFetchModels = async () => {
    if (!isEdit && !form.api_key) {
      toast.error('Masukkan API Key terlebih dahulu');
      return;
    }
    if (form.api_type === 'openai' && !form.base_url) {
      toast.error('Base URL wajib diisi');
      return;
    }
    setFetchingModels(true);
    setModels([]);
    try {
      const result = await ambilModel(form.provider || 'Custom', form.api_key, form.api_type, form.base_url, isEdit ? editing.id : null);
      setModels(result.models || []);
      if (result.models?.length > 0) {
        toast.success(`Berhasil mengambil ${result.models.length} model!`);
      } else {
        toast.error('Tidak ada model yang ditemukan untuk provider ini.');
      }
    } catch (e) {
      toast.error(pesanGalat(e, 'Gagal mengambil model'));
    } finally {
      setFetchingModels(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    // Base URL wajib utk api_type openai — default OpenAI menyesatkan utk provider lain
    // (insiden 2026-09-02: key ByNara + base_url OpenAI = gagal test & fetch model).
    if (form.api_type === 'openai' && !form.base_url.trim()) {
      toast.error('Base URL wajib diisi (harus cocok dengan provider API key-mu)');
      return;
    }
    // Model kosong baru ketahuan saat chat gagal; tolak sejak disimpan.
    if (!String(form.model || '').trim()) {
      toast.error('Pilih model terlebih dahulu (klik ikon refresh untuk memuat daftar model).');
      return;
    }
    // Payload identik dengan skema backend; password/api_key kosong saat edit = tidak diubah
    const hasPricing = pricing.input_per_million !== '' || pricing.output_per_million !== '';
    if (hasPricing && (pricing.input_per_million === '' || pricing.output_per_million === '')) {
      toast.error('Isi kedua tarif input dan output, atau kosongkan keduanya.'); return;
    }
    onSave({ ...form, target_id: form.target_id.trim(), manual_pricing:hasPricing ? { ...pricing,cached_input_per_million:pricing.cached_input_per_million === '' ? null : pricing.cached_input_per_million } : null });
  };

  return (
    <ModalFrame
      open={isOpen}
      onClose={onClose}
      labelId="ai-config-judul"
      panelClassName="max-w-lg"
    >
      <div className="relative max-h-[90vh] overflow-y-auto rounded-xl border border-hairline bg-surface p-6 shadow-xl">
        <TombolTutupModal onClick={onClose} className="absolute right-3 top-3" />
        <h3 id="ai-config-judul" className="font-serif text-lg text-ink mb-4 pr-8">
          {isEdit ? 'Edit Konfigurasi AI' : 'Tambah Konfigurasi AI'}
        </h3>
        <form onSubmit={handleSubmit} className="space-y-3">

          <fieldset className="border border-hairline rounded-md p-3 space-y-2">
            <legend className="text-sm font-medium">Tarif manual per 1 juta token</legend>
            <p className="text-xs text-muted">Dipakai untuk estimasi biaya, bukan tagihan aktual provider. Input cache memakai tarif cache bila tersedia. Tarif cache kosong memakai tarif input biasa, sehingga estimasi belum memperhitungkan diskon cache. Kosongkan kedua tarif bila belum diketahui.</p>
            <div className="grid grid-cols-2 gap-3">
              {[['input_per_million','Input biasa'],['cached_input_per_million','Input cache (opsional)'],['output_per_million','Output']].map(([key,label]) => <label key={key} className="text-xs">{label}<input aria-label={`Tarif ${label} per sejuta token`} type="number" min="0" max="1000000000" step="any" className="w-full border border-hairline rounded-md px-3 py-2 tabular-nums font-mono focus-visible:ring-1 focus-visible:ring-primary/40" value={pricing[key]} onChange={(e) => setPricing({ ...pricing, [key]:e.target.value })} /></label>)}
            </div>
            <div className="block text-xs"><span className="block">Mata uang tarif manual</span><PemilihData label="Mata uang tarif manual" judul="Pilih mata uang tarif" nilai={pricing.currency} cadangan="Pilih mata uang" pilihan={[{ value: 'USD', label: 'Dolar AS', hint: 'USD' }, { value: 'IDR', label: 'Rupiah', hint: 'IDR' }]} onPilih={(nilai) => setPricing({ ...pricing, currency: nilai })} cariPlaceholder="Cari mata uang" kelasTombol="w-full" /></div>
          </fieldset>
          {/* Scope */}
          <div>
            <span id={id('scope')} className="block text-sm font-medium text-ink mb-2">Scope</span>
            <div role="group" aria-labelledby={id('scope')} className="flex gap-2 border border-hairline rounded-md p-1 bg-surface-soft">
              {['global', 'tenant', 'user'].map((s) => (
                <button key={s} type="button"
                  onClick={() => { setTargetOptions([]); setForm({ ...form, scope: s, target_id: '' }); }}
                  className={`flex-1 py-1.5 text-xs font-medium rounded transition-colors ${
                    form.scope === s ? 'bg-surface text-ink shadow-sm' : 'text-muted hover:text-ink'
                  }`}>
                  {s === 'global' ? 'Global' : s === 'tenant' ? 'Tenant' : 'User'}
                </button>
              ))}
            </div>
          </div>

          {/* Target — autocomplete dari data nyata (bukan input bebas) */}
          {form.scope !== 'global' && (
            <div className="pt-1 pb-2">
              <label id={id('target-label')} htmlFor={id('target')} className="block text-sm font-medium text-ink mb-1">
                {form.scope === 'tenant' ? 'Cabang Terhubung' : 'User (role user)'}
              </label>
              <TargetPicker
                id={id('target')}
                labelId={id('target-label')}
                value={form.target_id}
                onChange={(v) => setForm({ ...form, target_id: v })}
                options={targetOptions}
                placeholder={form.scope === 'tenant' ? 'Pilih cabang...' : 'Pilih user...'}
              />
              {targetOptions.length === 0 && (
                <p className="text-xs text-muted mt-1">
                  {form.scope === 'tenant'
                    ? 'Belum ada cabang terhubung database. Hubungkan dulu di menu Database & Tenant.'
                    : 'Belum ada user role "user" terdaftar.'}
                </p>
              )}
            </div>
          )}

          {/* Provider & API Type */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={id('provider')} className="block text-sm font-medium text-ink mb-1">Nama Provider</label>
              <input id={id('provider')} type="text" value={form.provider} onChange={(e) => setForm({ ...form, provider: e.target.value })}
                placeholder="OpenAI / AgentRouter"
                className="w-full text-sm px-3 py-2 border border-hairline rounded-md bg-canvas focus:ring-2 focus:ring-primary/30" />
            </div>
            <div>
              <span id={id('tipe-api')} className="block text-sm font-medium text-ink mb-1">Tipe API</span>
              <div role="group" aria-labelledby={id('tipe-api')} className="flex gap-2 border border-hairline rounded-md p-1 bg-surface-soft">
                <button type="button" onClick={() => setForm({ ...form, api_type: 'openai', model: '' })}
                  className={`flex-1 py-1.5 text-xs font-medium rounded transition-colors flex items-center justify-center gap-1 ${
                    form.api_type === 'openai' ? 'bg-primary text-on-primary shadow-sm' : 'text-muted hover:text-ink'
                  }`}>
                  <Zap size={14} /> OpenAI
                </button>
                <button type="button" onClick={() => setForm({ ...form, api_type: 'anthropic', model: '' })}
                  className={`flex-1 py-1.5 text-xs font-medium rounded transition-colors flex items-center justify-center gap-1 ${
                    form.api_type === 'anthropic' ? 'bg-primary text-on-primary shadow-sm' : 'text-muted hover:text-ink'
                  }`}>
                  <Cpu size={14} /> Anthropic
                </button>
              </div>
            </div>
          </div>

          {/* Base URL & API Key */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={id('base-url')} className="block text-sm font-medium text-ink mb-1">Base URL</label>
              <input id={id('base-url')} type="text" value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })}
                placeholder={placeholderBaseUrl(form.api_type)}
                className="w-full px-3 py-2 border border-hairline rounded-md bg-canvas focus:ring-2 focus:ring-primary/30 h-9 text-sm" />
            </div>
            <div>
              <label htmlFor={id('api-key')} className="block text-sm font-medium text-ink mb-1">API Key</label>
              <div className="flex gap-1 items-center w-full">
                <div className="relative flex-1 min-w-0">
                  <input id={id('api-key')} type={showPass ? 'text' : 'password'} value={form.api_key}
                    onChange={(e) => setForm({ ...form, api_key: e.target.value })}
                    className="w-full px-3 py-2 border border-hairline rounded-md bg-canvas focus:ring-2 focus:ring-primary/30 text-sm h-9"
                    placeholder={'sk-...'}
                    title={isEdit ? 'Kosongkan jika tidak ingin mengubah' : null} />
                  <button type="button" onClick={() => setShowPass(!showPass)} aria-label={showPass ? 'Sembunyikan API Key' : 'Tampilkan API Key'} className="absolute right-1.5 top-1/2 -translate-y-1/2 text-muted hover:text-ink">
                    {showPass ? <EyeOff size={14} /> : <Eye size={14} />}
                  </button>
                </div>
                <button type="button" onClick={handleFetchModels} disabled={fetchingModels}
                  className="h-9 w-9 flex items-center justify-center bg-surface-soft text-ink rounded-md border border-hairline hover:bg-hairline transition-colors disabled:opacity-50"
                  title="Refresh Model">
                  {fetchingModels ? <RefreshCw className="animate-spin" size={14} /> : <RefreshCw size={14} />}
                </button>
                <button type="button" onClick={handleTestDraft} disabled={isTesting}
                  className="h-9 w-9 flex items-center justify-center bg-surface-soft text-ink rounded-md border border-hairline hover:bg-hairline transition-colors disabled:opacity-50"
                  title="Uji Koneksi">
                  {isTesting ? <Loader2 className="animate-spin" size={14} /> : <Wifi size={14} />}
                </button>
              </div>
              {testResult && (
                <div className={`text-xs mt-1 flex items-center gap-1 ${testResult.status === 'connected' ? 'text-success' : 'text-error'}`}>
                  {testResult.status === 'connected' ? <CheckCircle size={12} /> : <XCircle size={12} />}
                  {testResult.message}
                </div>
              )}
            </div>
          </div>

          {/* Model & Temperature */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label id={id('model-label')} htmlFor={id('model')} className="block text-sm font-medium text-ink mb-1">Model</label>
              <button id={id('model')} type="button" aria-labelledby={`${id('model-label')} ${id('model-nilai')}`} onClick={() => setIsModelPickerOpen(true)}
                className="w-full px-3 py-2 border border-hairline rounded-md bg-canvas text-sm text-left hover:bg-surface-soft transition-colors flex justify-between items-center">
                <span id={id('model-nilai')} className={`${form.model ? 'text-ink' : 'text-muted'}`}>
                  {form.model || 'Klik untuk pilih model'}
                </span>
                <ChevronDown size={14} className="text-muted" />
              </button>
              <ModelPickerModal isOpen={isModelPickerOpen} onClose={() => setIsModelPickerOpen(false)}
                onSelect={(modelId) => { setForm({ ...form, model: modelId }); setIsModelPickerOpen(false); }}
                models={models} />
            </div>
            <div>
              <div className="flex items-center gap-2 mb-1">
                <label htmlFor={id('temperature')} className="block text-sm font-medium text-ink">Temperature</label>
                <span className="cursor-help text-muted hover:text-ink text-sm"
                  title="Semakin rendah (0.1-0.3), AI semakin logis dan presisi. Semakin tinggi (0.7+), AI semakin kreatif tapi kurang akurat. Disarankan 0.1-0.3.">
                  <Info size={14} />
                </span>
              </div>
              <input id={id('temperature')} type="number" step="0.1" min="0" max="1" value={form.temperature}
                onChange={(e) => {
                  const v = parseFloat(e.target.value);
                  setForm({ ...form, temperature: Number.isNaN(v) ? 0 : Math.min(1, Math.max(0, v)) });
                }}
                className="w-full px-3 py-2 border border-hairline rounded-md bg-canvas focus:ring-2 focus:ring-primary/30" />
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t border-hairline mt-4">
            <button type="button" onClick={onClose} className="px-4 py-2 border border-hairline rounded-md text-sm hover:bg-surface-soft">Batal</button>
            <button type="submit" className="px-4 py-2 bg-primary text-on-primary rounded-md text-sm hover:bg-primary-active">
              {isEdit ? 'Update Config AI' : 'Simpan Config AI'}
            </button>
          </div>
        </form>
      </div>
    </ModalFrame>
  );
}
