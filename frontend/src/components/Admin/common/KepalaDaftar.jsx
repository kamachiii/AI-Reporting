
// Kepala kartu daftar admin: judul, jumlah baris (mono), satu baris keterangan, dan `aksi` opsional di kanan
// (mis. pilihan urutan). `jumlah` boleh teks seperti '…' selagi data dimuat. `total` hanya tampil bila
// berbeda dari `jumlah` (daftar sedang disaring).
export default function KepalaDaftar({ judul, jumlah, total, keterangan, aksi }) {
  const teksJumlah = typeof jumlah === 'number' ? jumlah.toLocaleString('id-ID') : jumlah;
  return (
    <header className={`border-b border-hairline-soft px-4 py-4 sm:px-5 ${aksi ? 'flex flex-wrap items-center justify-between gap-3' : ''}`}>
      <div>
        <p className="text-sm font-semibold text-ink">
          {judul}
          <span className="ml-2 rounded-md bg-canvas px-2 py-1 font-mono text-xs font-normal tabular-nums text-muted">
            {teksJumlah}{total !== undefined && total !== jumlah ? ` dari ${total.toLocaleString('id-ID')}` : ''}
          </span>
        </p>
        {keterangan && <p className="mt-1.5 text-xs text-muted">{keterangan}</p>}
      </div>
      {aksi}
    </header>
  );
}
