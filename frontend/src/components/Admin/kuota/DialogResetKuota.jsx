import useTerakhir from '../../../hooks/useTerakhir';
import ModalFrame from '../common/ModalFrame';
import TombolTutupModal from '../common/TombolTutupModal';

// Dialog konfirmasi "Mulai jendela kuota baru". Selalu ter-mount supaya animasi keluarnya berjalan.
// Props: terbuka (confirmReset), tenant, message, resetting, onTutup, onReset.
export default function DialogResetKuota({ terbuka, tenant, message, resetting, onTutup, onReset }) {
  // Cabang terakhir ditahan selama dialog memudar: pemanggil bisa mengosongkannya begitu ditutup.
  const cabang = useTerakhir(tenant);
  return (
    <ModalFrame
      open={terbuka}
      onClose={onTutup}
      sibuk={resetting}
      labelId="quota-reset-title"
      panelClassName="relative max-w-[30rem] rounded-lg border border-hairline bg-surface text-ink shadow-xl"
    >
      <TombolTutupModal onClick={onTutup} disabled={resetting} className="absolute right-2 top-2" />
      <div className="space-y-4 p-5 sm:p-6">
        <div className="pr-8">
          <h2 id="quota-reset-title" className="font-serif text-xl">Mulai jendela kuota baru?</h2>
          <p className="mt-2 text-sm leading-relaxed text-muted">Pemakaian sejak sekarang dihitung pada jendela baru untuk {cabang?.branch_name || cabang?.branch_code}. Riwayat pemakaian tidak dihapus.</p>
        </div>
        {message?.type === 'error' && <p role="alert" className="text-sm text-error">{message.text}</p>}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button type="button" onClick={onTutup} disabled={resetting} className="min-h-11 rounded-md border border-muted-soft px-4 py-2 text-sm font-medium hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">Batal</button>
          <button type="button" onClick={onReset} disabled={resetting} className="min-h-11 rounded-md bg-primary-active px-4 py-2 text-sm font-semibold text-on-primary hover:brightness-95 focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-60">{resetting ? 'Memulai…' : 'Mulai jendela baru'}</button>
        </div>
      </div>
    </ModalFrame>
  );
}
