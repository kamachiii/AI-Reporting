// Bilah atas tab Role Perusahaan: pemilih perusahaan, ringkasan jumlah, dan aksi halaman (Buat role, Muat ulang).
// Dipindah apa adanya dari RolePerusahaanTab.jsx.
// Props: perusahaan, company, jumlahRole, jumlahCabang, sibuk, onPilihPerusahaan(nilai), onBuatRole(), onMuatUlang().
import { Building2, Plus } from 'lucide-react';

import PemilihData from '../common/PemilihData';
import TombolMuatUlang from '../common/TombolMuatUlang';
import Tombol from '../../ui/Tombol';
import Kartu from '../../ui/Kartu';
import Lencana from '../../ui/Lencana';

export default function RolePerusahaanBilah({
  perusahaan, company, jumlahRole, jumlahCabang, sibuk, onPilihPerusahaan, onBuatRole, onMuatUlang,
}) {
  return (
    <Kartu as="section" variasi="bilah">
      <span className="text-xs text-muted">Perusahaan</span>
      <PemilihData
        label="Perusahaan"
        judul="Pilih perusahaan"
        nilai={company}
        pilihan={perusahaan.map((item) => ({ value: item.code, label: item.name, hint: item.code }))}
        onPilih={onPilihPerusahaan}
        cariPlaceholder="Cari nama atau kode perusahaan"
        ikon={Building2}
        cadangan="Pilih perusahaan…"
      />
      <Lencana nada="garis" className="border-hairline text-muted">{jumlahRole} role · {jumlahCabang} cabang</Lencana>
      {/* Aksi halaman dikumpulkan di kanan header ini: Buat role dan Muat ulang.
          Sebelumnya "Buat role lokal" menempel di bawah daftar role, jauh dari
          aksi lain, dan terlihat sebagai bagian dari daftar. */}
      <div className="ml-auto flex items-center gap-2">
        <Tombol type="button" onClick={onBuatRole} variasi="utama"><Plus size={16} aria-hidden="true" /> Buat role</Tombol>
        <TombolMuatUlang onClick={onMuatUlang} sibuk={sibuk} />
      </div>
    </Kartu>
  );
}
