import { X } from 'lucide-react';
import ModalFrame from '../common/ModalFrame';
import FormKasusUji from '../FormKasusUji';
import { FOKUS } from './umum';

// Form tambah/ubah kasus di dalam dialog: daftar di belakangnya tidak bergeser dan formnya
// tidak menyisip di tengah halaman. Menutup dialog yang sudah terisi dikonfirmasi oleh pemanggil.
export default function ModalKasus({ kode, kasus, open, onMintaTutup, onTersimpan, onKotorBerubah }) {
  return (
    <ModalFrame open={open} onClose={onMintaTutup} labelId="judul-kasus" panelClassName="max-w-3xl" tutupDiLatar={false}>
      <div className="relative mx-auto max-h-[90vh] max-w-3xl overflow-y-auto rounded-xl border border-hairline bg-surface p-6 shadow-xl">
        <button
          type="button" onClick={onMintaTutup} aria-label="Tutup" title="Tutup"
          className={`absolute right-2 top-2 rounded p-2.5 text-muted transition-colors hover:text-ink ${FOKUS}`}
        >
          <X size={20} aria-hidden="true" />
        </button>
        <h3 id="judul-kasus" className="font-serif text-xl text-ink">
          {kasus ? `Ubah pertanyaan uji #${kasus.id}` : 'Tambah pertanyaan uji'}
        </h3>
        <div className="mt-5">
          <FormKasusUji
            kode={kode} kasus={kasus} tanpaBingkai
            onKotorBerubah={onKotorBerubah} onBatal={onMintaTutup} onTersimpan={onTersimpan}
          />
        </div>
      </div>
    </ModalFrame>
  );
}
