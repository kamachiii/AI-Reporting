// Satu baris pohon kategori di editor hak role (dipindah apa adanya dari RolePerusahaanTab.jsx).
// `buatRenderSimpul` mengembalikan fungsi `(node) => JSX` yang dipakai RolePerusahaanHakPanel lewat
// `tampilKategori.map(...)`. Parameter: ditolak/lipat (Set id), branch, jumlahTurunan/statusNode/jumlahTerpilih(node),
// toggleLipat/toggleNode/toggleTolak(node).
import { Ban, ChevronDown, ChevronRight } from 'lucide-react';

import { formatAngka } from '../../../utils/kategoriIzin';

export default function buatRenderSimpul({
  ditolak, lipat, branch, jumlahTurunan, statusNode, jumlahTerpilih, toggleLipat, toggleNode, toggleTolak,
}) {
  return (node) => {
    const turunan = jumlahTurunan(node);
    const punyaAnak = (node.children || []).length > 0;
    const status = statusNode(node);
    const terbuka = !lipat.has(node.id);
    return (
      <div key={node.id}>
        <div className={`flex items-center gap-2 py-1 text-sm ${ditolak.has(node.id) ? 'rounded bg-error/5' : ''}`} style={{ paddingLeft: node.depth * 18 }}>
          <button
            type="button"
            onClick={() => toggleLipat(node)}
            disabled={!punyaAnak}
            aria-label={punyaAnak ? (terbuka ? 'Tutup sub-kategori' : 'Buka sub-kategori') : 'Tanpa sub-kategori'}
            aria-expanded={punyaAnak ? terbuka : undefined}
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded text-muted disabled:opacity-25 hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40"
          >
            {punyaAnak ? (terbuka ? <ChevronDown size={13} /> : <ChevronRight size={13} />) : <span className="h-1 w-1 rounded-full bg-hairline" />}
          </button>
          <label className="flex min-h-7 min-w-0 flex-1 cursor-pointer flex-wrap items-center gap-x-2 gap-y-0.5">
            <input
              type="checkbox"
              className="h-4 w-4 shrink-0 cursor-pointer accent-primary"
              checked={status === 'penuh'}
              ref={(el) => { if (el) el.indeterminate = status === 'sebagian'; }}
              onChange={() => toggleNode(node)}
              aria-label={`${node.nama}${status === 'sebagian' ? ' (sebagian)' : ''}`}
            />
            <span className={status === 'sebagian' ? 'text-ink/70' : 'text-ink'}>{node.nama}</span>
            <span className="font-mono text-[11px] text-muted">{node.kode}</span>
            {ditolak.has(node.id) && (
              <span className="rounded-full border border-error/40 bg-error/5 px-2 py-0.5 text-[11px] font-medium text-error">dicabut</span>
            )}
            {turunan > 0 && (
              <span className="ml-auto shrink-0 whitespace-nowrap text-[11px] text-muted" title={`${turunan} sub-kategori ikut bila induk dicentang`}>
                {status === 'sebagian'
                  ? `${formatAngka(jumlahTerpilih(node))} dari ${formatAngka(turunan + 1)}`
                  : `+${formatAngka(turunan)} sub`}
              </span>
            )}
          </label>
          {branch && (
            <button
              type="button"
              onClick={() => toggleTolak(node)}
              aria-pressed={ditolak.has(node.id)}
              aria-label={`${ditolak.has(node.id) ? 'Batalkan pencabutan' : 'Cabut'} ${node.nama} di cabang ${branch}`}
              title={ditolak.has(node.id)
                ? 'Batalkan pencabutan kategori ini di cabang terpilih'
                : 'Cabut kategori ini (dan turunannya) di cabang terpilih'}
              className={`shrink-0 rounded p-1 ${ditolak.has(node.id) ? 'text-error hover:bg-error/10' : 'text-muted hover:bg-surface-soft hover:text-error'}`}
            >
              <Ban size={13} />
            </button>
          )}
        </div>
        {!terbuka && punyaAnak && (ditolak.has(node.id) || status !== 'kosong') && (
          <p className="pb-1 text-[11px] italic text-muted" style={{ paddingLeft: node.depth * 18 + 44 }}>
            {ditolak.has(node.id)
              ? 'Dicabut di cabang ini beserta turunannya.'
              : status === 'penuh' ? 'Seluruh sub-kategori diberikan.' : 'Sebagian sub-kategori dipilih.'}
          </p>
        )}
      </div>
    );
  };
}
