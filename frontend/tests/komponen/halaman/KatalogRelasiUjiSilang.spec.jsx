// Tes bagian Relasi dan Uji silang di Katalog Data: notifikasi sukses aksi tulis dan galat yang tidak saling menimpa.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within, configure } from '@testing-library/react';
import toast, { Toaster } from 'react-hot-toast';
import { Route, Routes } from 'react-router-dom';
import KatalogDataTab from '../../../src/components/Admin/katalog/KatalogDataTab';
import { API, HttpResponse, http, rekam, server } from '../server.js';
import { renderDenganRouter } from '../bantu.jsx';

vi.setConfig({ testTimeout: 30_000 });
configure({ asyncUtilTimeout: 4000 });

afterEach(() => { toast.remove(); });

const SUMBER = { items: [{ id: 1, name: 'DB Utama', db_engine: 'postgresql', db_name: 'dms' }] };
const DATASET = { items: [
  { id: 10, kode: 'penjualan_unit_valid', nama: 'Penjualan unit valid' },
  { id: 11, kode: 'servis_selesai', nama: 'Servis selesai' },
] };

function tampilkan(rute) {
  server.use(http.get(`${API}/admin/kategori/sumber`, () => HttpResponse.json(SUMBER)));
  return renderDenganRouter(
    <Routes>
      <Route path="/admin/katalog-data" element={<><Toaster /><KatalogDataTab /></>} />
    </Routes>,
    { rute },
  );
}

describe('RelasiPanel: hapus relasi', () => {
  const RELASI = {
    id: 5, asal: 'penjualan', tujuan: 'cabang', pasangan_kolom: [{ asal: 'kode_cabang', tujuan: 'kode' }],
    kardinalitas: 'banyak_ke_satu', status: 'usulan', bukti: { persen_cocok: 99 }, galat: null,
  };

  function pasangRelasi() {
    server.use(
      http.get(`${API}/admin/katalog/sumber/1/relasi`, () => HttpResponse.json({ items: [RELASI] })),
      http.get(`${API}/admin/katalog/sumber/1/relasi/usulan`, () => HttpResponse.json({ items: [], dataset: [] })),
    );
  }

  it('menampilkan notifikasi sukses setelah relasi dihapus', async () => {
    pasangRelasi();
    const catatan = rekam('delete', '/admin/katalog/relasi/5', {});
    const { pengguna } = tampilkan('/admin/katalog-data?sumber=1&bagian=relasi');
    await pengguna.click(await screen.findByRole('button', { name: 'Hapus relasi penjualan ke cabang' }));
    const dialog = await screen.findByRole('dialog', { name: 'Hapus relasi' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Hapus' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(await screen.findByText('Relasi penjualan → cabang dihapus.')).toBeInTheDocument();
  });

  it('galat hapus ditampilkan sebagai notifikasi galat, bukan sukses', async () => {
    pasangRelasi();
    server.use(http.delete(`${API}/admin/katalog/relasi/5`, () => HttpResponse.json({ detail: 'Relasi dipakai metrik.' }, { status: 409 })));
    const { pengguna } = tampilkan('/admin/katalog-data?sumber=1&bagian=relasi');
    await pengguna.click(await screen.findByRole('button', { name: 'Hapus relasi penjualan ke cabang' }));
    const dialog = await screen.findByRole('dialog', { name: 'Hapus relasi' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Hapus' }));
    expect(await screen.findByText('Relasi dipakai metrik.')).toBeInTheDocument();
    expect(screen.queryByText('Relasi penjualan → cabang dihapus.')).not.toBeInTheDocument();
  });
});

describe('UjiSilangPanel: galat per aksi', () => {
  const URL_UJI = '/admin/katalog-data?sumber=1&bagian=uji-silang&dataset=10';
  const UJI = {
    metrik_nominal: 'omzet_unit',
    items: [{
      tahun: 2025, jumlah_dataset: 10, jumlah_pembanding: 10, selisih_jumlah: 0, nominal_dataset: 100,
      nominal_pembanding: 100, selisih_nominal: 0, status: 'cocok', sumber_pembanding: 'Laporan DMS', penjelasan: '',
    }],
  };
  const pasangDaftar = (galat = false) => server.use(http.get(`${API}/admin/katalog/sumber/1/dataset`, () => (
    galat ? HttpResponse.json({ detail: 'Daftar tidak tersedia.' }, { status: 500 }) : HttpResponse.json(DATASET)
  )));

  it('galat daftar dataset tidak terhapus saat uji silang berhasil dimuat sesudahnya', async () => {
    pasangDaftar(true);
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    server.use(http.get(`${API}/admin/katalog/dataset/10/uji-silang`, async () => { await tahan; return HttpResponse.json(UJI); }));
    tampilkan(URL_UJI);
    expect(await screen.findByText('Daftar tidak tersedia.')).toBeInTheDocument();
    lepas();
    expect(await screen.findByText('Laporan DMS')).toBeInTheDocument();
    expect(screen.getByText('Daftar tidak tersedia.')).toBeInTheDocument();
    expect(screen.getByText('Daftar dataset gagal dimuat')).toBeInTheDocument();
  });

  it('galat uji silang tidak dilabeli sebagai galat daftar, dan Coba lagi hanya memuat ulang uji silang', async () => {
    let daftarDiminta = 0;
    server.use(http.get(`${API}/admin/katalog/sumber/1/dataset`, () => { daftarDiminta += 1; return HttpResponse.json(DATASET); }));
    let ujiDiminta = 0;
    server.use(http.get(`${API}/admin/katalog/dataset/10/uji-silang`, () => {
      ujiDiminta += 1;
      return ujiDiminta === 1 ? HttpResponse.json({ detail: 'Uji silang macet.' }, { status: 500 }) : HttpResponse.json(UJI);
    }));
    const { pengguna } = tampilkan(URL_UJI);
    const galat = await screen.findByRole('alert');
    expect(within(galat).getByText('Uji silang gagal dimuat')).toBeInTheDocument();
    expect(within(galat).getByText('Uji silang macet.')).toBeInTheDocument();
    await pengguna.click(within(galat).getByRole('button', { name: /Coba lagi/ }));
    expect(await screen.findByText('Laporan DMS')).toBeInTheDocument();
    expect(screen.queryByText('Uji silang macet.')).not.toBeInTheDocument();
    expect(daftarDiminta).toBe(1);
  });

  it('Coba lagi pada galat daftar memuat ulang daftar dataset', async () => {
    let daftarDiminta = 0;
    server.use(http.get(`${API}/admin/katalog/sumber/1/dataset`, () => {
      daftarDiminta += 1;
      return daftarDiminta === 1 ? HttpResponse.json({ detail: 'Daftar tidak tersedia.' }, { status: 500 }) : HttpResponse.json(DATASET);
    }));
    server.use(http.get(`${API}/admin/katalog/dataset/10/uji-silang`, () => HttpResponse.json(UJI)));
    const { pengguna } = tampilkan(URL_UJI);
    const galat = await screen.findByRole('alert');
    expect(within(galat).getByText('Daftar dataset gagal dimuat')).toBeInTheDocument();
    await pengguna.click(within(galat).getByRole('button', { name: /Coba lagi/ }));
    await waitFor(() => expect(daftarDiminta).toBe(2));
    await waitFor(() => expect(screen.queryByText('Daftar tidak tersedia.')).not.toBeInTheDocument());
    expect(screen.getByRole('button', { name: /Pilih dataset|penjualan_unit_valid/ })).toBeEnabled();
  });

  it('galat uji silang dataset sebelumnya tidak tampil di dataset berikutnya', async () => {
    pasangDaftar();
    server.use(
      http.get(`${API}/admin/katalog/dataset/10/uji-silang`, () => HttpResponse.json({ detail: 'Uji silang macet.' }, { status: 500 })),
      http.get(`${API}/admin/katalog/dataset/11/uji-silang`, async () => {
        await new Promise((r) => setTimeout(r, 300));
        return HttpResponse.json(UJI);
      }),
    );
    const { pengguna } = tampilkan(URL_UJI);
    expect(await screen.findByText('Uji silang macet.')).toBeInTheDocument();
    await pengguna.click(await screen.findByRole('button', { name: /Dataset/ }));
    const daftar = await screen.findByRole('listbox');
    await pengguna.click(within(daftar).getByRole('option', { name: /servis_selesai/ }));
    await waitFor(() => expect(screen.queryByText('Uji silang macet.')).not.toBeInTheDocument());
  });

  it('galat simpan tampil di formulir, bukan di galat pemuatan, dan hapus yang berhasil memberi notifikasi', async () => {
    pasangDaftar();
    server.use(
      http.get(`${API}/admin/katalog/dataset/10/uji-silang`, () => HttpResponse.json(UJI)),
      http.post(`${API}/admin/katalog/dataset/10/uji-silang`, () => HttpResponse.json({ detail: 'Tahun tidak valid.' }, { status: 422 })),
    );
    const catatan = rekam('delete', '/admin/katalog/dataset/10/uji-silang/2025', {});
    const { pengguna } = tampilkan(URL_UJI);
    await screen.findByText('Laporan DMS');
    await pengguna.type(screen.getByLabelText('Jumlah di laporan'), '5');
    await pengguna.type(screen.getByLabelText('Sumber angka'), 'Laporan baru');
    await pengguna.click(screen.getByRole('button', { name: 'Hitung dan simpan' }));
    expect(await screen.findByText('Tahun tidak valid.')).toBeInTheDocument();
    expect(screen.queryByText('Uji silang gagal dimuat')).not.toBeInTheDocument();
    // Tabel tetap tampil: galat simpan tidak menyingkirkan data.
    expect(screen.getByText('Laporan DMS')).toBeInTheDocument();

    await pengguna.click(screen.getByRole('button', { name: 'Hapus uji silang 2025' }));
    const dialog = await screen.findByRole('dialog', { name: 'Hapus uji silang' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Hapus' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(await screen.findByText('Uji silang 2025 dihapus.')).toBeInTheDocument();
  });
});
