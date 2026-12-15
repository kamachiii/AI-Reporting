import { useCallback, useEffect, useState } from 'react';
import { Building2, Pencil, Plus, Trash2 } from 'lucide-react';
import TombolTutupModal from '../common/TombolTutupModal';
import { notify } from '../../../utils/notification';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import ModalFrame from '../common/ModalFrame';
import PemilihData from '../common/PemilihData';
import { tombolUtamaKecil } from '../../../utils/adminUi';
import { KerangkaPanelDaftar } from '../common/KerangkaAdmin';
import useGlosariumPerusahaan from './useGlosariumPerusahaan';

/**
 * Glosarium tingkat perusahaan: satu definisi untuk semua cabangnya.
 *
 * Lapisan ini berada di antara KB global dan KB cabang. Istilah yang sama di
 * KB cabang tetap menang, jadi admin bisa menulis definisi umum di sini tanpa
 * menutup kemungkinan satu cabang punya arti berbeda.
 */
export default function GlosariumPerusahaan({ onStateChange }) {
  const { tanya, dialog } = useKonfirmasi();
  const { muatPerusahaan, muatGlosarium, simpanGlosarium } = useGlosariumPerusahaan();
  const [perusahaan, setPerusahaan] = useState([]);
  const [company, setCompany] = useState('');
  const [tersimpan, setTersimpan] = useState([]);
  const [draf, setDraf] = useState([]);
  const [memuatDaftar, setMemuatDaftar] = useState(true);
  const [dimuatUntuk, setDimuatUntuk] = useState(null);
  const [sibuk, setSibuk] = useState(false);
  const [form, setForm] = useState(null); // {mode:'tambah'|'ubah', indeks, istilah, arti}

  const kotor = JSON.stringify(draf) !== JSON.stringify(tersimpan);
  const namaPerusahaan = perusahaan.find((p) => p.code === company)?.name || company || 'perusahaan ini';
  const memuat = memuatDaftar || (Boolean(company) && dimuatUntuk !== company);
  const lapor = useCallback((keadaan) => onStateChange?.(keadaan),
                            [onStateChange]);

  useEffect(() => {
    lapor({ dirty: kotor, busy: sibuk, editing: Boolean(form) });
  }, [kotor, sibuk, form, lapor]);

  useEffect(() => {
    let batal = false;
    muatPerusahaan()
      .then((data) => {
        if (batal) return;
        const daftar = Array.isArray(data) ? data : (data?.items || []);
        setPerusahaan(daftar);
        if (daftar.length) setCompany(daftar[0].code);
      })
      .catch(() => { if (!batal) notify.error('Gagal memuat daftar perusahaan'); })
      .finally(() => { if (!batal) setMemuatDaftar(false); });
    return () => { batal = true; };
  }, [muatPerusahaan]);

  useEffect(() => {
    if (!company) return undefined;
    let batal = false;
    muatGlosarium(company)
      .then((data) => {
        if (batal) return;
        const items = data?.items || [];
        setTersimpan(items);
        setDraf(items);
        setDimuatUntuk(company);
      })
      .catch(() => { if (!batal) notify.error('Gagal memuat glosarium perusahaan'); });
    return () => { batal = true; };
  }, [company, muatGlosarium]);

  const bukaTambah = () => setForm({ mode: 'tambah', indeks: -1, istilah: '', arti: '' });
  const bukaUbah = (indeks) => setForm({
    mode: 'ubah', indeks,
    istilah: draf[indeks].istilah, arti: draf[indeks].arti,
  });

  const simpanForm = () => {
    const istilah = (form.istilah || '').trim();
    const arti = (form.arti || '').trim();
    if (!istilah || !arti) {
      notify.error('Istilah dan arti wajib diisi');
      return;
    }
    const bentrok = draf.findIndex((e, i) => i !== form.indeks
      && e.istilah.toLowerCase() === istilah.toLowerCase());
    if (bentrok >= 0) {
      notify.error(`Istilah "${istilah}" sudah ada di baris ${bentrok + 1}`);
      return;
    }
    const berikut = [...draf];
    if (form.mode === 'tambah') berikut.push({ istilah, arti });
    else berikut[form.indeks] = { istilah, arti };
    setDraf(berikut);
    setForm(null);
  };

  const mintaHapus = async (indeks) => {
    const setuju = await tanya({
      judul: 'Hapus istilah glosarium',
      pesan: `Istilah "${draf[indeks].istilah}" akan dihapus dari glosarium perusahaan ini.`,
      teksYa: 'Hapus istilah',
    });
    if (!setuju) return;
    setDraf(draf.filter((_, i) => i !== indeks));
  };

  const simpan = async () => {
    setSibuk(true);
    try {
      const hasil = await simpanGlosarium(company, draf);
      const items = hasil?.items || draf;
      setTersimpan(items);
      setDraf(items);
      notify.success(`Glosarium perusahaan tersimpan (${items.length} istilah)`);
    } catch (error) {
      const pesan = error?.response?.data?.detail?.errors?.[0]
        || error?.response?.data?.detail
        || 'Gagal menyimpan glosarium perusahaan';
      notify.error(typeof pesan === 'string' ? pesan : 'Gagal menyimpan glosarium perusahaan');
    } finally {
      setSibuk(false);
    }
  };

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 className="font-serif text-lg text-ink flex items-center gap-2">
            <Building2 size={16} aria-hidden="true" />
            Glosarium Perusahaan
          </h3>
          <p className="mt-1 text-xs text-muted">
            Berlaku untuk semua cabang perusahaan ini. Definisi yang ditulis di KB cabang
            tetap menang bila istilahnya sama.
          </p>
        </div>
        <div className="text-xs text-muted">
          <span className="mb-1 block">Perusahaan</span>
          <PemilihData
            label="Perusahaan"
            judul="Pilih perusahaan"
            ikon={Building2}
            nilai={company}
            pilihan={perusahaan.map((p) => ({ value: p.code, label: p.name || p.code, hint: p.code }))}
            onPilih={setCompany}
            cariPlaceholder="Cari nama atau kode perusahaan"
            disabled={memuat || sibuk || kotor || Boolean(form)}
            title={kotor ? 'Simpan atau batalkan perubahan sebelum berpindah perusahaan' : undefined}
            kelasTombol="min-w-[220px]"
          />
          {kotor && (
            <span className="mt-1 block text-[11px] text-muted">
              Simpan dulu sebelum berpindah perusahaan.
            </span>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-hairline bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline px-4 py-3">
          <p className="text-xs text-muted">
            {kotor
              ? 'Ada perubahan yang belum disimpan.'
              : `${tersimpan.length} istilah tersimpan untuk ${namaPerusahaan}.`}
          </p>
          <button
            type="button"
            onClick={bukaTambah}
            disabled={!company || memuat || sibuk}
            className={`${tombolUtamaKecil}`}
          >
            <Plus size={14} aria-hidden="true" /> Tambah istilah
          </button>
        </div>

        {memuat ? (
          <KerangkaPanelDaftar label="Memuat glosarium…" baris={4} />
        ) : draf.length === 0 ? (
          <p className="px-4 py-6 text-sm text-muted">
            Belum ada istilah tingkat perusahaan. Istilah yang ditulis di sini terbaca oleh
            semua cabang, jadi tidak perlu menyalinnya ke tiap KB cabang.
          </p>
        ) : (
          <ul className="divide-y divide-hairline">
            {draf.map((entri, indeks) => (
              <li key={`${entri.istilah}-${indeks}`} className="flex items-start gap-3 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-ink">{entri.istilah}</p>
                  <p className="mt-0.5 text-xs text-muted">{entri.arti}</p>
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <button
                    type="button"
                    onClick={() => bukaUbah(indeks)}
                    aria-label={`Ubah istilah ${entri.istilah}`}
                    className="rounded-md border border-hairline p-1.5 text-muted hover:text-ink"
                  >
                    <Pencil size={13} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    onClick={() => mintaHapus(indeks)}
                    aria-label={`Hapus istilah ${entri.istilah}`}
                    className="rounded-md border border-hairline p-1.5 text-muted hover:text-error"
                  >
                    <Trash2 size={13} aria-hidden="true" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline px-4 py-3">
          <p className="text-[11px] text-muted">
            Urutan menang: global &lt; perusahaan &lt; cabang.
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setDraf(tersimpan)}
              disabled={!kotor || sibuk}
              className="rounded-md border border-hairline px-3 py-1.5 text-xs font-medium text-ink disabled:opacity-50"
            >
              Batalkan perubahan
            </button>
            <button
              type="button"
              onClick={simpan}
              disabled={!kotor || sibuk}
              className={`${tombolUtamaKecil}`}
            >
              {sibuk ? 'Menyimpan…' : 'Simpan glosarium'}
            </button>
          </div>
        </div>
      </div>

      <ModalFrame
        open={Boolean(form)}
        onClose={() => setForm(null)}
        sibuk={sibuk}
        labelId="judul-istilah-perusahaan"
        panelClassName="max-w-lg"
      >
        {form && (
          <div className="relative w-full rounded-lg bg-surface p-4 shadow-lg">
            <TombolTutupModal onClick={() => setForm(null)} disabled={sibuk} className="absolute right-2 top-2" />
            <h3 id="judul-istilah-perusahaan" className="pr-8 text-sm font-semibold text-ink">
              {form.mode === 'tambah' ? 'Tambah istilah perusahaan' : 'Ubah istilah perusahaan'}
            </h3>
            <p className="mt-1 text-xs text-muted">
              Ditulis sekali untuk {company || 'perusahaan ini'} dan terbaca semua cabangnya.
            </p>
            <label className="mt-3 block text-xs font-medium text-ink">
              Istilah
              <input
                value={form.istilah}
                onChange={(event) => setForm({ ...form, istilah: event.target.value })}
                maxLength={120}
                className="mt-1 w-full rounded-md border border-hairline px-2 py-1.5 text-sm"
                placeholder="mis. piutang bengkel"
              />
            </label>
            <label className="mt-2 block text-xs font-medium text-ink">
              Arti
              <textarea
                value={form.arti}
                onChange={(event) => setForm({ ...form, arti: event.target.value })}
                rows={3}
                className="mt-1 w-full rounded-md border border-hairline px-2 py-1.5 text-sm"
                placeholder="mis. tagihan servis yang belum dibayar pelanggan"
              />
            </label>
            <div className="mt-3 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setForm(null)}
                className="rounded-md border border-hairline px-3 py-1.5 text-xs font-medium text-ink"
              >
                Batal
              </button>
              <button
                type="button"
                onClick={simpanForm}
                className={`${tombolUtamaKecil}`}
              >
                {form.mode === 'tambah' ? 'Tambahkan' : 'Simpan perubahan'}
              </button>
            </div>
          </div>
        )}
      </ModalFrame>

      {dialog}
    </section>
  );
}
