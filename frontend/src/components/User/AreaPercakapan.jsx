import BerandaChat from './BerandaChat';
import MessageBubble from './PesanChat';

/**
 * Area gulir percakapan: sambutan saat kosong, tombol pesan sebelumnya, galat riwayat, daftar pesan, dan saran
 * lanjutan. `onAsk` mengirim pertanyaan dari gelembung/saran; `onKirimContoh` dari kartu sambutan.
 */
export default function AreaPercakapan({
  mainRef, bottomRef, onScroll, messages, branchCode, infoCabang, cabangMemuat, isProcessing, templateWorking,
  historyCursor, loadingOlder, isLoadingHistory, onMuatLama, historyError, onMuatUlang, saranTerakhir, onAsk, onKirimContoh,
}) {
  return (
    <main ref={mainRef} onScroll={onScroll} className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden overscroll-contain scroll-pt-20">
      <div className="max-w-[768px] min-w-0 mx-auto px-4 sm:px-5 py-5 sm:py-7 space-y-5">
        {messages.length === 0 && (
          <BerandaChat branchCode={branchCode} infoCabang={infoCabang} cabangMemuat={cabangMemuat} isProcessing={isProcessing} onKirim={onKirimContoh} />
        )}

        {historyCursor && <button type="button" onClick={onMuatLama} disabled={loadingOlder || isProcessing || isLoadingHistory} className="text-xs text-primary border border-hairline rounded-md px-3 py-2">{loadingOlder?'Memuat pesan…':'Muat pesan sebelumnya'}</button>}
        {historyError && <div className="text-sm text-body border border-hairline p-3 rounded-md">Riwayat belum berhasil dimuat. <button type="button" className="text-primary underline" onClick={onMuatUlang}>Muat ulang riwayat</button></div>}
        {messages.map((m, i) => (
          <MessageBubble
            key={m.id}
            message={m}
            branchCode={branchCode}
            onAsk={onAsk}
            bolehPilih={i === messages.length - 1 && !isProcessing && !templateWorking}
          />
        ))}
        {saranTerakhir.length > 0 && (
          <div className="flex flex-wrap gap-2 pt-1" aria-label="Pertanyaan lanjutan">
            {saranTerakhir.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => onAsk(s)}
                className="px-3 py-1.5 rounded-md border border-hairline bg-surface-card text-xs text-ink font-sans hover:border-primary/50 hover:text-primary transition-colors cursor-pointer"
              >
                {s}
              </button>
            ))}
          </div>
        )}

        <div ref={bottomRef} />
      </div>
    </main>
  );
}
