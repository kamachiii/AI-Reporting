import { LABEL, kelasInput } from './gaya';

// Kolom isian bergaya admin. `penuh` (bawaan) = lebar penuh dengan jarak atas; false untuk isian sebaris.
// `mono` = huruf mono kecil (SQL, kode). Atribut lain diteruskan apa adanya.
function tambah(kelas, className) {
  return className ? `${kelas} ${className}` : kelas;
}

export function Label({ className = '', children, ...sisa }) {
  return <label className={tambah(LABEL, className)} {...sisa}>{children}</label>;
}

export function Input({ mono = false, penuh = true, className = '', ...sisa }) {
  return <input className={tambah(kelasInput({ mono, penuh }), className)} {...sisa} />;
}

export function Select({ mono = false, penuh = true, className = '', children, ...sisa }) {
  return <select className={tambah(kelasInput({ mono, penuh }), className)} {...sisa}>{children}</select>;
}

export function Textarea({ mono = false, penuh = true, className = '', ...sisa }) {
  return <textarea className={tambah(kelasInput({ mono, penuh }), className)} {...sisa} />;
}
