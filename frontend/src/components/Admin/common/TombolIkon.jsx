// Tombol ikon di kolom aksi tabel. Teks bantu lewat `title` dan `aria-label` (diteruskan apa adanya).
// `ukuran`: besar 44 px (bawaan), sedang 44x32 px, kecil 32 px. `nada` menentukan warna diam dan sorotnya.
const UKURAN = {
  besar: 'min-h-11 min-w-11',
  sedang: 'min-h-11 min-w-8',
  kecil: 'h-8 w-8 shrink-0',
};
const NADA = {
  biasa: 'text-muted hover:bg-surface-soft hover:text-ink',
  primer: 'text-muted hover:bg-surface-soft hover:text-primary',
  aksen: 'text-primary hover:bg-primary/5',
  bahaya: 'text-muted hover:bg-error/5 hover:text-error',
  sukses: 'text-success hover:bg-surface-soft',
};

export default function TombolIkon({ nada = 'biasa', ukuran = 'besar', className = '', type = 'button', children, ...sisa }) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center rounded-md transition-colors focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-50 ${UKURAN[ukuran]} ${NADA[nada]} ${className}`}
      {...sisa}
    >
      {children}
    </button>
  );
}
