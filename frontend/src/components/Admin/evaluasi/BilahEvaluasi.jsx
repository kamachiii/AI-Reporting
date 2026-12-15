import { Database, Loader2, Play } from 'lucide-react';
import PemilihData from '../common/PemilihData';
import Kartu from '../../ui/Kartu';
import { kelasPemilihHalaman } from '../../ui/gaya';
import { namaEngine } from '../../../utils/teksAdmin';
import { TOMBOL_UTAMA } from './umum';

// Bilah atas Evaluasi: pemilih cabang dan tombol "Jalankan evaluasi".
// Props: kode, cabang (daftar cabang aktif), memulai, formKotor (mengunci pemilih), berjalan, bisaJalan,
// onPilihCabang(kode), onJalankan.
export default function BilahEvaluasi({ kode, cabang, memulai, formKotor, berjalan, bisaJalan, onPilihCabang, onJalankan }) {
  return (
    <Kartu as="header" variasi="bilah" className="justify-between">
      <div className="w-full sm:w-auto">
        <PemilihData
          label="Cabang"
          judul="Pilih cabang evaluasi"
          nilai={kode}
          cadangan="Pilih cabang"
          disabled={memulai || formKotor}
          title={formKotor ? 'Simpan atau batalkan form pertanyaan uji sebelum ganti cabang.' : undefined}
          ikon={Database}
          pilihan={cabang.map((c) => ({ value: c.branch_code, label: c.branch_code, hint: c.db_name_label, keterangan: c.db_engine ? namaEngine(c.db_engine) : undefined }))}
          onPilih={(nilai) => onPilihCabang(nilai)}
          cariPlaceholder="Cari kode atau nama cabang"
          kelasTombol={kelasPemilihHalaman}
        />
      </div>
      <button type="button" onClick={onJalankan} disabled={!bisaJalan} className={`${TOMBOL_UTAMA} shrink-0`}>
        {berjalan ? <Loader2 size={15} className="animate-spin" aria-hidden="true" /> : <Play size={15} aria-hidden="true" />}
        {berjalan ? 'Berjalan…' : 'Jalankan evaluasi'}
      </button>
    </Kartu>
  );
}
