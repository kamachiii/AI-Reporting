import { kelasPil } from './gaya';

// Pil filter (periode, status). `aktif` hanya mengatur gaya; beri aria-pressed/role sendiri bila perlu.
export default function Pil({ aktif = false, className = '', children, ...sisa }) {
  const kelas = kelasPil(aktif);
  return (
    <button type="button" className={className ? `${kelas} ${className}` : kelas} {...sisa}>
      {children}
    </button>
  );
}
