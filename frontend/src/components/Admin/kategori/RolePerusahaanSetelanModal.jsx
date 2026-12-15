// Bagian tab Role perusahaan (dipindah apa adanya dari RolePerusahaanTab.jsx, review 4.4).
import { Loader2, Save } from 'lucide-react';
import ModalFrame from '../common/ModalFrame';
import TombolTutupModal from '../common/TombolTutupModal';
import ColumnChipInput from '../roles/ColumnChipInput';
import Tombol from '../../ui/Tombol';
import { kelasFooterForm } from '../../ui/gaya';

export default function RolePerusahaanSetelanModal({ kategoriBelumDisimpan, setelanTerbuka, setSetelanTerbuka, sibukSetelan, roleAktif, role, galatSetelan, memuatSetelan, cakupan, setCakupan, simpanSetelan, cakupanAwal }) {
  return (
      <ModalFrame
        open={setelanTerbuka}
        onClose={() => setSetelanTerbuka(false)}
        sibuk={sibukSetelan}
        labelId="judul-setelan-role"
        panelClassName="max-w-lg max-h-[calc(100vh-2rem)] overflow-y-auto"
      >
        {setelanTerbuka && (
          <div className="relative w-full space-y-4 rounded-lg bg-surface p-5 shadow-lg">
            <TombolTutupModal onClick={() => setSetelanTerbuka(false)} disabled={sibukSetelan} />
            <div className="pr-8">
              <h3 id="judul-setelan-role" className="text-sm font-semibold text-ink">
                Setelan role · {roleAktif?.label || role}
              </h3>
              <p className="mt-1 text-xs leading-relaxed text-muted">
                Berlaku di semua perusahaan yang memakai role ini. Akses tabel tetap diatur
                lewat kategori di halaman ini, bukan di sini.
              </p>
              <p className="mt-1 text-xs leading-relaxed text-muted">
                Setelan ini disimpan sendiri dengan tombol di bawah, terpisah dari &quot;Simpan hak kategori&quot;.
                {kategoriBelumDisimpan && ' Perubahan kategori yang belum disimpan tidak ikut tersimpan di sini.'}
              </p>
            </div>

            {galatSetelan && (
              <p className="rounded-md border border-danger/30 bg-danger/5 px-3 py-2 text-xs text-danger">
                {galatSetelan}
              </p>
            )}

            {memuatSetelan ? (
              <p className="flex items-center gap-2 text-xs text-muted">
                <Loader2 size={14} className="animate-spin" /> Memuat setelan...
              </p>
            ) : (
              <>
                <fieldset>
                  <legend className="mb-2 text-xs font-medium text-ink">Cabang yang boleh dibuka pengguna role ini</legend>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {[
                      ['own', 'Cabang sendiri', 'Hanya cabang tempat pengguna ditugaskan.'],
                      ['all', 'Semua cabang', 'Konsolidasi lintas cabang; biasanya untuk direksi.'],
                    ].map(([nilai, judul, keterangan]) => {
                      const aktif = cakupan.allowed_branches_mode === nilai;
                      return (
                        <label key={nilai} className={`flex cursor-pointer items-start gap-2 rounded-md border px-3 py-2.5 text-xs ${aktif ? 'border-primary/50 bg-primary/5' : 'border-hairline hover:bg-surface-soft'}`}>
                          <input
                            type="radio"
                            name="cakupan-cabang"
                            checked={aktif}
                            onChange={() => setCakupan((sekarang) => ({ ...sekarang, allowed_branches_mode: nilai }))}
                            className="mt-0.5 accent-primary"
                          />
                          <span>
                            <span className="block font-medium text-ink">{judul}</span>
                            <span className="mt-0.5 block text-muted">{keterangan}</span>
                          </span>
                        </label>
                      );
                    })}
                  </div>
                </fieldset>

                <div className="border-t border-hairline pt-3">
                  <ColumnChipInput
                    deniedColumns={cakupan.denied_columns}
                    onChange={(kolom) => setCakupan((sekarang) => ({ ...sekarang, denied_columns: kolom }))}
                  />
                </div>
              </>
            )}

            <div className={kelasFooterForm}>
              <Tombol type="button" onClick={() => setSetelanTerbuka(false)}
                variasi="sekunder" ukuran="kecil">
                Batal
              </Tombol>
              <button type="button" onClick={simpanSetelan}
                disabled={sibukSetelan || memuatSetelan || !cakupanAwal}
                className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary disabled:opacity-50">
                {sibukSetelan ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />} Simpan setelan
              </button>
            </div>
          </div>
        )}
      </ModalFrame>
  );
}
