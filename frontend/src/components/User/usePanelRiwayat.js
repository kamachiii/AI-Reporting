import { useEffect, useState } from 'react';

const LAYAR_KECIL = '(max-width: 767px)';

/**
 * Buka/tutup panel riwayat. Layar sempit (`compact`) memulai dengan panel tertutup dan mengikuti perubahan
 * lebar layar; Ctrl/Cmd+B membuka atau menutup panel.
 */
export default function usePanelRiwayat() {
  const [compact, setCompact] = useState(() => window.matchMedia(LAYAR_KECIL).matches);
  const [sidebarOpen, setSidebarOpen] = useState(() => !window.matchMedia(LAYAR_KECIL).matches);
  useEffect(() => {
    const media = window.matchMedia(LAYAR_KECIL);
    const change = () => { setCompact(media.matches); setSidebarOpen(!media.matches); };
    media.addEventListener('change', change);
    return () => media.removeEventListener('change', change);
  }, []);
  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        setSidebarOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);
  return { compact, sidebarOpen, setSidebarOpen };
}
