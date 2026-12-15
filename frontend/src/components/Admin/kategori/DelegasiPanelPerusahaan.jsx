// Kartu "Admin perusahaan" di tab Delegasi (dipindah apa adanya dari DelegasiTab.jsx).
// Props: companyAdmins (semua penugasan), perPerusahaan (hasil kelompokPerPerusahaan), adaKandidat, idSaya, sibuk,
// onAngkat() membuka modal, onCabut(row).
import { Building2, ShieldPlus } from 'lucide-react';

import Tombol from '../../ui/Tombol';
import Lencana from '../../ui/Lencana';
import DelegasiBarisAdmin from './DelegasiBarisAdmin';

export default function DelegasiPanelPerusahaan({ companyAdmins, perPerusahaan, adaKandidat, idSaya, sibuk, onAngkat, onCabut }) {
  return (
    <section className="flex min-w-0 flex-col rounded-xl border border-hairline bg-surface">
      <header className="flex flex-wrap items-start gap-x-3 gap-y-3 border-b border-hairline px-4 py-4">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-surface-soft text-muted">
          <Building2 size={16} aria-hidden="true" />
        </span>
        <div className="min-w-[12rem] flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-ink">Admin perusahaan</h3>
            <Lencana nada="garis" className="border-hairline text-muted">{companyAdmins.length} penugasan</Lencana>
          </div>
          <p className="mt-0.5 text-xs leading-relaxed text-muted">
            Mengelola role dan kategori untuk perusahaannya; tidak melihat daftar objek.
          </p>
        </div>
        <Tombol
          type="button"
          onClick={onAngkat}
          disabled={!adaKandidat}
          title={adaKandidat ? 'Angkat admin perusahaan' : 'Semua akun aktif sudah menjadi admin sistem'}
          variasi="utama" ukuran="kecil" className="shrink-0"
        >
          <ShieldPlus size={13} aria-hidden="true" /> Angkat admin perusahaan
        </Tombol>
      </header>
      {companyAdmins.length ? (
        <div>
          {perPerusahaan.map((grup) => (
            <div key={grup.kode} className="border-b border-hairline last:border-b-0">
              <div className="flex items-center justify-between gap-2 bg-surface-soft/60 px-4 py-1.5 text-[11px] font-medium text-muted">
                <span className="truncate">{grup.nama} <span className="font-mono font-normal">({grup.kode})</span></span>
                <span className="shrink-0 tabular-nums">{grup.baris.length} admin</span>
              </div>
              <ul className="divide-y divide-hairline">
                {grup.baris.map((row) => {
                  const cabangRow = row.branch_codes || [];
                  return (
                    <DelegasiBarisAdmin
                      key={`${row.user_id}-${row.company_code}`}
                      username={row.username}
                      saya={row.user_id === idSaya}
                      badge={cabangRow.length ? `Cabang ${cabangRow.join(', ')}` : 'Seluruh perusahaan'}
                      meta={cabangRow.length ? 'Hanya mengelola cabang tersebut' : 'Mengelola semua cabang perusahaan'}
                      labelCabut={`Cabut ${row.username} dari ${row.company_code}`}
                      sibuk={sibuk}
                      onCabut={() => onCabut(row)}
                    />
                  );
                })}
              </ul>
            </div>
          ))}
        </div>
      ) : (
        <div className="px-4 py-10 text-center">
          <Building2 size={20} className="mx-auto text-muted" aria-hidden="true" />
          <p className="mt-2 text-sm font-medium text-ink">Belum ada admin perusahaan</p>
          <p className="mt-1 text-xs text-muted">Angkat satu akun untuk mengelola role perusahaannya.</p>
        </div>
      )}
    </section>
  );
}
