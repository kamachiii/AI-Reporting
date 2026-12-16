// Kategori Akses: muat ulang tidak membongkar halaman, dialog punya nama aksesibel, tombol tutup memakai
// TombolTutupModal. Perilaku lain halaman ini diuji di KategoriTab.spec.jsx.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within, configure } from '@testing-library/react';
import toast, { Toaster } from 'react-hot-toast';
import KategoriTab from '../../../src/components/Admin/kategori/KategoriTab';
import { API, HttpResponse, http, server } from '../server.js';
import { renderDenganRouter } from '../bantu.jsx';

vi.setConfig({ testTimeout: 30_000 });
configure({ asyncUtilTimeout: 4000 });

afterEach(() => { toast.remove(); });

const POHON = { items: [{ id: 1, nama: 'Servis & Bengkel', kode: 'servis', objek_jumlah: 2, children: [] }] };
const SUMBER = {
  items: [
    { id: 7, name: 'DB Utama', db_engine: 'postgresql', db_name: 'dms', mode: 'lama', ringkasan: { katalog_tabel: 10, belum_dipetakan: 4, tabel_dipetakan: 6, katalog_tersedia: true } },
    { id: 8, name: 'DB Siap', db_engine: 'postgresql', db_name: 'dms2', mode: 'lama', ringkasan: { katalog_tabel: 5, belum_dipetakan: 0, tabel_dipetakan: 5, katalog_tersedia: true } },
  ],
};
const KATALOG = { total: 1, belum: 1, items: [{ tipe: 'tabel', tabel: 'untt_servis', kategori_kode: [], jumlah_kolom: 12 }] };
const PRATINJAU = {
  ringkas: { role: 1, pengguna: 1, ditutup: 1 }, cabang: [],
  items: [{ role: 'sales', pengguna: 1, lama_jumlah: 3, kategori_jumlah: 1, ditutup_total: 0, ditutup: [] }],
};

// GET kategori ke-`tahanMulai` dan seterusnya menunggu `lepas()`; permintaan sebelumnya langsung dijawab.
function pasangData({ tahanMulai = Infinity, gagalMulai = Infinity } = {}) {
  const status = { kategori: 0 };
  let lepas;
  const gerbang = new Promise((r) => { lepas = r; });
  server.use(
    http.get(`${API}/admin/kategori`, async () => {
      status.kategori += 1;
      if (status.kategori >= gagalMulai) return HttpResponse.json({ detail: 'Basis data sibuk.' }, { status: 500 });
      if (status.kategori >= tahanMulai) await gerbang;
      return HttpResponse.json(POHON);
    }),
    http.get(`${API}/admin/kategori/sumber`, () => HttpResponse.json(SUMBER)),
    http.get(`${API}/admin/kategori/sumber/7/katalog`, () => HttpResponse.json(KATALOG)),
    http.get(`${API}/admin/kategori/sumber/8/pratinjau-aktivasi`, () => HttpResponse.json(PRATINJAU)),
  );
  return { status, lepas };
}

const tampilkan = () => renderDenganRouter(<><Toaster /><KategoriTab /></>, { rute: '/admin/kategori-akses' });

describe('KategoriTab: muat ulang', () => {
  it('modal dan isi halaman tetap ter-mount selama data dimuat ulang; kerangka hanya untuk muat pertama', async () => {
    // Permintaan 1 = muat pertama, 2 = tombol Muat ulang, 3 = muat ulang karena `versi` naik (ditahan).
    const { status, lepas } = pasangData({ tahanMulai: 3 });
    const { pengguna } = tampilkan();
    const pohon = await screen.findByRole('tree', { name: 'Katalog kategori' });
    await pengguna.click(await screen.findByRole('button', { name: 'Petakan 4 objek' }));
    const modal = await screen.findByRole('dialog', { name: 'Objek di sumber data' });
    expect(await within(modal).findByText('untt_servis')).toBeInTheDocument();

    await pengguna.click(screen.getByRole('button', { name: 'Muat ulang' }));
    await waitFor(() => expect(status.kategori).toBe(3));

    expect(screen.queryByText('Memuat katalog kategori…')).not.toBeInTheDocument();
    expect(pohon).toBeInTheDocument();
    expect(modal).toBeInTheDocument();
    expect(within(modal).getByText('untt_servis')).toBeInTheDocument();

    lepas();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Muat ulang' })).toBeEnabled());
    expect(screen.getByRole('tree', { name: 'Katalog kategori' })).toBe(pohon);
    expect(screen.getByRole('dialog', { name: 'Objek di sumber data' })).toBe(modal);
  });

  it('galat muat ulang sesudah halaman tampil menjadi notifikasi dan isi lama dipertahankan', async () => {
    pasangData({ gagalMulai: 3 });
    const { pengguna } = tampilkan();
    const pohon = await screen.findByRole('tree', { name: 'Katalog kategori' });
    // Permintaan 2 (tombol Muat ulang) berhasil; permintaan 3 (efek `versi`) gagal.
    await pengguna.click(screen.getByRole('button', { name: 'Muat ulang' }));
    expect(await screen.findByText('Basis data sibuk.')).toBeInTheDocument();
    expect(screen.queryByText('Katalog kategori belum bisa dimuat')).not.toBeInTheDocument();
    expect(screen.getByRole('tree', { name: 'Katalog kategori' })).toBe(pohon);
  });
});

describe('KategoriTab: dialog pratinjau aktivasi', () => {
  async function bukaPratinjau(pengguna) {
    const baris = (await screen.findByText('DB Siap')).closest('li');
    await pengguna.click(within(baris).getByRole('button', { name: 'Tinjau dampak & aktifkan' }));
    return screen.findByRole('dialog', { name: 'Pratinjau aktivasi · DB Siap' });
  }

  it('punya nama aksesibel dari judulnya', async () => {
    pasangData();
    const { pengguna } = tampilkan();
    const dialog = await bukaPratinjau(pengguna);
    const judul = within(dialog).getByRole('heading', { name: 'Pratinjau aktivasi · DB Siap' });
    expect(judul.id).toBe('judul-pratinjau-aktivasi');
    expect(dialog).toHaveAttribute('aria-labelledby', 'judul-pratinjau-aktivasi');
  });

  it('tombol tutup memakai TombolTutupModal dan menutup dialog', async () => {
    pasangData();
    const { pengguna } = tampilkan();
    const dialog = await bukaPratinjau(pengguna);
    const tutup = within(dialog).getByRole('button', { name: 'Tutup pratinjau' });
    expect(tutup).toHaveAttribute('title', 'Tutup');
    expect(tutup.className).toContain('size-9');
    expect(within(dialog).getByRole('heading', { name: /Pratinjau aktivasi/ }).className).toContain('pr-8');
    await pengguna.click(tutup);
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });
});

describe('KategoriTab: dialog detail sumber', () => {
  it('tombol tutup memakai TombolTutupModal dan menutup dialog', async () => {
    pasangData();
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Petakan 4 objek' }));
    const modal = await screen.findByRole('dialog', { name: 'Objek di sumber data' });
    const tutup = within(modal).getByRole('button', { name: 'Tutup detail sumber' });
    expect(tutup).toHaveAttribute('title', 'Tutup');
    expect(tutup.className).toContain('size-9');
    await pengguna.click(tutup);
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });
});
