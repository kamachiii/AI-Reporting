import { DaftarTemuan } from './BlokTemuan';

/** Catatan proaktif di bawah jawaban satu tabel bila statistik menemukan penyimpangan kuat. */
export default function CatatanData({ temuan }) {
  if (!Array.isArray(temuan) || temuan.length === 0) return null;
  return (
    <aside aria-label="Catatan data" className="mt-3 rounded-xl border border-hairline border-l-4 border-l-primary bg-surface p-4">
      <p className="mb-2 font-serif text-base text-ink">Yang menonjol pada data ini</p>
      <DaftarTemuan items={temuan} />
      <p className="mt-3 text-xs text-muted">Dihitung otomatis dari baris hasil. Menunjukkan penyimpangan, belum menjelaskan sebabnya.</p>
    </aside>
  );
}
