import { useCallback, useMemo, useState } from 'react';
import { Building2, RefreshCw } from 'lucide-react';

import { api } from '../../../services/api';
import { cabangTerpilih, labelTingkat, wilayahAdmin } from '../../../utils/aksesAdmin';
import { requireList } from '../../../utils/resourceStore';
import useResource from '../../../hooks/useResource';
import ResourceError from '../common/ResourceError';

const LABEL = 'text-[11px] font-medium uppercase tracking-wide text-muted';
const KARTU = 'rounded-xl border border-hairline bg-white p-5 shadow-kartu';
const KONTROL = 'rounded-lg border border-hairline bg-white px-3 py-2 text-sm shadow-kartu';

const PERIODE = [
  ['today', 'Hari ini'],
  ['month', 'Bulan ini'],
  ['year', 'Tahun ini'],
  ['all', 'Semua'],
];

const angka = new Intl.NumberFormat('id-ID');
// Array kosong bersama: `data || []` membuat referensi baru setiap render dan
// membuat useMemo di bawah dihitung ulang tanpa alasan.
const KOSONG = [];

async function muatPerusahaan(signal) {
  const hasil = await api.getPerusahaanRingkasan(signal);
  return requireList(hasil?.items);
}

async function muatCabang(company, signal) {
  if (!company) return [];
  const hasil = await api.getPerusahaanCabang(company, signal);
  return requireList(hasil?.items);
}

async function muatRingkasan(company, period, branch, signal) {
  if (!company) return null;
  return api.getDashboardWilayah(
    { company_code: company, period, ...(branch ? { branch_code: branch } : {}) }, signal);
}

export default function DashboardWilayah({ user }) {
  const [perusahaanPilih, setPerusahaanPilih] = useState('');
  const [branchPilih, setBranchPilih] = useState('');
  const [period, setPeriod] = useState('month');

  const sumberPerusahaan = useResource(muatPerusahaan);
  const perusahaan = sumberPerusahaan.data || KOSONG;
  const company = perusahaanPilih || perusahaan[0]?.code || '';

  const sumberCabang = useResource(
    useCallback((signal) => muatCabang(company, signal), [company]));
  const semuaCabang = sumberCabang.data || KOSONG;
  // Server sudah menyaring ke wilayah admin; saringan di sini menjaga pilihan
  // tidak menampilkan cabang di luar wewenang.
  const cabang = useMemo(
    () => (company ? cabangTerpilih(user, company, semuaCabang) : KOSONG),
    [user, company, semuaCabang]);
  // Pilihan cabang lama bisa tidak berlaku setelah perusahaan berganti.
  const branch = cabang.some((c) => c.code === branchPilih) ? branchPilih : '';

  const sumber = useResource(useCallback(
    (signal) => muatRingkasan(company, period, branch, signal), [company, period, branch]));
  const data = sumber.data;

  const aktivitas = data?.aktivitas || {};
  const pemakaian = data?.pemakaian || {};
  const perCabang = data?.per_cabang || KOSONG;
  const kuota = data?.kuota || KOSONG;
  const wilayah = useMemo(() => wilayahAdmin(user, company), [user, company]);

  if (sumber.error && !data) {
    return (
      <ResourceError
        message={sumber.error?.response?.data?.detail || 'Gagal memuat ringkasan wilayah.'}
        onRetry={sumber.reload}
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {perusahaan.length > 1 && (
          <label className="flex items-center gap-2 text-sm">
            <Building2 size={14} className="text-muted" aria-hidden="true" />
            <span className="sr-only">Perusahaan</span>
            <select
              value={company}
              onChange={(event) => { setPerusahaanPilih(event.target.value); setBranchPilih(''); }}
              className={KONTROL}
            >
              {perusahaan.map((p) => (
                <option key={p.code} value={p.code}>{p.name}</option>
              ))}
            </select>
          </label>
        )}
        {/* Admin cabang tidak mendapat pemilih cabang: wilayahnya sudah pasti. */}
        {wilayah === null && cabang.length > 1 && (
          <label className="flex items-center gap-2 text-sm">
            <span className="sr-only">Cabang</span>
            <select
              value={branch}
              onChange={(event) => setBranchPilih(event.target.value)}
              className={KONTROL}
            >
              <option value="">Semua cabang</option>
              {cabang.map((c) => (
                <option key={c.code} value={c.code}>{c.name}</option>
              ))}
            </select>
          </label>
        )}
        {wilayah !== null && (
          <span className="inline-flex items-center gap-1 rounded-full border border-primary/30 bg-primary/5 px-2.5 py-1 text-[11px] font-medium text-primary">
            {labelTingkat(user)} · {wilayah.join(', ')}
          </span>
        )}
        <label className="flex items-center gap-2 text-sm">
          <span className="sr-only">Periode</span>
          <select
            value={period}
            onChange={(event) => setPeriod(event.target.value)}
            className={KONTROL}
          >
            {PERIODE.map(([kode, label]) => (
              <option key={kode} value={kode}>{label}</option>
            ))}
          </select>
        </label>
        <button
          type="button"
          onClick={sumber.reload}
          disabled={sumber.loading}
          className="inline-flex items-center gap-2 rounded-lg border border-hairline bg-white px-3 py-2 text-sm shadow-kartu focus-visible:ring-2 focus-visible:ring-primary/40"
        >
          <RefreshCw size={14} className={sumber.loading ? 'animate-spin' : ''} aria-hidden="true" />
          Segarkan
        </button>
      </div>

      <p className="text-xs text-muted">
        {PERIODE.find(([kode]) => kode === period)?.[1] || period}
        {data?.branch_codes?.length ? ` · ${data.branch_codes.length} cabang` : ''}
        {' · '}angka dihitung hanya untuk cabang dalam wilayah Anda.
      </p>

      {data?.pesan ? (
        <div className={KARTU}><p className="text-sm text-muted">{data.pesan}</p></div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <section className={KARTU}>
              <p className={LABEL}>Aktivitas tercatat</p>
              <p className="mt-1 font-serif text-2xl text-ink">{angka.format(aktivitas.total || 0)}</p>
              <p className="mt-1 text-xs text-muted">
                {angka.format(aktivitas.sukses || 0)} sukses · {angka.format(aktivitas.gagal || 0)} gagal
              </p>
            </section>
            <section className={KARTU}>
              <p className={LABEL}>Pemakaian AI</p>
              <p className="mt-1 font-serif text-2xl text-ink">{angka.format(pemakaian.token || 0)}</p>
              <p className="mt-1 text-xs text-muted">
                token dari {angka.format(pemakaian.panggilan || 0)} panggilan
              </p>
            </section>
          </div>

          <section className={KARTU}>
            <h3 className="text-sm font-semibold text-ink">Pemakaian per cabang</h3>
            <div className="relative mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-muted">
                  <tr>
                    {['Cabang', 'Panggilan', 'Token', 'Kuota harian'].map((judul) => (
                      <th key={judul} className="whitespace-nowrap border-b border-hairline px-3 py-2 font-medium">
                        {judul}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {perCabang.map((baris) => {
                    const batas = kuota.find((k) => k.branch_code === baris.branch_code)?.daily_token_quota;
                    return (
                      <tr key={baris.branch_code} className="border-b border-hairline-soft font-mono tabular-nums">
                        <td className="px-3 py-2.5 font-sans">{baris.nama}</td>
                        <td className="px-3 py-2.5">{angka.format(baris.panggilan)}</td>
                        <td className="px-3 py-2.5">{angka.format(baris.token)}</td>
                        <td className="px-3 py-2.5">{batas ? angka.format(batas) : 'tidak dibatasi'}</td>
                      </tr>
                    );
                  })}
                  {!perCabang.length && (
                    <tr>
                      <td colSpan={4} className="px-3 py-6 text-center text-muted">
                        {sumber.loading ? 'Memuat…' : 'Belum ada pemakaian tercatat pada periode ini.'}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
