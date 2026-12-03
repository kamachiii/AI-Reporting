// Bagian tab Kategori (dipindah apa adanya dari KategoriTab.jsx, review 4.4).
import { Download, X } from 'lucide-react';
import { formatAngka } from '../../../utils/kategoriIzin';
import PemilihData from '../common/PemilihData';

export default function KategoriPratinjauAktivasi({ sumberAktivasi, cabangPratinjau, sibuk, pratinjau, gantiCabangPratinjau, setPratinjau, setSumberAktivasi, setSetujuAktivasi, setCabangPratinjau, setBukaSemuaPratinjau, bukaSemuaPratinjau, unduhPratinjau, setujuAktivasi, ubahMode }) {
  return (
        <section className="rounded-lg border border-warning/40 bg-warning/5 p-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-ink">Pratinjau aktivasi · {sumberAktivasi.name}</h3>
              <p className="text-xs text-muted">Aktivasi berlaku langsung untuk semua kueri. Tanpa pemberian kategori, role kehilangan akses data (fail-closed).</p>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted">
                <span>Cabang</span>
                <PemilihData
                  label="Cabang untuk pratinjau"
                  judul="Pilih cabang untuk pratinjau"
                  nilai={cabangPratinjau}
                  cadangan="Semua cabang (tingkat perusahaan)"
                  disabled={sibuk}
                  pilihan={[
                    { value: '', label: 'Semua cabang (tingkat perusahaan)' },
                    ...(pratinjau.cabang || []).map((c) => ({ value: c.code, label: c.name, hint: c.code })),
                  ]}
                  onPilih={(nilai) => gantiCabangPratinjau(nilai)}
                  cariPlaceholder="Cari nama atau kode cabang"
                  kelasTombol="py-1 text-xs"
                />
                {cabangPratinjau && (
                  <span className="text-[11px] text-warning">Angka di bawah hanya untuk cabang ini.</span>
                )}
              </div>
            </div>
            <button type="button" onClick={() => { setPratinjau(null); setSumberAktivasi(null); setSetujuAktivasi(false); setCabangPratinjau(''); }} className="rounded p-1 text-muted hover:bg-surface" aria-label="Tutup pratinjau"><X size={15} /></button>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              ['role', pratinjau.ringkas?.role, 'role'],
              ['pengguna', pratinjau.ringkas?.pengguna, 'pengguna aktif'],
              ['ditutup', pratinjau.ringkas?.ditutup, 'objek ditutup'],
              ['grant', (pratinjau.items || []).filter((i) => i.kategori_jumlah === 0).length, 'role tanpa grant'],
            ].map(([kunci, nilai, label]) => (
              <div key={kunci} className="rounded-md border border-hairline bg-surface px-3 py-2">
                <p className="text-sm font-semibold text-ink tabular-nums">{formatAngka(nilai ?? 0)}</p>
                <p className="text-[11px] text-muted">{label}</p>
              </div>
            ))}
          </div>

          {(pratinjau.items || []).every((i) => i.kategori_jumlah === 0) && (
            <p className="mt-2 rounded-md border border-error/30 bg-error/5 px-3 py-2 text-xs text-error">
              Belum ada satu pun kategori yang diberikan ke role. Mengaktifkan sekarang membuat semua role bisnis kehilangan akses data.
            </p>
          )}

          <div className="mt-3 max-h-64 overflow-auto rounded-md border border-hairline bg-surface">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-surface-soft text-left text-muted">
                <tr><th className="px-3 py-2">Role</th><th className="px-3 py-2 text-right">Pengguna</th><th className="px-3 py-2 text-right">Izin lama</th><th className="px-3 py-2 text-right">Izin kategori</th><th className="px-3 py-2 text-right">Ditutup</th></tr>
              </thead>
              <tbody>
                {(pratinjau.items || []).map((row) => (
                  <tr key={row.role} className="border-t border-hairline">
                    <td className="px-3 py-1.5 font-mono">{row.role}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">{formatAngka(row.pengguna)}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">{formatAngka(row.lama_jumlah)}</td>
                    <td className={`px-3 py-1.5 text-right tabular-nums ${row.kategori_jumlah === 0 ? 'text-error' : ''}`}>{formatAngka(row.kategori_jumlah)}</td>
                    <td className={`px-3 py-1.5 text-right tabular-nums ${row.ditutup_total ? 'text-warning' : ''}`}>{formatAngka(row.ditutup_total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {!cabangPratinjau && (pratinjau.items || []).some((i) => (i.per_cabang || []).length > 0) && (
            <div className="mt-3 overflow-x-auto rounded-md border border-hairline bg-surface">
              <p className="border-b border-hairline px-3 py-2 text-xs font-semibold text-ink">
                Cabang yang mencabut kategori (deny menang atas hak perusahaan)
              </p>
              <table className="w-full min-w-140 text-xs">
                <thead className="bg-surface-soft text-left text-muted">
                  <tr><th className="px-3 py-1.5">Role</th><th className="px-3 py-1.5">Cabang</th><th className="px-3 py-1.5 text-right">Izin kategori</th><th className="px-3 py-1.5 text-right">Ditutup</th></tr>
                </thead>
                <tbody>
                  {(pratinjau.items || []).flatMap((row) => (row.per_cabang || []).map((c) => (
                    <tr key={`${row.role}-${c.branch_code}`} className="border-t border-hairline">
                      <td className="px-3 py-1.5 font-mono">{row.role}</td>
                      <td className="px-3 py-1.5">{c.branch_code} · {c.branch_name || '-'}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{formatAngka(c.kategori_jumlah)}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums text-warning">{formatAngka(c.ditutup_total)}</td>
                    </tr>
                  )))}
                </tbody>
              </table>
              {(pratinjau.items || []).some((i) => i.per_cabang_lebih) && (
                <p className="px-3 py-2 text-[11px] text-muted">Sebagian cabang tidak ditampilkan karena melebihi batas 30 baris per role.</p>
              )}
            </div>
          )}

          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
            <button type="button" onClick={() => setBukaSemuaPratinjau((v) => !v)} className="rounded-md border border-hairline px-3 py-1.5 text-xs hover:bg-surface">
              {bukaSemuaPratinjau ? 'Sembunyikan' : 'Lihat'} daftar objek yang ditutup
            </button>
            <button type="button" onClick={unduhPratinjau} className="inline-flex items-center gap-1.5 rounded-md border border-hairline px-3 py-1.5 text-xs hover:bg-surface">
              <Download size={13} /> Unduh CSV
            </button>
          </div>

          {bukaSemuaPratinjau && (
            <div className="mt-2 max-h-56 space-y-2 overflow-y-auto rounded-md border border-hairline bg-surface p-3 text-xs">
              {(pratinjau.items || []).map((row) => (
                <details key={`rinci-${row.role}`}>
                  <summary className="cursor-pointer font-medium">{row.role} · {formatAngka(row.ditutup_total)} objek ditutup</summary>
                  <p className="mt-1 wrap-break-word font-mono text-[11px] text-muted">
                    {(row.ditutup || []).join(', ') || '—'}
                    {row.ditutup_lebih ? ` … dan ${formatAngka(row.ditutup_lebih)} lainnya` : ''}
                  </p>
                </details>
              ))}
            </div>
          )}

          <label className="mt-3 flex items-start gap-2 rounded-md border border-warning/40 bg-surface px-3 py-2 text-xs text-ink">
            <input
              type="checkbox"
              checked={setujuAktivasi}
              onChange={(event) => setSetujuAktivasi(event.target.checked)}
              className="mt-0.5"
            />
            <span>
              Saya paham aktivasi ini berlaku langsung: setiap role bisnis yang belum
              diberi kategori akan kehilangan akses data pada sumber ini.
            </span>
          </label>

          <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
            <span className="mr-auto text-[11px] text-muted">
              {setujuAktivasi ? 'Langkah 2 dari 2 siap.' : 'Langkah 1 dari 2: baca pratinjau, lalu centang pernyataan.'}
            </span>
            <button type="button" onClick={() => { setPratinjau(null); setSumberAktivasi(null); setSetujuAktivasi(false); setCabangPratinjau(''); }} className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface">Batal</button>
            <button type="button" onClick={() => ubahMode(sumberAktivasi, 'kategori')} disabled={sibuk || !setujuAktivasi} title={setujuAktivasi ? 'Aktifkan mode kategori' : 'Centang pernyataan lebih dulu'} className="rounded-md border border-primary bg-primary px-3 py-2 text-xs font-semibold text-on-primary hover:bg-primary/90 disabled:cursor-not-allowed disabled:border-hairline disabled:bg-surface-soft disabled:text-muted">Aktifkan sekarang</button>
          </div>
        </section>
  );
}
