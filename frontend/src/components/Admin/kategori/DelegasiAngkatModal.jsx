// Dua modal pengangkatan di tab Delegasi (dipindah apa adanya dari DelegasiTab.jsx).
// Keduanya: terbuka, onTutup, sibuk, onAngkat, kandidat (daftar pengguna yang bisa dipilih), calon + setCalon (id terpilih).
// ModalAngkatPerusahaan menambah perusahaan (daftar perusahaan aktif) + calonPerusahaan/setCalonPerusahaan.
import { Building2, Loader2, ShieldPlus, User, UserCog } from 'lucide-react';

import ModalFrame from '../common/ModalFrame';
import PemilihData from '../common/PemilihData';
import Tombol from '../../ui/Tombol';
import { kelasFooterForm } from '../../ui/gaya';
import TombolTutupModal from '../common/TombolTutupModal';

const opsiPengguna = (kandidat) => kandidat.map((u) => ({ value: String(u.id), label: u.username, hint: u.role }));

export function ModalAngkatPlatform({ terbuka, onTutup, sibuk, kandidat, calon, setCalon, onAngkat }) {
  return (
    <ModalFrame
      open={terbuka}
      onClose={onTutup}
      sibuk={sibuk}
      labelId="judul-angkat-platform"
      panelClassName="max-w-md"
    >
      {terbuka && (
        <div className="relative w-full space-y-4 rounded-lg bg-surface p-5 shadow-lg">
          <TombolTutupModal onClick={onTutup} disabled={sibuk} />
          <div className="pr-8">
            <h3 id="judul-angkat-platform" className="text-sm font-semibold text-ink">Angkat admin sistem</h3>
            <p className="mt-1 text-xs leading-relaxed text-muted">
              Akun ini mendapat akses ke semua perusahaan. Akun yang sudah menjadi
              admin perusahaan tidak bisa dirangkap.
            </p>
          </div>
          <div className="text-xs text-muted">
            <span className="mb-1 block">Pengguna</span>
            <PemilihData
              label="Pengguna"
              judul="Pilih pengguna"
              ikon={User}
              nilai={calon}
              pilihan={opsiPengguna(kandidat)}
              onPilih={setCalon}
              cariPlaceholder="Cari username atau role"
              cadangan="Pilih pengguna..."
              kelasTombol="w-full"
            />
          </div>
          {!kandidat.length && (
            <p className="rounded-md border border-hairline bg-surface-soft px-3 py-2 text-xs text-muted">
              Semua akun aktif sudah menjadi admin sistem atau admin perusahaan.
            </p>
          )}
          <div className={kelasFooterForm}>
            <Tombol type="button" onClick={onTutup} variasi="sekunder" ukuran="kecil">
              Batal
            </Tombol>
            <Tombol type="button" onClick={onAngkat} disabled={sibuk || !calon}
              variasi="utama" ukuran="kecil">
              {sibuk ? <Loader2 size={13} className="animate-spin" /> : <ShieldPlus size={13} />} Angkat admin
            </Tombol>
          </div>
        </div>
      )}
    </ModalFrame>
  );
}

export function ModalAngkatPerusahaan({
  terbuka, onTutup, sibuk, kandidat, calon, setCalon, perusahaan, calonPerusahaan, setCalonPerusahaan, onAngkat,
}) {
  return (
    <ModalFrame
      open={terbuka}
      onClose={onTutup}
      sibuk={sibuk}
      labelId="judul-angkat-perusahaan"
      panelClassName="max-w-md"
    >
      {terbuka && (
        <div className="relative w-full space-y-4 rounded-lg bg-surface p-5 shadow-lg">
          <TombolTutupModal onClick={onTutup} disabled={sibuk} />
          <div className="pr-8">
            <h3 id="judul-angkat-perusahaan" className="text-sm font-semibold text-ink">Angkat admin perusahaan</h3>
            <p className="mt-1 text-xs leading-relaxed text-muted">
              Wewenang berlaku untuk seluruh cabang perusahaan yang dipilih.
            </p>
          </div>
          <div className="text-xs text-muted">
            <span className="mb-1 block">Pengguna</span>
            <PemilihData
              label="Pengguna"
              judul="Pilih pengguna"
              ikon={User}
              nilai={calon}
              pilihan={opsiPengguna(kandidat)}
              onPilih={setCalon}
              cariPlaceholder="Cari username atau role"
              cadangan="Pilih pengguna..."
              kelasTombol="w-full"
            />
          </div>
          <div className="text-xs text-muted">
            <span className="mb-1 block">Perusahaan</span>
            <PemilihData
              label="Perusahaan"
              judul="Pilih perusahaan"
              ikon={Building2}
              nilai={calonPerusahaan}
              pilihan={perusahaan.map((k) => ({ value: k.code, label: k.name, hint: k.code }))}
              onPilih={setCalonPerusahaan}
              cariPlaceholder="Cari nama atau kode perusahaan"
              cadangan="Pilih perusahaan..."
              kelasTombol="w-full"
            />
          </div>
          <div className={kelasFooterForm}>
            <Tombol type="button" onClick={onTutup} variasi="sekunder" ukuran="kecil">
              Batal
            </Tombol>
            <Tombol type="button" onClick={onAngkat} disabled={sibuk || !calon || !calonPerusahaan}
              variasi="utama" ukuran="kecil">
              {sibuk ? <Loader2 size={13} className="animate-spin" /> : <UserCog size={13} />} Angkat admin
            </Tombol>
          </div>
        </div>
      )}
    </ModalFrame>
  );
}
