import { useCallback, useEffect, useMemo, useState } from 'react';
import { Building2, Loader2, Plus, RefreshCw, Save, ShieldCheck } from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import ResourceError from '../common/ResourceError';

const LABEL_BADGE = 'inline-flex items-center gap-1 rounded-full border border-hairline px-2 py-0.5 text-[11px] font-medium';

function ratakan(nodes, depth = 0) {
  return nodes.flatMap((node) => [
    { ...node, depth },
    ...ratakan(node.children || [], depth + 1),
  ]);
}

function pesanGalat(error, bawaan) {
  return error?.response?.data?.detail || bawaan;
}

export default function RolePerusahaanTab() {
  const [perusahaan, setPerusahaan] = useState([]);
  const [company, setCompany] = useState('');
  const [roles, setRoles] = useState([]);
  const [role, setRole] = useState('');
  const [kategori, setKategori] = useState([]);
  const [cabang, setCabang] = useState([]);
  const [branch, setBranch] = useState('');
  const [grant, setGrant] = useState(null);
  const [checked, setChecked] = useState(() => new Set());
  const [memuat, setMemuat] = useState(true);
  const [sibuk, setSibuk] = useState(false);
  const [galat, setGalat] = useState('');
  const [form, setForm] = useState({ role: '', label: '', description: '' });

  const datarKategori = useMemo(() => ratakan(kategori), [kategori]);
  const roleAktif = roles.find((item) => item.role === role) || null;

  const muatPerusahaan = useCallback(async () => {
    const data = await api.getPerusahaanRingkasan();
    const items = Array.isArray(data?.items) ? data.items : [];
    setPerusahaan(items);
    setCompany((sekarang) => (items.some((i) => i.code === sekarang) ? sekarang : items[0]?.code || ''));
  }, []);

  const muatRoles = useCallback(async (kode) => {
    if (!kode) return;
    const data = await api.getPerusahaanRoles(kode);
    const items = Array.isArray(data?.items) ? data.items : [];
    setRoles(items);
    setRole((sekarang) => (items.some((i) => i.role === sekarang) ? sekarang : items[0]?.role || ''));
  }, []);

  const muatKatalog = useCallback(async () => {
    const data = await api.getKatalogKategori();
    setKategori(Array.isArray(data?.items) ? data.items : []);
  }, []);

  const muatCabang = useCallback(async (kode) => {
    if (!kode) return;
    const data = await api.getPerusahaanCabang(kode);
    setCabang(Array.isArray(data?.items) ? data.items : []);
    setBranch('');
  }, []);

  const muatGrant = useCallback(async (kode, namaRole) => {
    if (!kode || !namaRole) return;
    setGrant(await api.getRoleKategori(namaRole, kode));
  }, []);

  useEffect(() => {
    let batal = false;
    (async () => {
      setMemuat(true);
      setGalat('');
      try {
        await Promise.all([muatPerusahaan(), muatKatalog()]);
      } catch (error) {
        if (!batal) setGalat(pesanGalat(error, 'Data perusahaan gagal dimuat.'));
      } finally {
        if (!batal) setMemuat(false);
      }
    })();
    return () => { batal = true; };
  }, [muatPerusahaan, muatKatalog]);

  useEffect(() => {
    if (!company) return;
    setGalat('');
    Promise.all([muatRoles(company), muatCabang(company)]).catch((error) => {
      setGalat(pesanGalat(error, 'Role perusahaan gagal dimuat.'));
    });
  }, [company, muatRoles, muatCabang]);

  useEffect(() => {
    muatGrant(company, role).catch((error) => setGalat(pesanGalat(error, 'Pemberian kategori gagal dimuat.')));
  }, [company, role, muatGrant]);

  useEffect(() => {
    const daftar = branch ? (grant?.per_cabang?.[branch] || []) : (grant?.semua_cabang || []);
    setChecked(new Set(daftar));
  }, [grant, branch]);

  const simpan = async () => {
    if (!company || !role) return;
    setSibuk(true);
    try {
      await api.setRoleKategori(role, {
        company_code: company,
        branch_code: branch || null,
        kategori_ids: [...checked],
      });
      await muatGrant(company, role);
      notify.success('Hak kategori role disimpan.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Hak kategori gagal disimpan.'));
    } finally {
      setSibuk(false);
    }
  };

  const buatRole = async (event) => {
    event.preventDefault();
    if (!form.role.trim() || !form.label.trim()) return;
    setSibuk(true);
    try {
      const hasil = await api.buatRolePerusahaan({
        company_code: company,
        role: form.role.trim(),
        label: form.label.trim(),
        description: form.description.trim(),
      });
      setForm({ role: '', label: '', description: '' });
      await muatRoles(company);
      if (hasil?.role) setRole(hasil.role);
      notify.success('Role perusahaan dibuat.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Role gagal dibuat.'));
    } finally {
      setSibuk(false);
    }
  };

  if (memuat) return <div className="flex items-center gap-2 text-sm text-muted"><Loader2 size={16} className="animate-spin" /> Memuat data perusahaan…</div>;
  if (galat) return <ResourceError title="Panel perusahaan belum bisa dimuat" description={galat} onRetry={() => { setGalat(''); muatPerusahaan(); muatKatalog(); }} busy={sibuk} />;

  if (!perusahaan.length) {
    return <p className="rounded-lg border border-hairline p-4 text-sm text-muted">Akun ini belum ditugaskan sebagai admin perusahaan mana pun.</p>;
  }

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-center gap-3 rounded-lg border border-hairline p-4">
        <Building2 size={16} className="text-muted" aria-hidden="true" />
        <label className="text-xs text-muted">Perusahaan</label>
        <select value={company} onChange={(e) => setCompany(e.target.value)} className="rounded-md border border-hairline px-2.5 py-2 text-sm">
          {perusahaan.map((item) => <option key={item.code} value={item.code}>{item.name} ({item.code})</option>)}
        </select>
        <span className={`${LABEL_BADGE} border-hairline text-muted`}>{roles.length} role · {cabang.length} cabang</span>
        <button type="button" onClick={() => { muatRoles(company); muatCabang(company); muatKatalog(); }} disabled={sibuk} className="ml-auto inline-flex items-center gap-2 rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft disabled:opacity-50">
          <RefreshCw size={13} className={sibuk ? 'animate-spin' : ''} /> Segarkan
        </button>
      </section>

      <div className="grid gap-4 lg:grid-cols-[1fr_1.6fr]">
        <section className="rounded-lg border border-hairline">
          <header className="border-b border-hairline px-4 py-3">
            <h3 className="text-sm font-semibold text-ink">Role perusahaan</h3>
            <p className="text-xs text-muted">Role platform bisa dipakai bersama; role lokal hanya milik perusahaan ini.</p>
          </header>
          <ul className="divide-y divide-hairline">
            {roles.map((item) => {
              const grants = item.kategori || {};
              const perCabang = Object.keys(grants.per_cabang || {}).length;
              return (
                <li key={item.role}>
                  <button type="button" onClick={() => setRole(item.role)} className={`flex w-full flex-wrap items-center gap-2 px-4 py-2.5 text-left text-sm hover:bg-surface-soft ${role === item.role ? 'bg-primary/5' : ''}`}>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium text-ink">{item.label}</span>
                      <span className="font-mono text-[11px] text-muted">{item.role}{item.company_code ? ` · ${item.company_code}` : ''}</span>
                    </span>
                    <span className={`${LABEL_BADGE} border-hairline text-muted`}>{(grants.semua_cabang || []).length} semua</span>
                    {perCabang > 0 && <span className={`${LABEL_BADGE} border-primary/30 bg-primary/5 text-primary`}>{perCabang} cabang</span>}
                  </button>
                </li>
              );
            })}
            {roles.length === 0 && <li className="px-4 py-6 text-center text-sm text-muted">Belum ada role.</li>}
          </ul>
          <form onSubmit={buatRole} className="space-y-2 border-t border-hairline p-4">
            <p className="text-xs font-semibold text-ink">Buat role lokal</p>
            <div className="grid gap-2 sm:grid-cols-2">
              <input value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} placeholder="kode role (mis. kasir)" className="rounded-md border border-hairline px-2.5 py-2 font-mono text-xs" />
              <input value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} placeholder="Nama tampilan" className="rounded-md border border-hairline px-2.5 py-2 text-sm" />
            </div>
            <textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="Deskripsi (opsional)" rows={2} className="w-full rounded-md border border-hairline px-2.5 py-2 text-sm" />
            <button type="submit" disabled={sibuk || !form.role.trim() || !form.label.trim()} className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">
              <Plus size={13} /> Buat role
            </button>
          </form>
        </section>

        <section className="rounded-lg border border-hairline">
          <header className="flex flex-wrap items-center gap-3 border-b border-hairline px-4 py-3">
            <div className="min-w-0 flex-1">
              <h3 className="text-sm font-semibold text-ink">Hak kategori · {roleAktif?.label || role || '—'}</h3>
              <p className="text-xs text-muted">Pilih cabang untuk mengatur hak khusus cabang. Pemberian khusus cabang DITAMBAHKAN di atas pemberian “semua cabang”.</p>
            </div>
            <select value={branch} onChange={(e) => setBranch(e.target.value)} className="rounded-md border border-hairline px-2.5 py-2 text-xs">
              <option value="">Semua cabang</option>
              {cabang.map((item) => <option key={item.code} value={item.code}>{item.name} ({item.code})</option>)}
            </select>
          </header>
          <div className="max-h-80 overflow-y-auto px-4 py-2 [scrollbar-gutter:stable]">
            {datarKategori.map((node) => (
              <label key={node.id} className="flex items-center gap-2 py-1 text-sm" style={{ paddingLeft: node.depth * 18 }}>
                <input
                  type="checkbox"
                  checked={checked.has(node.id)}
                  onChange={(e) => setChecked((prev) => {
                    const next = new Set(prev);
                    if (e.target.checked) next.add(node.id); else next.delete(node.id);
                    return next;
                  })}
                />
                <span className="text-ink">{node.nama}</span>
                <span className="font-mono text-[11px] text-muted">{node.kode}</span>
              </label>
            ))}
            {datarKategori.length === 0 && <p className="py-6 text-center text-sm text-muted">Katalog kategori masih kosong — hubungi admin sistem.</p>}
          </div>
          <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline px-4 py-3">
            <span className="inline-flex items-center gap-1 text-xs text-muted"><ShieldCheck size={13} /> {checked.size} kategori dipilih · {branch ? `cabang ${branch}` : 'semua cabang'}</span>
            <button type="button" onClick={simpan} disabled={sibuk || !role} className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">
              <Save size={13} /> Simpan hak kategori
            </button>
          </footer>
        </section>
      </div>
    </div>
  );
}
