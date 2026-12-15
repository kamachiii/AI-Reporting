import { ShieldCheck } from 'lucide-react';

import ChatComposer from './ChatComposer';
import LayananAiBanner from './LayananAiBanner';

/**
 * Kaki ruang kerja: banner layanan AI bermasalah, komposer, dan catatan akses baca-saja. `composerKey`
 * mengatur ulang komposer saat pengguna, cabang, atau percakapan berganti.
 */
export default function FooterChat({
  composerKey, branchCode, sibuk, onStop, loading, onSend, layananBermasalah,
}) {
  return (
    <footer className="bg-canvas/95 backdrop-blur-xs border-t border-hairline shrink-0 pb-[env(safe-area-inset-bottom)]">
      <div className="max-w-[768px] min-w-0 mx-auto px-4 sm:px-5 py-2 sm:py-3 space-y-2">
        {layananBermasalah && <LayananAiBanner />}
        <ChatComposer key={composerKey} branchCode={branchCode} processing={sibuk} onStop={onStop} loading={loading} onSend={onSend} />

        <div className="flex items-center justify-between text-[11px] text-muted-soft pt-2 px-1">
          <span className="flex items-center gap-1.5">
            <ShieldCheck size={12} className="text-positive-600" />
            <span><span className="sm:hidden">Akses data baca-saja</span><span className="hidden sm:inline">Akses data baca-saja · kueri diperiksa sebelum dijalankan</span></span>
          </span>
          <span className="font-mono text-[10px] hidden sm:inline">Enter ↵ kirim · Shift+Enter baris baru</span>
        </div>
      </div>
    </footer>
  );
}
