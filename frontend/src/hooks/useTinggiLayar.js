import { useEffect, useState } from 'react';

// Tinggi jendela yang selalu mutakhir.
//
// Wadah bergulir yang tingginya dihitung dari `window.innerHeight` harus ikut
// berubah saat jendela diubah ukurannya; kalau tidak, wadahnya bisa lebih
// tinggi dari layar dan batasnya berhenti berguna.
export default function useTinggiLayar() {
  const [tinggi, setTinggi] = useState(() => (
    typeof window === 'undefined' ? 800 : window.innerHeight
  ));

  useEffect(() => {
    const ubah = () => setTinggi(window.innerHeight);
    window.addEventListener('resize', ubah);
    return () => window.removeEventListener('resize', ubah);
  }, []);

  return tinggi;
}
