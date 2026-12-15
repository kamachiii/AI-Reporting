import { useEffect, useRef } from 'react';

// Ref yang bernilai false setelah komponen dilepas: aksi async memeriksanya sebelum mengubah state.
export default function useMasihHidup() {
  const hidup = useRef(true);
  useEffect(() => {
    hidup.current = true;
    return () => { hidup.current = false; };
  }, []);
  return hidup;
}
