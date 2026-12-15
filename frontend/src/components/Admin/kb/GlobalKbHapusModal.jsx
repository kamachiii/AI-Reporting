import { Trash2 } from 'lucide-react';
import ModalFrame from '../common/ModalFrame';
import TombolTutupModal from '../common/TombolTutupModal';

// Dialog konfirmasi hapus item Global KB.
// Props: id (id item yang akan dihapus; nilai kosong menutup dialog); idJudul (id terakhir yang tidak kosong, ditahan
// untuk judul selama dialog memudar); onClose(); onHapus(id) menjalankan penghapusan.
export default function GlobalKbHapusModal({ id, idJudul, onClose, onHapus }) {
  return (
    <ModalFrame
      open={Boolean(id)}
      onClose={onClose}
      labelId="kb-hapus-judul"
      zClass="z-[70]"
      panelClassName="max-w-sm"
    >
      <div className="relative w-full space-y-3 rounded-xl border border-hairline bg-surface p-5 text-xs shadow-xl">
        <TombolTutupModal onClick={onClose} className="absolute right-2 top-2" />
        <div className="flex items-center gap-2.5 pr-8 text-danger-600 font-semibold text-sm">
          <Trash2 size={18} />
          {/* id terakhir ditahan: id dikosongkan begitu dialog
              ditutup, dan tanpa ini judulnya berubah jadi "Hapus Item #?" */}
          <span id="kb-hapus-judul">Hapus Item #{idJudul}?</span>
        </div>
        <p className="text-muted leading-relaxed">
          Item ini akan dihapus permanen dari Global Knowledge Base. Aksi ini tidak dapat dibatalkan.
        </p>
        <div className="flex items-center justify-end gap-2 pt-2">
          <button
            onClick={onClose}
            className="px-3 py-1.5 border border-hairline rounded-md text-muted hover:text-ink font-medium cursor-pointer"
          >
            Batal
          </button>
          <button
            onClick={() => onHapus(id)}
            className="px-3 py-1.5 bg-danger-600 text-on-danger rounded-md hover:bg-danger-700 font-medium cursor-pointer"
          >
            Ya, Hapus
          </button>
        </div>
      </div>
    </ModalFrame>
  );
}
