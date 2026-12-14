import { AlertTriangle } from 'lucide-react';

// Peringatan sebelum pengguna menunggu: jawaban bisa lambat atau gagal selama penyedia AI bermasalah.
export default function LayananAiBanner() {
  return (
    <div role="status" className="flex items-start gap-2 rounded-md border border-caution-700/20 bg-caution-50/60 px-3 py-2 text-xs leading-relaxed text-body">
      <AlertTriangle size={14} aria-hidden="true" className="mt-0.5 shrink-0 text-caution-700" />
      <p>Layanan AI sedang bermasalah. Jawaban bisa lambat atau gagal sampai pulih; admin sudah mendapat catatannya. Anda tetap bisa mencoba bertanya.</p>
    </div>
  );
}
