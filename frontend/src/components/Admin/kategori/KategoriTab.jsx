import { useCallback, useEffect, useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, Database, Loader2, Pencil, Plus, RefreshCw, Search, ShieldCheck, Trash2, X } from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import useDebounce from '../../../hooks/useDebounce';
import ResourceError from '../common/ResourceError';

const LABEL_BADGE = 'inline-flex items-center gap-1 rounded-full border border-hairline px-2 py-0.5 text-[11px] font-medium';

function ratakan(nodes, depth = 0, induk = '') {
  return nodes.flatMap((node) => [
    { ...node, depth, induk },
    ...ratakan(node.children || [], depth + 1, node.kode),
  ]);
}

function pesanGalat(error, bawaan) {
  return error?.response?.data?.detail || bawaan;
}

function NodePohon({ node, depth, bisaUbah, onUbah, onHapus }) {
  const [buka, setBuka] = useState(depth < 2);
  const punyaAnak = (node.children || []).length > 0;
  return (
    <li>
      <div className="flex flex-wrap items-center gap-2 py-1.5" style={{ paddingLeft: depth * 18 }}>
        <button
          type="button"
          onClick={() => setBuka((v) => !v)}
          disabled={!punyaAnak}
          aria-label={punyaAnak ? (buka ? 'Tutup subkategori' : 'Buka subkategori') : 'Tanpa subkategori'}
          className="flex h-6 w-6 items-center justify-center rounded text-muted disabled:opacity-30 hover:bg-surface-soft"
        >
          {punyaAnak ? (buka ? <ChevronDown size={15} /> : <ChevronRight size={15} />) : <span className="h-1.5 w-1.5 rounded-full bg-hairline" />}
        </button>
        <span className="text-sm font-medium text-ink">{node.nama}</span>
        <span className="font-mono text-xs text-muted">{node.kode}</span>
        <span
          title={`${node.objek_jumlah || 0} objek langsung di kategori ini`}
          className={`${LABEL_BADGE} ml-auto min-w-[72px] justify-center tabular-nums ${node.objek_subtree ? 'border-primary/30 bg-primary/5 text-primary' : 'border-hairline text-muted'}`}
        >
          {node.objek_subtree || 0} objek
        </span>
        {node.is_active === false && <span className={`${LABEL_BADGE} border-error/30 text-error`}>nonaktif</span>}
        {bisaUbah && (
          <span className="flex items-center gap-1">
            <button type="button" onClick={() => onUbah(node)} className="rounded p-1.5 text-muted hover:bg-surface-soft hover:text-ink" aria-label={`Ubah ${node.nama}`}><Pencil size={14} /></button>
            <button type="button" onClick={() => onHapus(node)} className="rounded p-1.5 text-error/70 hover:bg-error/10 hover:text-error" aria-label={`Hapus ${node.nama}`}><Trash2 size={14} /></button>
          </span>
        )}
      </div>
      {buka && punyaAnak && (
        <ul>
          {(node.children || []).map((anak) => (
            <NodePohon key={anak.id} node={anak} depth={depth + 1} bisaUbah={bisaUbah} onUbah={onUbah} onHapus={onHapus} />
          ))}
        </ul>
      )}
    </li>
  );
}

export default function KategoriTab() {
  const [pohon, setPohon] = useState([]);
  const [sumber, setSumber] = useState([]);
  const [sumberId, setSumberId] = useState('');
  const [katalog, setKatalog] = useState(null);
  const [terpetakan, setTerpetakan] = useState(null);
  const [subTab, setSubTab] = useState('katalog');
  const [cari, setCari] = useState('');
  const cariDebounce = useDebounce(cari, 350);
  const [hanyaBelum, setHanyaBelum] = useState(true);
  const [tipe, setTipe] = useState('');
  const [offset, setOffset] = useState(0);
  const [dipilih, setDipilih] = useState(() => new Set());
  const [tujuan, setTujuan] = useState('');
  const [memuat, setMemuat] = useState(true);
  const [sibuk, setSibuk] = useState(false);
  const [galat, setGalat] = useState('');
  const [baru, setBaru] = useState({ nama: '', kode: '', parent: '' });
  const [ubah, setUbah] = useState(null);
  const [pratinjau, setPratinjau] = useState(null);
  const [sumberAktivasi, setSumberAktivasi] = useState(null);

  const datar = useMemo(() => ratakan(pohon), [pohon]);
  const sumberAktif = sumber.find((s) => String(s.id) === String(sumberId)) || null;

  const muatKategori = useCallback(async () => {
    const data = await api.getKategori();
    const items = Array.isArray(data?.items) ? data.items : [];
    const hitung = (nodes) => nodes.map((node) => {
      const anak = hitung(node.children || []);
      const total = (node.objek_jumlah || 0)
        + anak.reduce((jumlah, item) => jumlah + item.objek_subtree, 0);
      return { ...node, children: anak, objek_subtree: total };
    });
    setPohon(hitung(items));
  }, []);

  const muatSumber = useCallback(async () => {
    const data = await api.getKategoriSumber();
    setSumber(Array.isArray(data?.items) ? data.items : []);
  }, []);

  const muatKatalog = useCallback(async () => {
    if (!sumberId) return;
    const params = { limit: 100, offset, hanya_belum: hanyaBelum };
    if (cariDebounce.trim()) params.cari = cariDebounce.trim();
    if (tipe) params.tipe = tipe;
    const data = await api.getKategoriKatalog(sumberId, params);
    setKatalog(data);
  }, [sumberId, offset, hanyaBelum, cariDebounce, tipe]);

  const muatTerpetakan = useCallback(async () => {
    if (!sumberId) return;
    const params = { limit: 100, offset };
    if (cariDebounce.trim()) params.cari = cariDebounce.trim();
    setTerpetakan(await api.getKategoriObjek(sumberId, params));
  }, [sumberId, offset, cariDebounce]);

  useEffect(() => {
    let batal = false;
    (async () => {
      setMemuat(true);
      setGalat('');
      try {
        await Promise.all([muatKategori(), muatSumber()]);
      } catch (error) {
        if (!batal) setGalat(pesanGalat(error, 'Katalog kategori gagal dimuat.'));
      } finally {
        if (!batal) setMemuat(false);
      }
    })();
    return () => { batal = true; };
  }, [muatKategori, muatSumber]);

  useEffect(() => {
    setOffset(0);
    setDipilih(new Set());
  }, [sumberId, hanyaBelum, tipe, cariDebounce, subTab]);

  useEffect(() => {
    if (!sumberId) return;
    const jalan = subTab === 'katalog' ? muatKatalog : muatTerpetakan;
    jalan().catch((error) => setGalat(pesanGalat(error, 'Daftar objek gagal dimuat.')));
  }, [sumberId, subTab, muatKatalog, muatTerpetakan]);

  const segarkan = async () => {
    setSibuk(true);
    try {
      await Promise.all([muatSumber(), muatKategori(),
        subTab === 'katalog' ? muatKatalog() : muatTerpetakan()]);
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal menyegarkan data.'));
    } finally {
      setSibuk(false);
    }
  };

  const tambahKategori = async (event) => {
    event.preventDefault();
    if (!baru.nama.trim()) return;
    setSibuk(true);
    try {
      await api.createKategori({
        nama: baru.nama.trim(),
        kode: baru.kode.trim() || null,
        parent_id: baru.parent ? Number(baru.parent) : null,
      });
      setBaru({ nama: '', kode: '', parent: '' });
      await muatKategori();
      notify.success('Kategori ditambahkan.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Kategori gagal ditambahkan.'));
    } finally {
      setSibuk(false);
    }
  };

  const simpanUbah = async () => {
    if (!ubah?.nama?.trim()) return;
    setSibuk(true);
    try {
      await api.updateKategori(ubah.id, { nama: ubah.nama.trim() });
      setUbah(null);
      await muatKategori();
      notify.success('Nama kategori diperbarui.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Kategori gagal diubah.'));
    } finally {
      setSibuk(false);
    }
  };

  const hapusKategori = async (node) => {
    if (!window.confirm(`Hapus kategori "${node.nama}"? Kategori hanya bisa dihapus bila kosong.`)) return;
    setSibuk(true);
    try {
      await api.deleteKategori(node.id);
      await Promise.all([muatKategori(), muatSumber()]);
      notify.success('Kategori dihapus.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Kategori gagal dihapus.'));
    } finally {
      setSibuk(false);
    }
  };

  const kunciObjek = (item) => `${item.tipe}|${item.tabel.toLowerCase()}`;

  const petakan = async () => {
    if (!tujuan) return notify.error('Pilih kategori tujuan dulu.');
    const objek = (katalog?.items || []).filter((i) => dipilih.has(kunciObjek(i)));
    if (!objek.length) return notify.error('Belum ada objek yang dipilih.');
    setSibuk(true);
    try {
      const hasil = await api.petakanObjek(sumberId, {
        kategori_id: Number(tujuan),
        objek: objek.map((i) => ({ tipe: i.tipe, tabel: i.tabel, kolom: null })),
        ganti: false,
      });
      notify.success(`${hasil?.masuk ?? objek.length} objek dipetakan.`);
      setDipilih(new Set());
      await Promise.all([muatKatalog(), muatSumber(), muatKategori()]);
    } catch (error) {
      notify.error(pesanGalat(error, 'Pemetaan gagal disimpan.'));
    } finally {
      setSibuk(false);
    }
  };

  const lepas = async (objek) => {
    if (!objek.length) return;
    setSibuk(true);
    try {
      const hasil = await api.lepasPemetaan(sumberId, { objek });
      notify.success(`${hasil?.dilepas ?? 0} pemetaan dilepas.`);
      setDipilih(new Set());
      await Promise.all([muatKatalog(), muatTerpetakan(), muatSumber(), muatKategori()]);
    } catch (error) {
      notify.error(pesanGalat(error, 'Pemetaan gagal dilepas.'));
    } finally {
      setSibuk(false);
    }
  };

  const mintaAktivasi = async (item) => {
    setSibuk(true);
    setSumberAktivasi(item);
    try {
      setPratinjau(await api.getPratinjauAktivasi(item.id));
    } catch (error) {
      notify.error(pesanGalat(error, 'Pratinjau aktivasi gagal dimuat.'));
      setSumberAktivasi(null);
    } finally {
      setSibuk(false);
    }
  };

  const ubahMode = async (item, mode) => {
    setSibuk(true);
    try {
      await api.setModeSumber(item.id, mode);
      notify.success(mode === 'kategori' ? 'Sumber kini memakai izin kategori.' : 'Sumber kembali memakai izin lama.');
      setPratinjau(null);
      setSumberAktivasi(null);
      await Promise.all([muatSumber(), muatKatalog()]);
    } catch (error) {
      notify.error(pesanGalat(error, 'Mode sumber gagal diubah.'));
    } finally {
      setSibuk(false);
    }
  };

  if (memuat) return <div className="flex items-center gap-2 text-sm text-muted"><Loader2 size={16} className="animate-spin" /> Memuat katalog…</div>;
  if (galat) return <ResourceError title="Katalog kategori belum bisa dimuat" description={galat} onRetry={segarkan} busy={sibuk} />;

  const totalHalaman = katalog ? Math.max(1, Math.ceil(katalog.total / 100)) : 1;

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-hairline">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold text-ink">Katalog kategori</h3>
            <p className="text-xs text-muted">Pohon kategori sedalam apa pun. Hanya admin sistem yang boleh menambah/mengubah/menghapus.</p>
          </div>
          <button type="button" onClick={segarkan} disabled={sibuk} className="inline-flex items-center gap-2 rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft disabled:opacity-50">
            <RefreshCw size={13} className={sibuk ? 'animate-spin' : ''} /> Segarkan
          </button>
        </header>
        <div className="grid gap-4 p-4 lg:grid-cols-[1.4fr_1fr]">
          <ul className="space-y-0.5 pr-1">
            {pohon.length === 0 && <li className="text-sm text-muted">Belum ada kategori.</li>}
            {pohon.map((node) => (
              <NodePohon key={node.id} node={node} depth={0} bisaUbah onUbah={(n) => setUbah({ id: n.id, nama: n.nama })} onHapus={hapusKategori} />
            ))}
          </ul>
          <form onSubmit={tambahKategori} className="space-y-2 rounded-md border border-hairline p-3">
            <p className="text-xs font-semibold text-ink">Tambah kategori</p>
            <input value={baru.nama} onChange={(e) => setBaru({ ...baru, nama: e.target.value })} placeholder="Nama tampilan" className="w-full rounded-md border border-hairline px-2.5 py-2 text-sm" />
            <input value={baru.kode} onChange={(e) => setBaru({ ...baru, kode: e.target.value })} placeholder="Kode jalur (opsional, mis. unit/spk)" className="w-full rounded-md border border-hairline px-2.5 py-2 font-mono text-xs" />
            <select value={baru.parent} onChange={(e) => setBaru({ ...baru, parent: e.target.value })} className="w-full rounded-md border border-hairline px-2.5 py-2 text-sm">
              <option value="">— akar —</option>
              {datar.map((node) => <option key={node.id} value={node.id}>{'· '.repeat(node.depth)}{node.nama}</option>)}
            </select>
            <button type="submit" disabled={sibuk || !baru.nama.trim()} className={`inline-flex w-full items-center justify-center gap-2 rounded-md border px-3 py-2 text-xs font-semibold ${sibuk || !baru.nama.trim() ? 'cursor-not-allowed border-hairline bg-surface-soft text-muted' : 'border-primary bg-primary text-white hover:bg-primary/90'}`}>
              <Plus size={13} /> Tambah
            </button>
          </form>
        </div>
      </section>

      <section className="rounded-lg border border-hairline">
        <header className="border-b border-hairline px-4 py-3">
          <h3 className="text-sm font-semibold text-ink">Sumber data & status pemetaan</h3>
          <p className="text-xs text-muted">Migrasi bertahap per sumber: mode “lama” memakai izin role lama; mode “kategori” menutup objek yang belum dipetakan.</p>
        </header>
        <div className="divide-y divide-hairline">
          {sumber.map((item) => {
            const ringkas = item.ringkasan || {};
            const belum = ringkas.belum_dipetakan ?? 0;
            return (
              <div key={item.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <Database size={16} className="text-muted" aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-ink">{item.name}</p>
                  <p className="text-xs text-muted">{item.db_engine} · {item.db_name} · {ringkas.tabel_dipetakan ?? 0}/{ringkas.katalog_tabel ?? 0} objek dipetakan</p>
                </div>
                <span className={`${LABEL_BADGE} ${item.mode === 'kategori' ? 'border-primary/30 bg-primary/5 text-primary' : 'border-hairline text-muted'}`}>
                  <ShieldCheck size={12} /> mode {item.mode}
                </span>
                <span className={`${LABEL_BADGE} ${belum ? 'border-warning/40 text-warning' : 'border-success/30 text-success'}`}>{belum ? `${belum} belum` : 'tuntas'}</span>
                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" onClick={() => { setSumberId(String(item.id)); setSubTab('katalog'); }} className="rounded-md border border-hairline px-3 py-1.5 text-xs hover:bg-surface-soft">Kelola pemetaan</button>
                  {item.mode === 'kategori' ? (
                    <button type="button" disabled={sibuk} onClick={() => ubahMode(item, 'lama')} className="rounded-md border border-hairline px-3 py-1.5 text-xs text-muted hover:bg-surface-soft disabled:opacity-50">Kembalikan ke lama</button>
                  ) : (
                    <button type="button" disabled={sibuk || belum > 0} title={belum ? 'Lengkapi pemetaan dulu' : 'Aktifkan mode kategori'} onClick={() => mintaAktivasi(item)} className={`rounded-md border px-3 py-1.5 text-xs font-semibold ${sibuk || belum > 0 ? 'cursor-not-allowed border-hairline bg-surface-soft text-muted' : 'border-primary bg-primary text-white hover:bg-primary/90'}`}>Aktifkan kategori</button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {sumberAktivasi && pratinjau && (
        <section className="rounded-lg border border-warning/40 bg-warning/5 p-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-ink">Pratinjau aktivasi · {sumberAktivasi.name}</h3>
              <p className="text-xs text-muted">Role {pratinjau.ringkas?.role ?? 0} · menyempit {pratinjau.ringkas?.menyempit ?? 0} · meluas {pratinjau.ringkas?.meluas ?? 0}. Tanpa pemberian kategori, role kehilangan akses data (fail-closed).</p>
            </div>
            <button type="button" onClick={() => { setPratinjau(null); setSumberAktivasi(null); }} className="rounded p-1 text-muted hover:bg-white" aria-label="Tutup pratinjau"><X size={15} /></button>
          </div>
          <div className="mt-3 max-h-56 overflow-y-auto rounded-md border border-hairline bg-white">
            <table className="w-full text-xs">
              <thead className="bg-surface-soft text-left text-muted"><tr><th className="px-3 py-2">Role</th><th className="px-3 py-2">Izin lama</th><th className="px-3 py-2">Izin kategori</th><th className="px-3 py-2">Ditutup (contoh)</th></tr></thead>
              <tbody>
                {(pratinjau.items || []).map((row) => (
                  <tr key={row.role} className="border-t border-hairline">
                    <td className="px-3 py-1.5 font-mono">{row.role}</td>
                    <td className="px-3 py-1.5 tabular-nums">{row.lama_jumlah}</td>
                    <td className="px-3 py-1.5 tabular-nums">{row.kategori_jumlah}</td>
                    <td className="px-3 py-1.5 text-muted">{(row.ditutup || []).slice(0, 3).join(', ') || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <button type="button" onClick={() => { setPratinjau(null); setSumberAktivasi(null); }} className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft">Batal</button>
            <button type="button" onClick={() => ubahMode(sumberAktivasi, 'kategori')} disabled={sibuk} className="rounded-md border border-primary bg-primary px-3 py-2 text-xs font-semibold text-white hover:bg-primary/90 disabled:opacity-50">Aktifkan sekarang</button>
          </div>
        </section>
      )}

      {sumberAktif && (
        <section className="rounded-lg border border-hairline">
          <header className="flex flex-wrap items-center gap-3 border-b border-hairline px-4 py-3">
            <div className="min-w-0 flex-1">
              <h3 className="text-sm font-semibold text-ink">Pemetaan objek · {sumberAktif.name}</h3>
              <p className="text-xs text-muted">Centang objek lalu petakan ke kategori. Objek boleh masuk lebih dari satu kategori (union).</p>
            </div>
            <div className="flex rounded-md border border-hairline p-0.5 text-xs">
              <button type="button" onClick={() => setSubTab('katalog')} className={`rounded px-3 py-1.5 ${subTab === 'katalog' ? 'bg-primary/10 text-primary' : 'text-muted'}`}>Katalog</button>
              <button type="button" onClick={() => setSubTab('terpetakan')} className={`rounded px-3 py-1.5 ${subTab === 'terpetakan' ? 'bg-primary/10 text-primary' : 'text-muted'}`}>Terpetakan</button>
            </div>
          </header>
          <div className="flex flex-wrap items-center gap-2 border-b border-hairline px-4 py-3">
            <label className="flex min-w-[220px] flex-1 items-center gap-2 rounded-md border border-hairline px-2.5 py-2">
              <Search size={14} className="text-muted" aria-hidden="true" />
              <input value={cari} onChange={(e) => setCari(e.target.value)} placeholder="Cari nama tabel/kolom" className="w-full bg-transparent text-sm outline-none" />
            </label>
            {subTab === 'katalog' && (
              <>
                <select value={tipe} onChange={(e) => setTipe(e.target.value)} className="rounded-md border border-hairline px-2.5 py-2 text-xs">
                  <option value="">Semua tipe</option>
                  <option value="tabel">Tabel</option>
                  <option value="view">View</option>
                </select>
                <label className="flex items-center gap-2 text-xs text-muted"><input type="checkbox" checked={hanyaBelum} onChange={(e) => setHanyaBelum(e.target.checked)} /> Hanya belum dipetakan</label>
              </>
            )}
            <select value={tujuan} onChange={(e) => setTujuan(e.target.value)} className="max-w-[240px] rounded-md border border-hairline px-2.5 py-2 text-xs">
              <option value="">Kategori tujuan…</option>
              {datar.map((node) => <option key={node.id} value={node.id}>{'· '.repeat(node.depth)}{node.nama}</option>)}
            </select>
            {subTab === 'katalog' && (
              <button type="button" onClick={petakan} disabled={sibuk || !dipilih.size} className="rounded-md bg-primary px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">Petakan terpilih ({dipilih.size})</button>
            )}
          </div>
          {subTab === 'katalog' ? (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-surface-soft text-left text-muted">
                  <tr>
                    <th className="w-8 px-3 py-2"><input type="checkbox" aria-label="Pilih semua di halaman"
                      checked={(katalog?.items || []).length > 0 && (katalog?.items || []).every((i) => dipilih.has(kunciObjek(i)))}
                      onChange={(e) => setDipilih((prev) => {
                        const next = new Set(prev);
                        for (const item of katalog?.items || []) {
                          if (e.target.checked) next.add(kunciObjek(item)); else next.delete(kunciObjek(item));
                        }
                        return next;
                      })} /></th>
                    <th className="px-3 py-2">Objek</th><th className="px-3 py-2">Tipe</th><th className="px-3 py-2">Kategori</th><th className="px-3 py-2 text-right">Kolom</th>
                  </tr>
                </thead>
                <tbody>
                  {(katalog?.items || []).map((item) => (
                    <tr key={kunciObjek(item)} className="border-t border-hairline hover:bg-surface-soft/60">
                      <td className="px-3 py-1.5"><input type="checkbox" aria-label={`Pilih ${item.tabel}`} checked={dipilih.has(kunciObjek(item))} onChange={(e) => setDipilih((prev) => {
                        const next = new Set(prev);
                        if (e.target.checked) next.add(kunciObjek(item)); else next.delete(kunciObjek(item));
                        return next;
                      })} /></td>
                      <td className="px-3 py-1.5 font-mono text-ink">{item.tabel}</td>
                      <td className="px-3 py-1.5 text-muted">{item.tipe}</td>
                      <td className="px-3 py-1.5">
                        {item.kategori_kode?.length
                          ? item.kategori_kode.map((kode) => <span key={kode} className={`${LABEL_BADGE} mr-1 border-primary/30 bg-primary/5 text-primary`}>{kode}</span>)
                          : <span className={`${LABEL_BADGE} border-warning/40 text-warning`}>belum</span>}
                      </td>
                      <td className="px-3 py-1.5 text-right tabular-nums text-muted">{item.jumlah_kolom}</td>
                    </tr>
                  ))}
                  {(katalog?.items || []).length === 0 && <tr><td colSpan={5} className="px-3 py-6 text-center text-muted">Tidak ada objek pada filter ini.</td></tr>}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-surface-soft text-left text-muted"><tr><th className="px-3 py-2">Tipe</th><th className="px-3 py-2">Tabel</th><th className="px-3 py-2">Kolom</th><th className="px-3 py-2">Kategori</th><th className="px-3 py-2" /></tr></thead>
                <tbody>
                  {(terpetakan?.items || []).map((row) => (
                    <tr key={`${row.objek_tipe}|${row.objek_tabel}|${row.objek_kolom || ''}`} className="border-t border-hairline">
                      <td className="px-3 py-1.5 text-muted">{row.objek_tipe}</td>
                      <td className="px-3 py-1.5 font-mono text-ink">{row.objek_tabel}</td>
                      <td className="px-3 py-1.5 font-mono text-muted">{row.objek_kolom || '—'}</td>
                      <td className="px-3 py-1.5"><span className={`${LABEL_BADGE} border-primary/30 bg-primary/5 text-primary`}>{row.kategori_kode}</span></td>
                      <td className="px-3 py-1.5 text-right">
                        <button type="button" disabled={sibuk} onClick={() => lepas([{ tipe: row.objek_tipe, tabel: row.objek_tabel, kolom: row.objek_kolom || null }])} className="text-muted hover:text-error" aria-label={`Lepas ${row.objek_tabel}`}>Lepas</button>
                      </td>
                    </tr>
                  ))}
                  {(terpetakan?.items || []).length === 0 && <tr><td colSpan={5} className="px-3 py-6 text-center text-muted">Belum ada objek terpetakan pada filter ini.</td></tr>}
                </tbody>
              </table>
            </div>
          )}
          <footer className="flex items-center justify-between gap-2 border-t border-hairline px-4 py-2 text-xs text-muted">
            <span>{subTab === 'katalog' ? `${katalog?.total ?? 0} objek · ${katalog?.belum ?? 0} belum` : `${terpetakan?.total ?? 0} baris`}</span>
            <span className="flex items-center gap-2">
              <button type="button" disabled={offset === 0} onClick={() => setOffset((v) => Math.max(0, v - 100))} className="rounded border border-hairline px-2 py-1 disabled:opacity-40">Sebelumnya</button>
              <span>hal. {Math.floor(offset / 100) + 1}/{totalHalaman}</span>
              <button type="button" disabled={subTab === 'katalog' ? offset + 100 >= (katalog?.total ?? 0) : offset + 100 >= (terpetakan?.total ?? 0)} onClick={() => setOffset((v) => v + 100)} className="rounded border border-hairline px-2 py-1 disabled:opacity-40">Berikutnya</button>
            </span>
          </footer>
        </section>
      )}

      {ubah && (
        <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/30 p-4" role="dialog" aria-modal="true">
          <div className="w-full max-w-sm rounded-lg bg-white p-4 shadow-lg">
            <h3 className="text-sm font-semibold text-ink">Ubah nama kategori</h3>
            <input value={ubah.nama} onChange={(e) => setUbah({ ...ubah, nama: e.target.value })} className="mt-3 w-full rounded-md border border-hairline px-2.5 py-2 text-sm" />
            <div className="mt-3 flex justify-end gap-2">
              <button type="button" onClick={() => setUbah(null)} className="rounded-md border border-hairline px-3 py-2 text-xs">Batal</button>
              <button type="button" onClick={simpanUbah} disabled={sibuk} className="rounded-md bg-primary px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">Simpan</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
