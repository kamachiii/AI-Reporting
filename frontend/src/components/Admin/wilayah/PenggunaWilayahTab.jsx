import { useCallback, useMemo, useState } from 'react';
import { Building2, Pencil, Plus, Search, ToggleLeft, ToggleRight } from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import { cabangTerpilih, wilayahAdmin } from '../../../utils/aksesAdmin';
import { requireList } from '../../../utils/resourceStore';
import useResource from '../../../hooks/useResource';
import ConfirmationDialog from '../common/ConfirmationDialog';
import PemilihData from '../common/PemilihData';
import ResourceError from '../common/ResourceError';
import PenggunaModal from './PenggunaModal';

const KARTU = 'rounded-xl border border-hairline bg-white shadow-kartu';
const KONTROL = 'rounded-lg border border-hairline bg-white px-3 py-2 text-sm shadow-kartu';
const KEPALA = 'whitespace-nowrap border-b border-hairline px-4 py-2.5 text-left text-[11px] font-medium uppercase tracking-wide text-muted';
const SEL = 'border-b border-hairline-soft px-4 py-2.5 align-middle';
// Array kosong bersama supaya useMemo di bawah tidak dihitung ulang tiap render.
const KOSONG = [];

async function muatPerusahaan(signal) {
  const hasil = await api.getPerusahaanRingkasan(signal);
  return requireList(hasil?.items);
}

async function muatWilayah(company, signal) {
  if (!company) return { pengguna: [], cabang: [], roles: [] };
  const [pengguna, cabang, roles] = await Promise.all([
    api.getPerusahaanPengguna(company, signal),
    api.getPerusahaanCabang(company, signal),
    api.getPerusahaanRoles(company, signal).catch(() => ({ items: [] })),
  ]);
  return {
    pengguna: requireList(pengguna?.items),
    cabang: requireList(cabang?.items),
    roles: Array.isArray(roles?.items) ? roles.items : [],
  };
}

export default function PenggunaWilayahTab({ user }) {
  const [perusahaanPilih, setPerusahaanPilih] = useState('');
  const [branch, setBranch] = useState('');
  const [cari, setCari] = useState('');
  const [modalBuka, setModalBuka] = useState(false);
  const [disunting, setDisunting] = useState(null);
  const [menyimpan, setMenyimpan] = useState(false);
  const [konfirmasi, setKonfirmasi] = useState(null);

  const sumberPerusahaan = useResource(muatPerusahaan);
  const perusahaan = sumberPerusahaan.data || KOSONG;
  const company = perusahaanPilih || perusahaan[0]?.code || '';

  const sumber = useResource(
    useCallback((signal) => muatWilayah(company, signal), [company]));
  const data = sumber.data;
  const daftar = data?.pengguna || KOSONG;
  const semuaCabang = data?.cabang || KOSONG;
  const roles = data?.roles || KOSONG;
  const wilayah = useMemo(() => wilayahAdmin(user, company), [user, company]);
  const cabang = useMemo(
    () => (company ? cabangTerpilih(user, company, semuaCabang) : KOSONG),
    [user, company, semuaCabang]);

  const tersaring = useMemo(() => {
    const kunci = cari.trim().toLowerCase();
    return daftar.filter((baris) => {
      if (branch && !(baris.branch_codes || []).includes(branch)) return false;
      if (!kunci) return true;
      return `${baris.username} ${baris.role_bisnis || ''}`.toLowerCase().includes(kunci);
    });
  }, [daftar, branch, cari]);

  const namaCabang = useCallback(
    (kode) => cabang.find((c) => c.code === kode)?.name || kode, [cabang]);

  const simpan = async (payload, pengguna) => {
    setMenyimpan(true);
    try {
      if (pengguna) await api.ubahPenggunaWilayah(pengguna.id, payload);
      else await api.buatPenggunaWilayah(payload);
      notify.success(pengguna ? 'Pengguna diperbarui.' : 'Pengguna dibuat.');
      setModalBuka(false);
      setDisunting(null);
      await sumber.reload();
    } finally {
      setMenyimpan(false);
    }
  };

  const ubahStatus = async (baris) => {
    try {
      await api.setStatusPenggunaWilayah(baris.id, {
        company_code: company, is_active: !baris.is_active,
      });
      notify.success(baris.is_active ? 'Pengguna dinonaktifkan.' : 'Pengguna diaktifkan.');
      await sumber.reload();
    } catch (error) {
      notify.error(error?.response?.data?.detail || 'Gagal mengubah status.');
    } finally {
      setKonfirmasi(null);
    }
  };

  if (sumber.error && !data) {
    return (
      <ResourceError
        message={sumber.error?.response?.data?.detail || 'Gagal memuat data wilayah.'}
        onRetry={sumber.reload}
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {perusahaan.length > 1 && (
          <div className="flex items-center gap-2 text-sm">
            <Building2 size={14} className="text-muted" aria-hidden="true" />
            <PemilihData
              label="Perusahaan"
              judul="Pilih perusahaan"
              nilai={company}
              pilihan={perusahaan.map((p) => ({ value: p.code, label: p.name, hint: p.code }))}
              onPilih={(nilai) => { setPerusahaanPilih(nilai); setBranch(''); }}
              cariPlaceholder="Cari nama atau kode perusahaan"
              cadangan="Pilih perusahaan…"
              kelasTombol="rounded-lg px-3 shadow-kartu"
              lebarDaftar="max-w-lg"
            />
          </div>
        )}
        {wilayah === null && cabang.length > 1 && (
          <div className="flex items-center gap-2 text-sm">
            <PemilihData
              label="Cabang"
              judul="Pilih cabang"
              nilai={branch}
              cadangan="Semua cabang"
              pilihan={[
                { value: '', label: 'Semua cabang' },
                ...cabang.map((c) => ({ value: c.code, label: c.name, hint: c.code })),
              ]}
              onPilih={setBranch}
              cariPlaceholder="Cari nama atau kode cabang"
              kelasTombol="rounded-lg px-3 shadow-kartu"
              lebarDaftar="max-w-md"
            />
          </div>
        )}
        <label className="relative flex min-w-[200px] flex-1 items-center sm:max-w-xs">
          <Search size={14} className="pointer-events-none absolute left-3 text-muted" aria-hidden="true" />
          <span className="sr-only">Cari pengguna</span>
          <input
            value={cari}
            onChange={(event) => setCari(event.target.value)}
            placeholder="Cari pengguna"
            className={`${KONTROL} w-full pl-8`}
          />
        </label>
        <button
          type="button"
          onClick={() => { setDisunting(null); setModalBuka(true); }}
          disabled={Boolean(company) && wilayah !== null && wilayah.length === 0}
          className="inline-flex items-center gap-2 rounded-lg bg-primary px-3 py-2 text-sm text-white hover:bg-primary-active focus-visible:ring-2 focus-visible:ring-primary/40"
        >
          <Plus size={14} aria-hidden="true" />
          Pengguna baru
        </button>
      </div>

      <div className={`${KARTU} relative overflow-x-auto`}>
        <table className="w-full text-sm">
          <thead>
            <tr>
              {['Username', 'Role', 'Cabang', 'Status', ''].map((judul, index) => (
                <th key={judul || index} scope="col" className={KEPALA}>
                  {judul || <span className="sr-only">Tindakan</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sumber.loading && (
              <tr><td colSpan={5} className="px-4 py-10 text-center text-sm text-muted">Memuat pengguna…</td></tr>
            )}
            {!sumber.loading && tersaring.map((baris) => (
              <tr key={baris.id} className={baris.is_active ? '' : 'opacity-60'}>
                <td className={SEL}>
                  <span className="font-medium text-ink">{baris.username}</span>
                  {baris.id === user?.user_id && (
                    <span className="ml-2 rounded-full bg-primary/10 px-2 py-0.5 text-[11px] text-primary">Anda</span>
                  )}
                </td>
                <td className={`${SEL} text-muted`}>{baris.role_bisnis || 'pengguna'}</td>
                <td className={`${SEL} text-muted`}>
                  {(baris.branch_codes || []).length
                    ? (baris.branch_codes || []).map(namaCabang).join(', ')
                    : 'seluruh perusahaan'}
                </td>
                <td className={SEL}>
                  <span className={`inline-flex items-center gap-1.5 text-xs ${baris.is_active ? 'text-success' : 'text-muted'}`}>
                    {baris.is_active ? 'Aktif' : 'Nonaktif'}
                  </span>
                </td>
                <td className={`${SEL} text-right`}>
                  <div className="flex items-center justify-end gap-1">
                    <button
                      type="button"
                      onClick={() => { setDisunting(baris); setModalBuka(true); }}
                      aria-label={`Ubah ${baris.username}`}
                      className="rounded p-2 text-muted hover:bg-surface-soft hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40"
                    >
                      <Pencil size={14} aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setKonfirmasi(baris)}
                      disabled={baris.id === user?.user_id}
                      aria-label={`${baris.is_active ? 'Nonaktifkan' : 'Aktifkan'} ${baris.username}`}
                      title={baris.id === user?.user_id ? 'Tidak dapat mengubah status akun sendiri' : undefined}
                      className="rounded p-2 text-muted hover:bg-surface-soft hover:text-ink disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-primary/40"
                    >
                      {baris.is_active
                        ? <ToggleRight size={15} aria-hidden="true" />
                        : <ToggleLeft size={15} aria-hidden="true" />}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {!sumber.loading && !tersaring.length && (
              <tr>
                <td colSpan={5} className="px-4 py-10 text-center text-sm text-muted">
                  Tidak ada pengguna yang cocok.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-muted">
        Menghapus akun permanen hanya dapat dilakukan admin sistem. Di sini akun
        dinonaktifkan supaya riwayat percakapan dan jejak auditnya tetap utuh.
      </p>

      <PenggunaModal
        key={`${company}:${disunting?.id ?? 'baru'}`}
        isOpen={modalBuka}
        onClose={() => { setModalBuka(false); setDisunting(null); }}
        onSave={simpan}
        pengguna={disunting}
        company={company}
        cabang={cabang}
        roles={roles}
        user={user}
        isSaving={menyimpan}
      />

      <ConfirmationDialog
        isOpen={Boolean(konfirmasi)}
        onClose={() => setKonfirmasi(null)}
        onConfirm={() => konfirmasi && ubahStatus(konfirmasi)}
        title={konfirmasi?.is_active ? 'Nonaktifkan pengguna' : 'Aktifkan pengguna'}
        message={konfirmasi
          ? (konfirmasi.is_active
            ? `${konfirmasi.username} tidak akan bisa masuk lagi, tetapi riwayat percakapannya tetap tersimpan.`
            : `${konfirmasi.username} akan bisa masuk kembali dengan sandi lamanya.`)
          : ''}
        confirmText={konfirmasi?.is_active ? 'Nonaktifkan' : 'Aktifkan'}
        confirmVariant={konfirmasi?.is_active ? 'danger' : 'primary'}
      />
    </div>
  );
}
