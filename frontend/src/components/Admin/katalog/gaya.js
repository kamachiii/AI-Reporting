// Kelas Tailwind bersama untuk tab Katalog Data, memakai token tema yang sudah ada.
export const INPUT_DASAR = 'rounded-md border border-hairline bg-surface px-2.5 py-2 text-sm text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:bg-surface-soft disabled:text-muted';
export const INPUT = `mt-1 w-full ${INPUT_DASAR}`;
export const INPUT_MONO = `${INPUT} font-mono text-xs`;
export const INPUT_MONO_DASAR = `${INPUT_DASAR} font-mono text-xs`;
export const LABEL = 'block text-[11px] font-medium text-muted';
export const TOMBOL = 'inline-flex items-center gap-1.5 rounded-md border border-hairline bg-surface px-3 py-2 text-xs font-medium text-ink hover:bg-surface-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-40';
export const TOMBOL_UTAMA = 'inline-flex items-center gap-1.5 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-50';
export const TOMBOL_IKON = 'rounded p-1.5 text-muted hover:bg-surface-soft hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:cursor-not-allowed disabled:opacity-30';
export const BADGE = 'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium';

export function badgeStatus(status) {
  return status === 'disahkan'
    ? `${BADGE} border-success/30 bg-success/5 text-success`
    : `${BADGE} border-warning/40 bg-warning/5 text-warning`;
}
