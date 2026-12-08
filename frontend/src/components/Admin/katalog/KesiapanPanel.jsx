import { useEffect, useState } from 'react';
import { Check, Loader2 } from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import { infoStatusKesiapan, pesanGalatApi } from '../../../utils/katalogData';
import ResourceError from '../common/ResourceError';
import { BADGE, TOMBOL } from './gaya';

const NADA = {
  success: 'border-success/30 bg-success/5 text-success',
  warning: 'border-warning/40 bg-warning/5 text-warning',
  muted: 'border-hairline bg-surface-soft text-muted',
};

function KartuDomain({ d, sibuk, onTerima }) {
  const st = infoStatusKesiapan(d.status);
  return (
    <div className="space-y-2 rounded-lg border border-hairline bg-surface p-4">
      <div className="flex items-center justify-between gap-2">
        <h4 className="text-sm font-semibold capitalize text-ink">{d.label}</h4>
        <span className={`${BADGE} ${NADA[st.nada]}`}>{st.label}</span>
      </div>
      {d.dataset.length === 0 ? (
        <p className="text-xs text-muted">Belum ada dataset untuk domain ini. Pilih domain di formulir dataset.</p>
      ) : (
        <ul className="space-y-2">
          {d.dataset.map((ds) => (
            <li key={ds.id} className="space-y-1 text-xs">
              <p className="font-mono text-[11px] text-ink">
                {ds.kode}{!ds.aktif && <span className="ml-1 font-sans text-muted">(nonaktif)</span>}
              </p>
              {ds.alasan.length === 0 ? (
                <p className="text-success">Memenuhi syarat.</p>
              ) : (
                <ul className="list-disc space-y-0.5 pl-4 text-muted">
                  {ds.alasan.map((a) => <li key={a}>{a}</li>)}
                </ul>
              )}
              {ds.perubahan_tipe.length > 0 && (
                <button type="button" className={TOMBOL} disabled={sibuk === ds.id} onClick={() => onTerima(ds)}>
                  {sibuk === ds.id ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Check size={13} aria-hidden="true" />}
                  Terima tipe kolom saat ini
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// Kesiapan per domain (Fase 2.5-2.6). Status dihitung ulang setiap panel dibuka; chat memakai status yang sama
// dan menghitung ulang sendiri bila skema atau katalog berubah.
export default function KesiapanPanel({ sumberId }) {
  const [data, setData] = useState(null);
  const [galat, setGalat] = useState('');
  const [versi, setVersi] = useState(0);
  const [sibuk, setSibuk] = useState(null);
  const segarkan = () => setVersi((v) => v + 1);

  useEffect(() => {
    const ctrl = new AbortController();
    api.getKesiapan(sumberId, ctrl.signal)
      .then((d) => { setData(d); setGalat(''); })
      .catch((error) => { if (!ctrl.signal.aborted) setGalat(pesanGalatApi(error, 'Kesiapan gagal dimuat.')); });
    return () => ctrl.abort();
  }, [sumberId, versi]);

  const terima = async (ds) => {
    setSibuk(ds.id);
    try {
      await api.terimaSidikTipe(ds.id);
      notify.success(`Tipe kolom ${ds.kode} diterima sebagai acuan baru.`);
      segarkan();
    } catch (error) {
      notify.error(pesanGalatApi(error, 'Tipe kolom gagal diterima.'));
    } finally { setSibuk(null); }
  };

  const wajib = async (t, aktif) => {
    setSibuk(t.branch_code);
    try {
      await api.ubahKesiapanWajib(sumberId, t.branch_code, aktif);
      notify.success(`Kesiapan wajib ${aktif ? 'diaktifkan' : 'dimatikan'} untuk ${t.branch_code}.`);
      segarkan();
    } catch (error) {
      notify.error(pesanGalatApi(error, 'Saklar kesiapan gagal diubah.'));
    } finally { setSibuk(null); }
  };

  if (galat) return <ResourceError title="Kesiapan gagal dimuat" description={galat} onRetry={segarkan} />;
  if (!data) return <p className="px-4 py-10 text-center text-xs text-muted">Menghitung kesiapan…</p>;

  return (
    <section className="space-y-4">
      <div className="rounded-lg border border-hairline bg-surface p-4">
        <h3 className="text-sm font-semibold text-ink">Kesiapan per domain</h3>
        <p className="mt-1 max-w-2xl text-xs leading-relaxed text-muted">
          Siap: setiap dataset aktif di domain itu valid terhadap skema, punya metrik disahkan, dan lolos uji silang
          (atau selisihnya dijelaskan). Sebagian: dataset ada tetapi syaratnya belum lengkap. Belum: tidak ada dataset.
          Bila kesiapan wajib aktif untuk tenant, pertanyaan yang seluruh domainnya Belum dijawab tanpa memanggil model.
        </p>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        {data.domain.map((d) => <KartuDomain key={d.domain} d={d} sibuk={sibuk} onTerima={terima} />)}
      </div>

      <div className="space-y-2 rounded-lg border border-hairline bg-surface p-4">
        <h4 className="text-sm font-semibold text-ink">Kesiapan wajib per tenant</h4>
        {data.tenant.length === 0 ? <p className="text-xs text-muted">Belum ada tenant yang memakai sumber ini.</p> : (
          <ul className="divide-y divide-hairline">
            {data.tenant.map((t) => (
              <li key={t.branch_code} className="flex items-center justify-between gap-3 py-2 text-xs">
                <span className="font-mono text-[11px] text-ink">{t.branch_code}</span>
                <label className="inline-flex items-center gap-2 text-muted">
                  <input type="checkbox" checked={t.kesiapan_wajib} disabled={sibuk === t.branch_code}
                    onChange={(e) => wajib(t, e.target.checked)}
                    className="h-4 w-4 rounded border-hairline accent-primary" />
                  {t.kesiapan_wajib ? 'Wajib aktif' : 'Tidak wajib'}
                </label>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
