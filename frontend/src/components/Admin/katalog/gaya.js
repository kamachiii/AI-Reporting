// Kelas Tailwind bersama untuk tab Katalog Data, memakai token tema yang sudah ada.
import { tombolSekunderKecil, tombolUtamaKecil } from '../../../utils/adminUi';

export const INPUT_DASAR = 'rounded-md border border-hairline bg-surface px-2.5 py-2 text-sm text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:bg-surface-soft disabled:text-muted';
export const INPUT = `mt-1 w-full ${INPUT_DASAR}`;
export const INPUT_MONO = `${INPUT} font-mono text-xs`;
export const INPUT_MONO_DASAR = `${INPUT_DASAR} font-mono text-xs`;
export const LABEL = 'block text-[11px] font-medium text-muted';
export const TOMBOL = tombolSekunderKecil;
export const TOMBOL_UTAMA = tombolUtamaKecil;
export const TOMBOL_IKON = 'rounded p-1.5 text-muted hover:bg-surface-soft hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-30';
export const BADGE = 'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium';

// Warna lencana menurut nada dari backend (kesiapan, uji silang, usulan).
export const NADA = {
  success: 'border-success/30 bg-success/5 text-success',
  warning: 'border-warning/40 bg-warning/5 text-warning',
  error: 'border-error/30 bg-error/5 text-error',
  muted: 'border-hairline bg-surface-soft text-muted',
};

export function badgeStatus(status) {
  return status === 'disahkan'
    ? `${BADGE} border-success/30 bg-success/5 text-success`
    : `${BADGE} border-warning/40 bg-warning/5 text-warning`;
}
