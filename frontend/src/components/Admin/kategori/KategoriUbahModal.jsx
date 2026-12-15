// Bagian tab Kategori (dipindah apa adanya dari KategoriTab.jsx, review 4.4).
import ModalFrame from '../common/ModalFrame';
import TombolTutupModal from '../common/TombolTutupModal';

export default function KategoriUbahModal({ ubah, setUbah, sibuk, simpanUbah }) {
  return (
      <ModalFrame
        open={Boolean(ubah)}
        onClose={() => setUbah(null)}
        sibuk={sibuk}
        labelId="judul-ubah-kategori"
        panelClassName="max-w-sm"
      >
        <div className="relative w-full rounded-lg bg-surface p-4 shadow-lg">
          <TombolTutupModal onClick={() => setUbah(null)} disabled={sibuk} className="absolute right-2 top-2" />
          <h3 id="judul-ubah-kategori" className="pr-8 text-sm font-semibold text-ink">Ubah nama kategori</h3>
          <label className="mt-3 block text-[11px] text-muted">Nama tampilan
            <input autoFocus value={ubah?.nama || ''} onChange={(e) => setUbah({ ...ubah, nama: e.target.value })} onKeyDown={(e) => { if (e.key === 'Enter') simpanUbah(); }} className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 text-sm" />
          </label>
          <p className="mt-1 text-[11px] text-muted">Kode jalur tidak berubah agar izin yang sudah ada tetap valid.</p>
          <div className="mt-3 flex justify-end gap-2">
            <button type="button" onClick={() => setUbah(null)} className="rounded-md border border-hairline px-3 py-2 text-xs">Batal</button>
            <button type="button" onClick={simpanUbah} disabled={sibuk || !ubah?.nama.trim()} className="rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary disabled:opacity-50">Simpan</button>
          </div>
        </div>
      </ModalFrame>
  );
}
