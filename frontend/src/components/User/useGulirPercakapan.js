import { useCallback, useEffect, useRef } from 'react';

/**
 * Referensi gulir area percakapan: `mainRef` (wadah gulir), `bottomRef` (penanda dasar), dan
 * `isAtBottomRef` (true bila pengguna masih dalam 100 px dari dasar). `handleScroll` dipasang di `onScroll`.
 */
export default function useGulirPercakapan() {
  const bottomRef = useRef(null);
  const mainRef = useRef(null);
  const isAtBottomRef = useRef(true);
  const handleScroll = useCallback(() => {
    if (!mainRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = mainRef.current;
    isAtBottomRef.current = scrollHeight - scrollTop - clientHeight < 100;
  }, []);
  return { bottomRef, mainRef, isAtBottomRef, handleScroll };
}

/** Menggulir ke dasar tiap `messages` berubah, hanya bila pengguna sedang di dasar. Dipanggil sesudah state pesan ada. */
export function useGulirKePesanBaru({ bottomRef, isAtBottomRef }, messages) {
  useEffect(() => {
    if (messages.length > 0 && isAtBottomRef.current) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [messages, bottomRef, isAtBottomRef]);
}
