import { Building2, MapPin } from 'lucide-react';
import PemilihBanyak from '../common/PemilihBanyak';
import Kartu from '../../ui/Kartu';
import Pil from '../../ui/Pil';

// Bilah filter perusahaan + cabang untuk tampilan semua cabang.
// Props: filterPerusahaan, filterCabang (daftar terpilih), pilihanPerusahaan, pilihanCabang,
// onPerusahaan(nilai), onCabang(nilai), onAturUlang.
export default function FilterCakupanKuota({ filterPerusahaan, filterCabang, pilihanPerusahaan, pilihanCabang, onPerusahaan, onCabang, onAturUlang }) {
  const filterAktif = filterPerusahaan.length > 0 || filterCabang.length > 0;
  return (
    <Kartu variasi="bilah">
      <PemilihBanyak
        label="Perusahaan"
        judul="Pilih perusahaan"
        satuan="perusahaan"
        cadangan="Semua perusahaan"
        cariPlaceholder="Cari nama perusahaan"
        ikon={Building2}
        nilai={filterPerusahaan}
        pilihan={pilihanPerusahaan}
        onTerapkan={onPerusahaan}
        kelasTombol="w-full sm:w-auto sm:max-w-64"
      />
      <PemilihBanyak
        label="Cabang"
        judul="Pilih cabang"
        satuan="cabang"
        cadangan="Semua cabang"
        cariPlaceholder="Cari nama cabang atau kode"
        ikon={MapPin}
        nilai={filterCabang}
        pilihan={pilihanCabang}
        onTerapkan={onCabang}
        kelasTombol="w-full sm:w-auto sm:max-w-64"
      />
      {filterAktif && (
        <Pil onClick={onAturUlang} className="ml-auto">
          Atur ulang filter
        </Pil>
      )}
    </Kartu>
  );
}
