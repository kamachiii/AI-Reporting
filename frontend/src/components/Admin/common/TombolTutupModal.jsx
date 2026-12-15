import { X } from 'lucide-react';

// Tombol tutup di pojok kanan atas header modal. Letaknya `absolute`, jadi kartu modal
// harus `relative` dan judulnya diberi `pr-8` agar teks tidak menimpa tombol. Untuk header
// berbentuk baris flex, beri `className` sendiri (mis. "shrink-0") agar tidak melayang.
export default function TombolTutupModal({ onClick, disabled = false, label = 'Tutup', className = 'absolute right-3 top-3' }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      title="Tutup"
      className={`${className} inline-flex size-9 items-center justify-center rounded-md text-muted transition-colors hover:bg-surface-soft hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50`}
    >
      <X size={18} aria-hidden="true" />
    </button>
  );
}
