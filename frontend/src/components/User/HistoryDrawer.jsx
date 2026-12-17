import { useState } from 'react';
import ModalFrame from '../Admin/common/ModalFrame';

// Pada layar sempit riwayat percakapan tampil sebagai laci kiri (ModalFrame); pada layar lebar isinya tampil langsung.
export default function HistoryDrawer({ compact, onClose, children }) {
  const [menutup, setMenutup] = useState(false);
  // ModalFrame memudar 180 ms; laci baru dilepas pemanggil sesudahnya supaya animasi keluarnya terlihat.
  const tutup = () => {
    if (menutup) return;
    setMenutup(true);
    window.setTimeout(onClose, 180);
  };
  if (!compact) return children;
  return (
    <ModalFrame
      open={!menutup}
      onClose={tutup}
      posisi="kiri"
      latar={35}
      label="Riwayat percakapan"
      panelClassName="w-72 overflow-hidden bg-canvas text-ink"
    >
      {children}
    </ModalFrame>
  );
}
