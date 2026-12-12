// Bagian tab Role perusahaan (dipindah apa adanya dari RolePerusahaanTab.jsx, review 4.4).
import { formatAngka, kategoriEfektif } from '../../../utils/kategoriIzin';
import { LABEL_BADGE } from './gayaKategori';

export default function RolePerusahaanDaftar({ batasKartu, roles, kategori, role, kotor, branch, totalDipilih, pindahScope, setRole }) {
  return (
        <section className="flex min-h-0 flex-col rounded-xl border border-hairline bg-surface lg:max-h-(--batas-kartu)" style={batasKartu ? { '--batas-kartu': `${batasKartu}px` } : undefined}>
          <header className="border-b border-hairline px-4 py-3">
            <h3 className="text-sm font-semibold text-ink">Role perusahaan</h3>
            <p className="text-xs text-muted">Role platform bisa dipakai bersama; role lokal hanya milik perusahaan ini.</p>
          </header>
          <ul className="min-h-0 flex-1 divide-y divide-hairline max-lg:max-h-72 overflow-y-auto overscroll-contain">
            {roles.map((item) => {
              const grants = item.kategori || {};
              const perCabang = Object.keys(grants.per_cabang || {}).length;
              // Angka badge memakai aturan yang sama dengan footer: dihitung
              // dari himpunan EFEKTIF (induk mencakup turunannya) supaya badge
              // dan footer tidak pernah berbeda jenis.
              const izinMentah = ((grants.semua_cabang || {}).izin || []).length;
              const izinEfektifSet = kategoriEfektif(kategori, new Set((grants.semua_cabang || {}).izin || []));
              const jumlahRole = izinEfektifSet.size;
              const aktif = role === item.role;
              // Role yang sedang dibuka dan punya perubahan belum disimpan
              // menampilkan dua angka: tersimpan -> di layar. Tanpa itu badge
              // tetap "23" sementara footer sudah "25", dan itu terlihat
              // seperti salah hitung padahal bedanya adalah belum disimpan.
              const belumDisimpan = aktif && kotor && !branch;
              const jumlahBadge = belumDisimpan ? totalDipilih : jumlahRole;
              return (
                <li key={item.role}>
                  <button
                    type="button"
                    onClick={() => pindahScope(() => setRole(item.role))}
                    aria-current={aktif ? 'true' : undefined}
                    className={`flex w-full flex-wrap items-center gap-2 border-l-2 py-2.5 pl-3.5 pr-4 text-left text-sm hover:bg-surface-soft ${aktif ? 'border-primary bg-primary/10' : 'border-transparent'}`}
                  >
                    <span className="min-w-0 flex-1">
                      <span className={`block wrap-break-word text-ink ${aktif ? 'font-semibold' : 'font-medium'}`}>{item.label}</span>
                      <span className="font-mono text-[11px] text-muted">{item.role}{item.company_code ? ` · ${item.company_code}` : ''}</span>
                    </span>
                    <span
                      className={`${LABEL_BADGE} ${belumDisimpan ? 'border-warning/40 bg-warning/5 text-warning' : 'border-hairline text-muted'}`}
                      title={belumDisimpan
                        ? `${formatAngka(jumlahRole)} kategori tersimpan; di layar ${formatAngka(totalDipilih)} kategori — belum disimpan`
                        : `${formatAngka(jumlahRole)} kategori efektif berlaku di semua cabang, berasal dari ${formatAngka(izinMentah)} pilihan tersimpan (induk mencakup turunannya)`}
                    >
                      {belumDisimpan && `${formatAngka(jumlahRole)} → `}
                      {formatAngka(jumlahBadge)} kategori
                    </span>
                    {perCabang > 0 && <span className={`${LABEL_BADGE} border-primary/30 bg-primary/5 text-primary`}>{perCabang} cabang khusus</span>}
                  </button>
                </li>
              );
            })}
            {roles.length === 0 && <li className="px-4 py-6 text-center text-sm text-muted">Belum ada role.</li>}
          </ul>
        </section>
  );
}
