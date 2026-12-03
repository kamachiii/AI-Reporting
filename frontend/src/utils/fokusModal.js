// Fokus dialog modal (review 3.11, CR-M19): fokus masuk ke dialog saat dibuka, Tab dan Shift+Tab berputar di
// dalamnya, dan fokus kembali ke pemicu saat dialog ditutup. Logika murni di sini supaya bisa diuji tanpa DOM
// sungguhan; ModalFrame yang memasangnya.

export const PEMILIH_FOKUS = [
  'a[href]', 'area[href]', 'button:not([disabled])', 'input:not([disabled]):not([type="hidden"])',
  'select:not([disabled])', 'textarea:not([disabled])', 'iframe', 'summary',
  '[contenteditable="true"]', '[tabindex]:not([tabindex="-1"])',
].join(',');

function terlihat(el) {
  if (el.hidden || el.getAttribute?.('aria-hidden') === 'true') return false;
  // getClientRects kosong = display:none atau tidak terpasang. Lingkungan tanpa tata letak dianggap terlihat.
  return typeof el.getClientRects !== 'function' || el.getClientRects().length > 0;
}

export function elemenFokus(panel) {
  if (!panel?.querySelectorAll) return [];
  return Array.from(panel.querySelectorAll(PEMILIH_FOKUS)).filter((el) => el.tabIndex >= 0 && terlihat(el));
}

// Fokus awal: elemen bertanda data-autofocus/autofocus, lalu elemen fokus pertama, lalu panel itu sendiri.
export function fokusAwal(panel) {
  const daftar = elemenFokus(panel);
  return daftar.find((el) => el.hasAttribute?.('data-autofocus') || el.hasAttribute?.('autofocus'))
    || daftar[0] || panel || null;
}

// Tujuan Tab. null berarti biarkan browser memindahkan fokus (masih di tengah daftar).
export function tujuanTab(daftar, aktif, mundur) {
  if (!daftar.length) return 'panel';
  const pertama = daftar[0];
  const terakhir = daftar[daftar.length - 1];
  const indeks = daftar.indexOf(aktif);
  if (indeks === -1) return mundur ? terakhir : pertama;
  if (mundur && aktif === pertama) return terakhir;
  if (!mundur && aktif === terakhir) return pertama;
  return null;
}

// Fokus dikembalikan ke pemicu hanya bila pemicu masih terpasang dan fokus sekarang tidak berada di elemen
// lain di luar dialog (misalnya pengguna sudah mengeklik tempat lain, atau dialog lain mengambil fokus).
export function bolehKembalikanFokus(pemicu, aktif, panel, body) {
  if (!pemicu || typeof pemicu.focus !== 'function') return false;
  if (pemicu.isConnected === false) return false;
  return !aktif || aktif === body || Boolean(panel?.contains?.(aktif));
}
