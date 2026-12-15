import { useMemo } from 'react';
import { Database } from 'lucide-react';

import PemilihData from '../common/PemilihData';
import { kelasPemilihHalaman } from '../../ui/gaya';
import { namaEngine } from '../../../utils/teksAdmin';

// Memakai pemilih bersama agar modalnya sama dengan modal pemilih lain di panel admin.
export default function TenantKbSourcePicker({tenants,value,disabled,onChange}) {
  const pilihan=useMemo(()=>tenants.map(t=>({
    value:t.branch_code,
    label:t.branch_code,
    hint:t.db_name_label || 'Database terdaftar',
    keterangan:namaEngine(t.db_engine),
  })),[tenants]);
  return <PemilihData
    label="Pilih cabang"
    judul="Pilih cabang"
    nilai={value}
    pilihan={pilihan}
    cadangan="Pilih cabang"
    cariPlaceholder="Cari kode cabang, nama database, atau engine"
    kosong="Belum ada cabang."
    ikon={Database}
    disabled={disabled || !tenants.length}
    kelasTombol={kelasPemilihHalaman}
    onPilih={code=>{if(code!==value)onChange(code);}}
  />;
}
