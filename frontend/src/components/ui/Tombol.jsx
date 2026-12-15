import { kelasTombol } from './gaya';

// Tombol teks bergaya admin. Tidak menetapkan `type`: seperti <button> biasa, di dalam <form> bawaannya submit,
// jadi beri type="button" untuk aksi yang bukan simpan. `className` ditambahkan di belakang kelas bawaan.
export default function Tombol({ variasi = 'sekunder', ukuran = 'sedang', className = '', children, ...sisa }) {
  const kelas = kelasTombol(variasi, ukuran);
  return (
    <button className={className ? `${kelas} ${className}` : kelas} {...sisa}>
      {children}
    </button>
  );
}
