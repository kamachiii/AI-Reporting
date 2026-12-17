import ConfirmationDialog from '../common/ConfirmationDialog';

// Konfirmasi di dalam editor KB tenant. Memakai ConfirmationDialog (ModalFrame) seperti semua konfirmasi lain;
// `destructive` memilih warna tombol (merah untuk hapus, utama untuk membuang isian).
export default function TenantKbConfirm({ title, message, confirmLabel = 'Hapus dari rancangan', destructive = true, onConfirm, onClose }) {
  return (
    <ConfirmationDialog
      isOpen
      title={title}
      message={message}
      confirmText={confirmLabel}
      cancelText="Kembali"
      confirmVariant={destructive ? 'danger' : 'primary'}
      onClose={onClose}
      onConfirm={() => { onConfirm?.(); onClose?.(); }}
    />
  );
}
