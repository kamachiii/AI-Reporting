import { useMemo } from 'react';
import { AlertTriangle, ArrowRight, CalendarClock } from 'lucide-react';

import { formatBiayaRingkas, formatQuotaUSD } from '../../../utils/aiQuotaFormat';
import {
  persenPakai, ringkasTenant, sisaHari, tingkatPakai, URUTAN_STATUS,
} from '../../../utils/aiQuotaOverview';
import { gridKartuAngka } from '../../../utils/adminUi';
import KartuAngka from '../common/KartuAngka';
import TabelGeser from '../common/TabelGeser';

const PERIOD_LABELS = { daily: 'Harian', weekly: 'Mingguan', monthly: 'Bulanan' };
const STATE_META = {
  active: { label: 'Aktif', bar: 'bg-success', text: 'text-success' },
  grace: { label: 'Masa tenggang', bar: 'bg-warning', text: 'text-warning' },
  scheduled: { label: 'Terjadwal', bar: 'bg-muted-soft', text: 'text-muted' },
  expired: { label: 'Berakhir', bar: 'bg-error', text: 'text-error' },
  suspended: { label: 'Ditangguhkan', bar: 'bg-error/70', text: 'text-error' },
};
const LEVEL_META = {
  aman: { bar: 'bg-primary', label: null },
  waspada: { bar: 'bg-warning', label: 'Mendekati batas' },
  kritis: { bar: 'bg-error', label: 'Hampir habis' },
  penuh: { bar: 'bg-error', label: 'Batas tercapai' },
  'tanpa-batas': { bar: 'bg-primary', label: null },
};

const angka = (nilai) => {
  if (nilai === null || nilai === undefined || nilai === '') return '—';
  const teks = String(nilai).trim();
  if (/^-?\d+$/.test(teks)) return new Intl.NumberFormat('id-ID').format(BigInt(teks));
  const n = Number(teks);
  return Number.isFinite(n) ? new Intl.NumberFormat('id-ID', { maximumFractionDigits: 0 }).format(n) : '—';
};
const kompak = (nilai) => new Intl.NumberFormat('id-ID', { notation: 'compact', maximumFractionDigits: 1 }).format(Number(nilai || 0));
const persenTeks = (nilai) => (nilai === null ? '—' : `${nilai < 1 && nilai > 0 ? '<1' : Math.round(nilai)}%`);

function tanggal(nilai, zona) {
  if (!nilai) return null;
  const d = new Date(nilai);
  if (!Number.isFinite(d.getTime())) return null;
  try {
    return new Intl.DateTimeFormat('id-ID', { timeZone: zona || 'Asia/Jakarta', dateStyle: 'medium' }).format(d);
  } catch {
    return new Intl.DateTimeFormat('id-ID', { dateStyle: 'medium' }).format(d);
  }
}

function hariTeks(hari) {
  if (hari === null) return 'Tanpa tanggal berakhir';
  if (hari > 1) return `${hari} hari lagi`;
  if (hari === 1) return 'Besok';
  if (hari === 0) return 'Berakhir hari ini';
  return `Berakhir ${Math.abs(hari)} hari lalu`;
}

function Kartu({ judul, deskripsi, children, className = '' }) {
  return (
    <section className={`min-w-0 rounded-xl border border-hairline bg-surface p-5 ${className}`}>
      <h3 className="text-sm font-semibold text-ink">{judul}</h3>
      {deskripsi && <p className="mt-1 text-[11px] leading-relaxed text-muted">{deskripsi}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

// Satu baris batang: nama di kiri, batang tipis beralas, angka langsung di
// kanan. Angkanya dilabeli langsung, bukan hanya lewat warna.
function BarisBatang({ nama, induk, persen, level, kanan, tanda, judul }) {
  const meta = LEVEL_META[level] || LEVEL_META.aman;
  return (
    <li className="grid grid-cols-[minmax(0,9rem)_minmax(0,1fr)] items-center gap-x-3 gap-y-1 sm:grid-cols-[minmax(0,11rem)_minmax(0,1fr)_minmax(0,9.5rem)]" title={judul}>
      <div className="min-w-0">
        <p className="truncate text-xs font-medium text-ink">{nama}</p>
        <p className="truncate text-[10px] text-muted">{induk}</p>
      </div>
      <div className="relative h-2 min-w-0 rounded-full bg-surface-soft" role="img" aria-label={judul}>
        {persen !== null && (
          <div className={`h-full rounded-full ${meta.bar}`} style={{ width: `${Math.min(100, Math.max(persen > 0 ? 1.5 : 0, persen))}%` }} />
        )}
        {tanda !== undefined && tanda !== null && (
          <span aria-hidden="true" className="absolute top-1/2 h-4 w-0.5 -translate-y-1/2 rounded bg-ink/60" style={{ left: `${Math.min(100, tanda)}%` }} />
        )}
      </div>
      <p className="col-span-2 text-right font-mono text-[11px] tabular-nums text-body sm:col-span-1">
        {kanan}
        {meta.label && <span className="ml-1.5 font-sans font-medium text-ink">· {meta.label}</span>}
      </p>
    </li>
  );
}

export default function RingkasanKuota({ tenants, onKelola, sekarang = new Date() }) {
  const ringkas = useMemo(() => ringkasTenant(tenants), [tenants]);

  const baris = useMemo(() => tenants.map((tenant) => {
    const persenToken = persenPakai(tenant.tokens_used, tenant.daily_token_quota);
    const persenSiklus = persenPakai(tenant.cycle_cost_usd, tenant.daily_cost_quota_usd);
    const persenBulan = persenPakai(tenant.monthly_cost_usd, tenant.monthly_cost_quota_usd);
    return {
      tenant,
      persenToken,
      levelToken: tingkatPakai(persenToken),
      persenSiklus,
      persenBulan,
      levelBulan: tingkatPakai(persenBulan),
      hari: sisaHari(tenant.subscription_ends_at, sekarang),
    };
  }), [tenants, sekarang]);

  const urutToken = useMemo(() => [...baris].sort((a, b) => (b.persenToken ?? -1) - (a.persenToken ?? -1)
    || Number(b.tenant.tokens_used || 0) - Number(a.tenant.tokens_used || 0)), [baris]);
  const maksBiaya = useMemo(() => Math.max(
    0, ...baris.map((item) => Number(item.tenant.monthly_cost_usd || 0)),
  ), [baris]);
  const urutBiaya = useMemo(() => [...baris].sort((a, b) => Number(b.tenant.monthly_cost_usd || 0) - Number(a.tenant.monthly_cost_usd || 0)), [baris]);
  const urutLangganan = useMemo(() => [...baris].sort((a, b) => {
    if (a.hari === null && b.hari === null) return 0;
    if (a.hari === null) return 1;
    if (b.hari === null) return -1;
    return a.hari - b.hari;
  }), [baris]);

  const perhatian = useMemo(() => baris.flatMap(({ tenant, persenToken, levelToken, persenSiklus, persenBulan }) => {
    const nama = tenant.branch_name || tenant.branch_code;
    const state = tenant.subscription_state || 'active';
    const daftar = [];
    if (state !== 'active') daftar.push({ tenant, nama, teks: `Langganan ${(STATE_META[state]?.label || state).toLowerCase()}`, berat: true });
    const tambah = (persen, level, teks) => {
      if (['waspada', 'kritis', 'penuh'].includes(level)) {
        daftar.push({ tenant, nama, teks: `${teks} ${persenTeks(persen)} dari batas`, berat: level !== 'waspada' });
      }
    };
    tambah(persenToken, levelToken, 'Token');
    tambah(persenSiklus, tingkatPakai(persenSiklus), 'Biaya periode');
    tambah(persenBulan, tingkatPakai(persenBulan), 'Biaya bulan');
    return daftar;
  }), [baris]);

  if (!tenants.length) {
    return (
      <section className="rounded-xl border border-dashed border-hairline bg-surface px-5 py-10 text-center">
        <h3 className="font-serif text-xl text-ink">Tidak ada cabang dalam cakupan ini</h3>
        <p className="mt-2 text-sm text-muted">Ubah pilihan perusahaan atau cabang di atas untuk melihat kuota dan langganan.</p>
      </section>
    );
  }

  const ukuranStatus = URUTAN_STATUS.filter((kunci) => ringkas.status[kunci] > 0);
  const tanpaBiaya = ringkas.tanpaBiayaSiklus + ringkas.tanpaBiayaBulan;

  return (
    <div className="space-y-4">
      {/* Empat kartu: dua kolom lalu satu baris penuh, tidak menyisakan satu kartu sendirian. */}
      <div className={`${gridKartuAngka} lg:grid-cols-4`}>
        <KartuAngka label="Cabang dalam cakupan" nilai={angka(ringkas.jumlah)}
          catatan={`${angka(ringkas.status.active)} aktif · ${angka(ringkas.bermasalah)} perlu perhatian`} />
        <KartuAngka label="Token periode ini" nilai={angka(ringkas.tokenTerpakai)}
          catatan={ringkas.persenToken === null
            ? 'Tidak ada cabang dengan kuota token'
            : `${persenTeks(ringkas.persenToken)} dari kuota ${angka(ringkas.tokenKuota)} (${ringkas.cabangBerkuotaToken} cabang berkuota)`} />
        <KartuAngka label="Biaya periode ini" nilai={formatBiayaRingkas(ringkas.biayaSiklusUsd) ?? 'Belum tersedia'} judul={`Persis: ${formatQuotaUSD(ringkas.biayaSiklusUsd)}`} catatan="Estimasi tarif tercatat" />
        <KartuAngka label="Biaya bulan ini" nilai={formatBiayaRingkas(ringkas.biayaBulanUsd) ?? 'Belum tersedia'} judul={`Persis: ${formatQuotaUSD(ringkas.biayaBulanUsd)}`}
          nada={ringkas.mendekatiBatas ? 'awas' : 'netral'}
          catatan={ringkas.mendekatiBatas ? `${ringkas.mendekatiBatas} cabang mendekati batas` : 'Tidak ada cabang mendekati batas'} />
      </div>

      {tanpaBiaya > 0 && (
        <div role="note" className="flex gap-2 rounded-md border border-warning/40 bg-warning/10 px-3 py-2.5 text-sm text-body">
          <AlertTriangle size={17} aria-hidden="true" className="mt-0.5 shrink-0 text-ink" />
          <p>Total biaya belum lengkap: {angka(ringkas.tanpaBiayaSiklus)} panggilan pada periode ini dan {angka(ringkas.tanpaBiayaBulan)} panggilan bulan ini belum memiliki biaya terhitung.</p>
        </div>
      )}

      {/* Yang perlu ditindak lebih dulu, langsung dengan tombol Kelola; grafik perbandingan dibuka bila perlu. */}
      <section aria-labelledby="kuota-perhatian" className="min-w-0 rounded-xl border border-hairline bg-surface p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 id="kuota-perhatian" className="text-sm font-semibold text-ink">Perlu perhatian</h3>
          <span className="text-xs tabular-nums text-muted">{perhatian.length ? `${angka(perhatian.length)} hal` : 'Semua aman'}</span>
        </div>
        {perhatian.length ? (
          <ul className="mt-3 divide-y divide-hairline-soft">
            {perhatian.map((item, indeks) => (
              <li key={`${item.tenant.branch_code}-${indeks}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-xs">
                <AlertTriangle size={13} aria-hidden="true" className={`shrink-0 ${item.berat ? 'text-error' : 'text-warning'}`} />
                <span className="min-w-0 flex-1 text-body"><span className="font-medium text-ink">{item.nama}</span> · {item.teks}</span>
                <button type="button" onClick={() => onKelola(item.tenant.branch_code)} aria-label={`Kelola ${item.nama}`}
                  className="inline-flex min-h-9 items-center rounded-md px-2 font-medium text-primary hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-primary/40">Kelola</button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-xs text-muted">Tidak ada langganan bermasalah dan tidak ada cabang yang mendekati batas pemakaian.</p>
        )}
      </section>

      <section className="min-w-0 rounded-xl border border-hairline bg-surface">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold text-ink">Rincian kuota dan langganan per cabang</h3>
            <p className="mt-0.5 text-[11px] text-muted">Semua cabang dalam cakupan. Pilih Kelola untuk mengubah kuota, jadwal reset, atau masa langganan.</p>
          </div>
          <span className="text-xs tabular-nums text-muted">{baris.length} cabang</span>
        </header>
        <TabelGeser>
          <table className="w-full min-w-215 border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-hairline bg-surface-soft text-[11px] uppercase tracking-wide text-muted">
                <th scope="col" className="px-5 py-2.5 font-medium">Cabang</th>
                <th scope="col" className="px-3 py-2.5 font-medium">Status AI</th>
                <th scope="col" className="px-3 py-2.5 font-medium">Token periode ini</th>
                <th scope="col" className="px-3 py-2.5 font-medium">Biaya periode ini</th>
                <th scope="col" className="px-3 py-2.5 font-medium">Biaya bulan ini</th>
                <th scope="col" className="px-3 py-2.5 font-medium">Reset</th>
                <th scope="col" className="px-3 py-2.5 font-medium">Langganan</th>
                <th scope="col" className="px-5 py-2.5 text-right font-medium"><span className="sr-only">Aksi</span></th>
              </tr>
            </thead>
            <tbody>
              {baris.map(({ tenant, persenToken, levelToken, persenSiklus, persenBulan, hari }) => {
                const state = tenant.subscription_state || 'active';
                const meta = STATE_META[state] || STATE_META.active;
                const akhir = tanggal(tenant.subscription_ends_at, tenant.quota_timezone);
                const mulai = tanggal(tenant.subscription_starts_at, tenant.quota_timezone);
                return (
                  <tr key={tenant.branch_code} className="border-b border-hairline-soft align-top last:border-b-0 hover:bg-canvas/50">
                    <td className="px-5 py-3">
                      <p className="font-medium text-ink">{tenant.branch_name || tenant.branch_code}</p>
                      <p className="mt-0.5 text-[11px] text-muted">{tenant.company_name || 'Tanpa perusahaan'}</p>
                      <p className="font-mono text-[10px] text-muted">{tenant.branch_code}{tenant.is_active === false ? ' · pemetaan dijeda' : ''}</p>
                    </td>
                    <td className="px-3 py-3">
                      <span className={`inline-flex items-center gap-1.5 font-medium ${meta.text}`}>
                        <span aria-hidden="true" className={`size-2 rounded-full ${meta.bar}`} />{meta.label}
                      </span>
                    </td>
                    <td className="px-3 py-3">
                      <p className="font-mono tabular-nums text-ink">{angka(tenant.tokens_used)}</p>
                      <p className="mt-0.5 text-[11px] text-muted">
                        {persenToken === null ? 'Tanpa batas token' : `dari ${angka(tenant.daily_token_quota)} (${persenTeks(persenToken)})`}
                        {LEVEL_META[levelToken]?.label && <span className="font-medium text-ink"> · {LEVEL_META[levelToken].label}</span>}
                      </p>
                      {persenToken !== null && (
                        <div className="mt-1.5 h-1.5 w-28 overflow-hidden rounded-full bg-surface-soft" aria-hidden="true">
                          <div className={`h-full rounded-full ${LEVEL_META[levelToken].bar}`} style={{ width: `${Math.min(100, persenToken)}%` }} />
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-3">
                      <p className="font-mono tabular-nums text-ink">{formatQuotaUSD(tenant.cycle_cost_usd)}</p>
                      <p className="mt-0.5 text-[11px] text-muted">{persenSiklus === null ? 'Tanpa batas' : `batas ${formatQuotaUSD(tenant.daily_cost_quota_usd)} (${persenTeks(persenSiklus)})`}</p>
                    </td>
                    <td className="px-3 py-3">
                      <p className="font-mono tabular-nums text-ink">{formatQuotaUSD(tenant.monthly_cost_usd)}</p>
                      <p className="mt-0.5 text-[11px] text-muted">{persenBulan === null ? 'Tanpa batas' : `batas ${formatQuotaUSD(tenant.monthly_cost_quota_usd)} (${persenTeks(persenBulan)})`}</p>
                    </td>
                    <td className="px-3 py-3 text-muted">
                      <p className="text-ink">{PERIOD_LABELS[tenant.quota_period] || 'Harian'}</p>
                      <p className="mt-0.5 font-mono text-[11px]">{tenant.quota_reset_time || '00:00'} · {tenant.quota_timezone || 'Asia/Jakarta'}</p>
                    </td>
                    <td className="px-3 py-3 text-muted">
                      <p className="inline-flex items-center gap-1.5 text-ink"><CalendarClock size={12} aria-hidden="true" />{hariTeks(hari)}</p>
                      <p className="mt-0.5 text-[11px]">
                        {mulai ? `Mulai ${mulai}` : 'Tanpa tanggal mulai'}{akhir ? ` · berakhir ${akhir}` : ''}
                      </p>
                      <p className="text-[11px]">Tenggang {angka(tenant.subscription_grace_days || 0)} hari{tenant.subscription_suspended ? ' · ditangguhkan' : ''}</p>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <button type="button" onClick={() => onKelola(tenant.branch_code)} aria-label={`Kelola kuota ${tenant.branch_name || tenant.branch_code}`}
                        className="inline-flex items-center gap-1.5 rounded-md border border-hairline px-2.5 py-1.5 text-xs font-medium text-ink transition-colors hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40">
                        Kelola <ArrowRight size={12} aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </TabelGeser>
      </section>

      <details className="group rounded-xl border border-hairline bg-surface">
        <summary className="flex min-h-11 cursor-pointer items-center gap-2 px-5 py-3 text-sm font-semibold text-ink focus-visible:ring-2 focus-visible:ring-primary/40">
          <span className="transition-transform group-open:rotate-90" aria-hidden="true">›</span>
          Bandingkan antarcabang
          <span className="text-xs font-normal text-muted">status, masa langganan, token, dan biaya</span>
        </summary>
        <div className="space-y-4 border-t border-hairline p-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <Kartu judul="Status langganan AI" deskripsi="Jumlah cabang per status. Langganan yang tidak aktif memblokir permintaan AI baru.">
          <div className="flex h-3 gap-0.5 overflow-hidden rounded-full" role="img"
            aria-label={ukuranStatus.map((kunci) => `${STATE_META[kunci].label} ${ringkas.status[kunci]}`).join(', ')}>
            {ukuranStatus.map((kunci) => (
              <div key={kunci} className={STATE_META[kunci].bar} style={{ flexGrow: ringkas.status[kunci], flexBasis: 0 }}
                title={`${STATE_META[kunci].label}: ${ringkas.status[kunci]} cabang`} />
            ))}
          </div>
          <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 xl:grid-cols-3">
            {URUTAN_STATUS.map((kunci) => (
              <div key={kunci} className="flex items-start justify-between gap-2 text-xs">
                <dt className="inline-flex min-w-0 items-start gap-1.5 leading-snug text-muted">
                  <span aria-hidden="true" className={`mt-1 size-2 shrink-0 rounded-sm ${STATE_META[kunci].bar}`} />
                  <span className="min-w-0">{STATE_META[kunci].label}</span>
                </dt>
                <dd className="font-mono tabular-nums text-ink">{ringkas.status[kunci]}</dd>
              </div>
            ))}
          </dl>
        </Kartu>

        <Kartu judul="Masa langganan per cabang" deskripsi="Diurutkan dari yang paling dekat berakhir. Batang menunjukkan sisa waktu hingga 90 hari.">
          {urutLangganan.every((item) => item.hari === null) && (
            <p className="rounded-md border border-hairline bg-surface-soft px-3 py-3 text-xs leading-relaxed text-muted">
              Belum ada cabang dengan tanggal berakhir. Semua langganan berjalan tanpa batas waktu; atur tanggal lewat Kelola &gt; Langganan AI.
            </p>
          )}
          <ul className="space-y-3">
            {urutLangganan.filter((item) => item.hari !== null).slice(0, 8).map(({ tenant, hari }) => {
              const state = tenant.subscription_state || 'active';
              const persen = hari === null ? null : Math.max(0, Math.min(100, hari / 90 * 100));
              return (
                <BarisBatang
                  key={tenant.branch_code}
                  nama={tenant.branch_name || tenant.branch_code}
                  induk={tenant.company_name || 'Tanpa perusahaan'}
                  persen={persen}
                  level={state === 'active' && (hari === null || hari > 14) ? 'aman' : hari !== null && hari <= 0 ? 'penuh' : 'waspada'}
                  kanan={hari === null ? 'Tanpa batas waktu' : hariTeks(hari)}
                  judul={`${tenant.branch_name || tenant.branch_code}: ${STATE_META[state]?.label || state}${tenant.subscription_ends_at ? `, berakhir ${tanggal(tenant.subscription_ends_at, tenant.quota_timezone)}` : ''}${tenant.subscription_grace_days ? `, tenggang ${tenant.subscription_grace_days} hari` : ''}`}
                />
              );
            })}
          </ul>
          {urutLangganan.some((item) => item.hari === null) && urutLangganan.some((item) => item.hari !== null) && (
            <p className="mt-3 text-[11px] text-muted">{urutLangganan.filter((item) => item.hari === null).length} cabang lain tanpa tanggal berakhir.</p>
          )}
        </Kartu>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Kartu judul="Token terhadap kuota per cabang" deskripsi="Persentase pemakaian pada periode berjalan. Cabang tanpa kuota token tidak dibandingkan.">
          <ul className="space-y-3">
            {urutToken.slice(0, 8).map(({ tenant, persenToken, levelToken }) => (
              <BarisBatang
                key={tenant.branch_code}
                nama={tenant.branch_name || tenant.branch_code}
                induk={tenant.company_name || 'Tanpa perusahaan'}
                persen={persenToken}
                level={levelToken}
                kanan={persenToken === null
                  ? `${kompak(tenant.tokens_used)} · tanpa batas`
                  : `${kompak(tenant.tokens_used)} / ${kompak(tenant.daily_token_quota)} (${persenTeks(persenToken)})`}
                judul={`${tenant.branch_name || tenant.branch_code}: ${angka(tenant.tokens_used)} token${persenToken === null ? ', tanpa kuota token' : ` dari ${angka(tenant.daily_token_quota)}`}`}
              />
            ))}
          </ul>
          {urutToken.length > 8 && <p className="mt-3 text-[11px] text-muted">Menampilkan 8 dari {urutToken.length} cabang. Daftar lengkap ada di tabel di bawah.</p>}
        </Kartu>

        <Kartu judul="Biaya bulan ini per cabang" deskripsi="Batang diskalakan terhadap cabang dengan biaya tertinggi. Garis tegak menandai batas biaya bulanan bila ada.">
          <ul className="space-y-3">
            {urutBiaya.slice(0, 8).map(({ tenant, persenBulan, levelBulan }) => {
              const biaya = Number(tenant.monthly_cost_usd || 0);
              const batas = Number(tenant.monthly_cost_quota_usd);
              const skala = Math.max(maksBiaya, Number.isFinite(batas) ? batas : 0) || 1;
              return (
                <BarisBatang
                  key={tenant.branch_code}
                  nama={tenant.branch_name || tenant.branch_code}
                  induk={tenant.company_name || 'Tanpa perusahaan'}
                  persen={biaya / skala * 100}
                  level={levelBulan === 'tanpa-batas' ? 'aman' : levelBulan}
                  tanda={Number.isFinite(batas) && batas > 0 ? batas / skala * 100 : null}
                  kanan={`${formatQuotaUSD(tenant.monthly_cost_usd)}${persenBulan === null ? '' : ` (${persenTeks(persenBulan)})`}`}
                  judul={`${tenant.branch_name || tenant.branch_code}: ${formatQuotaUSD(tenant.monthly_cost_usd)} bulan ini${persenBulan === null ? ', tanpa batas biaya bulanan' : `, batas ${formatQuotaUSD(tenant.monthly_cost_quota_usd)}`}`}
                />
              );
            })}
          </ul>
          {urutBiaya.length > 8 && <p className="mt-3 text-[11px] text-muted">Menampilkan 8 dari {urutBiaya.length} cabang. Daftar lengkap ada di tabel di bawah.</p>}
        </Kartu>
      </div>
        </div>
      </details>
    </div>
  );
}
