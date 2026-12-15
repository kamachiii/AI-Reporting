import {auditControl as control} from '../../../utils/auditLog';

// Kotak galat di atas daftar log: pesan, penjelasan bila daftar lama masih tampil, dan tombol coba lagi.
export default function GalatDaftar({error,data,onRetry}) {
  return <div role="alert" className="rounded-lg border border-danger-200 bg-danger-50 px-4 py-3 text-xs text-danger-700"><p>{error}</p>{data && <p className="mt-1">Daftar di bawah adalah hasil pemuatan sebelumnya, belum berhasil diperbarui.</p>}<button type="button" className={`${control} mt-2`} onClick={onRetry}>Coba lagi</button></div>;
}
