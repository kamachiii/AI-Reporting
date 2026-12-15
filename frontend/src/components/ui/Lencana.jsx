import { kelasLencana } from './gaya';

// Lencana kecil. `nada`: success | warning | error | muted, atau garis (label netral bergaris tipis).
export default function Lencana({ nada = 'muted', className = '', children, ...sisa }) {
  const kelas = kelasLencana(nada);
  return (
    <span className={className ? `${kelas} ${className}` : kelas} {...sisa}>
      {children}
    </span>
  );
}
