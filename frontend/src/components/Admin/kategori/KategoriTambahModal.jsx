// Bagian tab Kategori (dipindah apa adanya dari KategoriTab.jsx, review 4.4).
import { Plus } from 'lucide-react';
import { usulkanKode } from '../../../utils/kategoriIzin';
import ModalFrame from '../common/ModalFrame';
import PemilihData from '../common/PemilihData';
import TombolTutupModal from '../common/TombolTutupModal';
import Tombol from '../../ui/Tombol';
import { kelasFooterForm } from '../../ui/gaya';

export default function KategoriTambahModal({ tambahTerbuka, tutupTambah, sibuk, tambahKategori, baru, setBaru, datar }) {
  return (
      <ModalFrame
        open={tambahTerbuka}
        onClose={tutupTambah}
        sibuk={sibuk}
        labelId="judul-tambah-kategori"
        panelClassName="max-w-md max-h-[calc(100vh-2rem)] overflow-y-auto"
      >
        {tambahTerbuka && (
          <form onSubmit={tambahKategori} className="relative w-full space-y-3 rounded-lg bg-surface p-5 shadow-lg">
            <TombolTutupModal onClick={tutupTambah} disabled={sibuk} />
            <div className="pr-8">
              <h3 id="judul-tambah-kategori" className="text-sm font-semibold text-ink">Tambah kategori</h3>
              <p className="mt-1 text-xs leading-relaxed text-muted">
                Kategori baru langsung muncul di pohon. Kode jalur dipakai untuk izin,
                jadi biarkan kosong bila tidak yakin.
              </p>
            </div>
            <label className="block text-[11px] text-muted">Nama tampilan
              <input
                autoFocus
                value={baru.nama}
                onChange={(e) => setBaru({ ...baru, nama: e.target.value })}
                placeholder="mis. SPK & Pesanan Unit"
                className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 text-sm"
              />
            </label>
            <label className="block text-[11px] text-muted">Kode jalur (opsional)
              <input
                value={baru.kode}
                onChange={(e) => setBaru({ ...baru, kode: e.target.value })}
                placeholder="unit/spk-unit"
                className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 font-mono text-xs"
              />
            </label>
            <p className="font-mono text-[11px] text-muted">Kode tersimpan: {baru.kode.trim() || usulkanKode(baru.nama)}</p>
            <div className="text-[11px] text-muted">
              <span className="mb-1 block">Induk</span>
              <PemilihData
                label="Induk"
                judul="Pilih kategori induk"
                nilai={baru.parent || '__akar__'}
                cadangan="(akar)"
                pilihan={[
                  { value: '__akar__', label: '(akar)', keterangan: 'kategori tingkat teratas' },
                  ...datar.map((node) => ({
                    value: String(node.id),
                    label: `${'· '.repeat(node.depth)}${node.nama}`,
                    hint: node.kode,
                  })),
                ]}
                onPilih={(nilai) => setBaru((sebelum) => ({ ...sebelum, parent: nilai === '__akar__' ? '' : nilai }))}
                cariPlaceholder="Cari nama atau kode kategori"
                kelasTombol="w-full"
              />
            </div>
            <div className={kelasFooterForm}>
              <Tombol type="button" onClick={tutupTambah} variasi="sekunder" ukuran="kecil">Batal</Tombol>
              <button
                type="submit"
                disabled={sibuk || !baru.nama.trim()}
                className={`inline-flex items-center justify-center gap-2 rounded-md px-3 py-2 text-xs font-semibold ${sibuk || !baru.nama.trim() ? 'cursor-not-allowed border border-hairline bg-surface-soft text-muted' : 'bg-primary text-on-primary hover:bg-primary/90'}`}
              >
                <Plus size={13} aria-hidden="true" /> Tambah
              </button>
            </div>
          </form>
        )}
      </ModalFrame>
  );
}
