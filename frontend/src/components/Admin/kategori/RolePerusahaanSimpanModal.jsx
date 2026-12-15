// Bagian tab Role perusahaan (dipindah apa adanya dari RolePerusahaanTab.jsx, review 4.4).
import { AlertTriangle, Loader2, Save } from 'lucide-react';
import { formatAngka } from '../../../utils/kategoriIzin';
import ModalFrame from '../common/ModalFrame';
import TombolTutupModal from '../common/TombolTutupModal';
import { tombolSekunderKecil } from '../../../utils/adminUi';

export default function RolePerusahaanSimpanModal({ konfirmasi, setKonfirmasi, sibuk, tampil, role, company, branch, cabangKhusus, simpan }) {
  return (
      <ModalFrame
        open={Boolean(konfirmasi)}
        onClose={() => setKonfirmasi(null)}
        sibuk={sibuk}
        labelId="judul-simpan-hak"
        panelClassName="max-w-lg"
      >
        {/* Isi modal dirender sebagai prop, jadi React mengevaluasinya LEBIH
            DULU daripada ModalFrame sempat mengembalikan null. Tanpa penjaga
            ini, `tampil.scope` melempar begitu state konfirmasi kosong dan
            seluruh tab jatuh ke layar galat. `tampil` sendiri menahan nilai
            terakhir supaya panel memudar dengan isi yang utuh. */}
        {tampil && (
        <div className="relative w-full rounded-lg bg-surface p-4 shadow-lg">
          <TombolTutupModal onClick={() => setKonfirmasi(null)} disabled={sibuk} className="absolute right-2 top-2" />
          <h3 id="judul-simpan-hak" className="pr-8 text-sm font-semibold text-ink">Konfirmasi perubahan hak kategori</h3>
            <p className="mt-1 text-xs text-muted">
              Role <span className="font-mono">{role}</span> · {company} · {tampil.scope}.
              {' '}Menyimpan akan MENGGANTI seluruh hak pada cakupan ini.
            </p>

            <div className="mt-3 grid grid-cols-3 gap-2 text-center">
              {[
                ['efektif awal', tampil.efektifAwal, 'text-muted'],
                ['efektif baru', tampil.efektifBaru, 'text-ink'],
                ['dikirim', tampil.ids.length, 'text-muted'],
              ].map(([label, nilai, warna]) => (
                <div key={label} className="rounded-md border border-hairline px-2 py-2">
                  <p className={`text-sm font-semibold tabular-nums ${warna}`}>{formatAngka(nilai)}</p>
                  <p className="text-[11px] text-muted">{label}</p>
                </div>
              ))}
            </div>

            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              <div className="rounded-md border border-success/30 bg-success/5 p-2">
                <p className="text-[11px] font-semibold text-success">Ditambah ({tampil.diff.tambah.length})</p>
                <ul className="mt-1 space-y-0.5 text-[11px] text-ink">
                  {tampil.diff.tambah.slice(0, 8).map((item) => <li key={item.id}>{item.nama}</li>)}
                  {tampil.diff.tambah.length > 8 && <li className="text-muted">…dan {tampil.diff.tambah.length - 8} lainnya</li>}
                  {!tampil.diff.tambah.length && <li className="text-muted">—</li>}
                </ul>
              </div>
              <div className="rounded-md border border-error/30 bg-error/5 p-2">
                <p className="text-[11px] font-semibold text-error">Dicabut ({tampil.diff.kurang.length})</p>
                <ul className="mt-1 space-y-0.5 text-[11px] text-ink">
                  {tampil.diff.kurang.slice(0, 8).map((item) => <li key={item.id}>{item.nama}</li>)}
                  {tampil.diff.kurang.length > 8 && <li className="text-muted">…dan {tampil.diff.kurang.length - 8} lainnya</li>}
                  {!tampil.diff.kurang.length && <li className="text-muted">—</li>}
                </ul>
              </div>
            </div>

            {tampil.tolakIds?.length > 0 && (
              <div className="mt-2 rounded-md border border-error/30 bg-error/5 p-2">
                <p className="text-[11px] font-semibold text-error">Dicabut di cabang ini ({tampil.tolakIds.length})</p>
                <ul className="mt-1 space-y-0.5 text-[11px] text-ink">
                  {tampil.diffTolak.tambah.slice(0, 8).map((item) => <li key={item.id}>{item.nama}</li>)}
                  {tampil.diffTolak.tambah.length > 8 && <li className="text-muted">...dan {tampil.diffTolak.tambah.length - 8} lainnya</li>}
                </ul>
                <p className="mt-1 text-[11px] text-muted">Pencabutan menang atas hak perusahaan: kategori ini tertutup untuk cabang {branch}, cabang lain tidak berubah.</p>
              </div>
            )}

            {tampil.efektifBaru === 0 && (
              <p className="mt-2 flex items-start gap-2 rounded-md border border-error/30 bg-error/5 px-3 py-2 text-xs text-error">
                <AlertTriangle size={14} className="mt-0.5 shrink-0" />
                Semua kategori dicabut. Bila sumber sudah memakai mode kategori, role ini kehilangan seluruh akses data.
              </p>
            )}
            {!branch && cabangKhusus.length > 0 && tampil.diff.kurang.length > 0 && (
              <p className="mt-2 rounded-md border border-warning/40 bg-warning/5 px-3 py-2 text-xs text-warning">
                Pencabutan pada “semua cabang” tidak berlaku di {cabangKhusus.length} cabang yang punya hak khusus; cabang itu tetap mendapat tambahan haknya.
              </p>
            )}

            <div className="mt-3 flex justify-end gap-2">
              <button type="button" onClick={() => setKonfirmasi(null)} className={tombolSekunderKecil}>Batal</button>
              <button type="button" onClick={simpan} disabled={sibuk} className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary disabled:opacity-50">
                {sibuk ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />} Simpan sekarang
              </button>
            </div>
        </div>
      )}
      </ModalFrame>
  );
}
