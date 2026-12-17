import { AlertTriangle, Loader2 } from 'lucide-react';

import useTerakhir from '../../../hooks/useTerakhir';
import ModalFrame from './ModalFrame';
import TombolTutupModal from './TombolTutupModal';

/**
 * Komponen reusable untuk konfirmasi tindakan.
 *
 * @param {boolean} isOpen
 * @param {function} onClose
 * @param {function} onConfirm
 * @param {string} title
 * @param {string} message
 * @param {string} [cancelText] teks tombol batal (bawaan "Batal")
 * @param {boolean} isLoading
 */
export default function ConfirmationDialog({
  isOpen,
  onClose,
  onCancel,
  onConfirm,
  title,
  message,
  confirmText = 'Hapus',
  cancelText = 'Batal',
  confirmVariant,
  isLoading = false,
}) {
  const handleClose = onClose || onCancel;

  // Teks terakhir ditahan selama animasi keluar: pemanggil mengosongkan
  // pertanyaannya begitu dijawab, dan tanpa ini dialog berkedip menjadi
  // "Konfirmasi" kosong selagi memudar.
  const judul = useTerakhir(title);
  const pesan = useTerakhir(message);
  const teksYa = useTerakhir(confirmText);
  // Varian warna ikut ditahan agar tombol tidak berganti warna saat dialog memudar.
  // Tanpa varian sama sekali tampilannya tetap merah (danger), seperti sebelumnya.
  const varian = useTerakhir(confirmVariant) || 'danger';

  return (
    <ModalFrame
      open={isOpen}
      onClose={handleClose}
      sibuk={isLoading}
      zClass="z-[60]"
      labelId="dialog-konfirmasi-judul"
      panelClassName="relative max-w-sm bg-surface rounded-xl p-6 shadow-xl border border-hairline"
    >
      <TombolTutupModal onClick={handleClose} disabled={isLoading} className="absolute right-2 top-2" />
      <div className="flex items-start gap-3 mb-4 pr-6">
        <AlertTriangle size={18} className="text-error mt-0.5" />
        <div>
          <h3 id="dialog-konfirmasi-judul" className="font-serif text-base text-ink">{judul || 'Konfirmasi'}</h3>
          <p className="text-sm text-muted mt-1">{pesan}</p>
        </div>
      </div>
      <div className="flex justify-end gap-2">
        <button
          type="button"
          onClick={handleClose}
          disabled={isLoading}
          className="px-4 py-2 border border-hairline rounded-md text-sm hover:bg-surface-soft disabled:opacity-50 transition-colors"
        >
          {cancelText}
        </button>
        <button
          type="button"
          onClick={() => onConfirm?.()}
          disabled={isLoading}
          className={`flex items-center gap-2 px-4 py-2 text-on-danger rounded-md text-sm hover:opacity-90 disabled:opacity-60 transition-opacity ${
            varian === 'warning'
              ? 'bg-caution-600'
              : varian === 'primary'
              ? 'bg-primary'
              : 'bg-error'
          }`}
        >
          {isLoading && <Loader2 size={14} className="animate-spin" />}
          {teksYa}
        </button>
      </div>
    </ModalFrame>
  );
}
