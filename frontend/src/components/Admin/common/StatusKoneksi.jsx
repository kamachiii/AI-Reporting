import { CheckCircle, Loader2, XCircle } from 'lucide-react';
import LencanaStatus from './LencanaStatus';

// Status koneksi database/provider: menguji, terhubung, terputus, atau belum diketahui. Satu tampilan untuk
// semua tabel. `status` memakai istilah API: 'checking' | 'connected' | 'disconnected' | selain itu = belum diketahui.
export default function StatusKoneksi({ status }) {
  if (!status || status === 'checking' || status === 'loading') {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs text-muted">
        <Loader2 size={12} className="animate-spin motion-reduce:animate-none" aria-hidden="true" /> Menguji…
      </span>
    );
  }
  if (status === 'connected') return <LencanaStatus tone="ok"><CheckCircle size={12} aria-hidden="true" /> Terhubung</LencanaStatus>;
  if (status === 'disconnected') return <LencanaStatus tone="bad"><XCircle size={12} aria-hidden="true" /> Terputus</LencanaStatus>;
  return <span className="text-xs text-muted">Belum diketahui</span>;
}
