// Role Perusahaan: muat ulang dan coba lagi (pilihan cabang bertahan, galat tertangkap, kerangka tampil saat
// muat ulang awal). Badan permintaan tulis dikunci di RolePerusahaanTab.spec.jsx.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import toast, { Toaster } from 'react-hot-toast';
import RolePerusahaanTab from '../../../src/components/Admin/kategori/RolePerusahaanTab';
import { API, HttpResponse, http, server } from '../server.js';
import { renderDenganRouter } from '../bantu.jsx';

vi.setConfig({ testTimeout: 30_000 });

afterEach(() => { toast.remove(); });

const ADMIN_SISTEM = { role: 'admin', is_platform_admin: true };
const POHON = [
  { id: 1, nama: 'Keuangan', kode: 'finance', children: [] },
  { id: 4, nama: 'Servis', kode: 'servis', children: [] },
];
const ROLES = [
  { role: 'sales_manager', label: 'Sales Manager', company_code: 'C1', kategori: { semua_cabang: { izin: [4] } } },
  { role: 'kasir', label: 'Kasir', company_code: 'C1', kategori: { semua_cabang: { izin: [] } } },
];

function pasangDasar() {
  server.use(
    http.get(`${API}/admin/perusahaan/ringkasan`, () => HttpResponse.json({ items: [{ code: 'C1', name: 'AutoDealer Corp' }] })),
    http.get(`${API}/admin/perusahaan/katalog-kategori`, () => HttpResponse.json({ items: POHON })),
    http.get(`${API}/admin/perusahaan/cabang`, () => HttpResponse.json({ items: [{ code: 'B1', name: 'Cabang Satu' }] })),
    http.get(`${API}/admin/perusahaan/roles`, () => HttpResponse.json({ items: ROLES })),
    http.get(`${API}/admin/perusahaan/roles/:role/kategori`, () => HttpResponse.json({ semua_cabang: { izin: [4] }, per_cabang: {} })),
  );
}

function tampilkan() {
  return renderDenganRouter(<><Toaster /><RolePerusahaanTab user={ADMIN_SISTEM} onNavigationStateChange={() => {}} /></>);
}

async function tungguSiap() {
  await screen.findByText('Hak kategori · Sales Manager');
  await waitFor(() => expect(screen.getByRole('checkbox', { name: 'Servis' })).toBeChecked());
}

describe('RolePerusahaanTab: muat ulang', () => {
  it('mempertahankan cabang terpilih selama cabang itu masih ada di daftar baru', async () => {
    pasangDasar();
    const { pengguna } = tampilkan();
    await tungguSiap();
    await pengguna.click(screen.getByRole('button', { name: /Berlaku di/ }));
    await pengguna.click(await screen.findByRole('option', { name: /Cabang Satu/ }));
    expect(screen.getByRole('button', { name: 'Berlaku di: Cabang Satu' })).toBeInTheDocument();

    let cabangDimuat = 0;
    server.use(http.get(`${API}/admin/perusahaan/cabang`, () => {
      cabangDimuat += 1;
      return HttpResponse.json({ items: [{ code: 'B1', name: 'Cabang Satu' }, { code: 'B2', name: 'Cabang Dua' }] });
    }));
    await pengguna.click(screen.getByRole('button', { name: 'Muat ulang' }));
    await waitFor(() => expect(cabangDimuat).toBe(1));
    await waitFor(() => expect(screen.getByText(/2 role · 2 cabang/)).toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Berlaku di: Cabang Satu' })).toBeInTheDocument();
  });

  it('mengosongkan cabang terpilih bila cabang itu hilang dari daftar baru', async () => {
    pasangDasar();
    const { pengguna } = tampilkan();
    await tungguSiap();
    await pengguna.click(screen.getByRole('button', { name: /Berlaku di/ }));
    await pengguna.click(await screen.findByRole('option', { name: /Cabang Satu/ }));

    server.use(http.get(`${API}/admin/perusahaan/cabang`, () => HttpResponse.json({ items: [{ code: 'B2', name: 'Cabang Dua' }] })));
    await pengguna.click(screen.getByRole('button', { name: 'Muat ulang' }));
    expect(await screen.findByRole('button', { name: 'Berlaku di: Semua cabang' })).toBeInTheDocument();
  });

  it('galat saat muat ulang menjadi notifikasi, bukan penolakan yang tak tertangkap, dan tombol kembali aktif', async () => {
    pasangDasar();
    const tidakTertangkap = vi.fn();
    globalThis.process.on('unhandledRejection', tidakTertangkap);
    try {
      const { pengguna } = tampilkan();
      await tungguSiap();
      server.use(http.get(`${API}/admin/perusahaan/roles`, () => HttpResponse.json({ detail: 'Daftar role tidak tersedia.' }, { status: 500 })));
      await pengguna.click(screen.getByRole('button', { name: 'Muat ulang' }));
      expect(await screen.findByText('Daftar role tidak tersedia.')).toBeInTheDocument();
      await waitFor(() => expect(screen.getByRole('button', { name: 'Muat ulang' })).toBeEnabled());
      // Halaman tetap tampil dengan data lama.
      expect(screen.getByText('Hak kategori · Sales Manager')).toBeInTheDocument();
      await new Promise((selesai) => { setTimeout(selesai, 50); });
      expect(tidakTertangkap).not.toHaveBeenCalled();
    } finally {
      globalThis.process.off('unhandledRejection', tidakTertangkap);
    }
  });

  it('tombol Muat ulang nonaktif selagi permintaan berjalan', async () => {
    pasangDasar();
    const { pengguna } = tampilkan();
    await tungguSiap();
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    server.use(http.get(`${API}/admin/perusahaan/roles`, async () => { await tahan; return HttpResponse.json({ items: ROLES }); }));
    await pengguna.click(screen.getByRole('button', { name: 'Muat ulang' }));
    expect(await screen.findByRole('button', { name: 'Memuat…' })).toBeDisabled();
    lepas();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Muat ulang' })).toBeEnabled());
  });
});

describe('RolePerusahaanTab: coba lagi', () => {
  it('menampilkan kerangka memuat selagi percobaan ulang berjalan, bukan keadaan kosong', async () => {
    server.use(http.get(`${API}/admin/perusahaan/ringkasan`, () => HttpResponse.json({ detail: 'Akses ditolak' }, { status: 403 })));
    server.use(http.get(`${API}/admin/perusahaan/katalog-kategori`, () => HttpResponse.json({ items: POHON })));
    const { pengguna } = tampilkan();
    const galat = await screen.findByRole('alert');
    expect(within(galat).getByText('Akses ditolak')).toBeInTheDocument();

    pasangDasar();
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    server.use(http.get(`${API}/admin/perusahaan/ringkasan`, async () => {
      await tahan;
      return HttpResponse.json({ items: [{ code: 'C1', name: 'AutoDealer Corp' }] });
    }));
    await pengguna.click(within(galat).getByRole('button', { name: /coba lagi/i }));
    expect(await screen.findByText('Memuat data perusahaan…')).toBeInTheDocument();
    expect(screen.queryByText(/belum ditugaskan sebagai admin perusahaan/)).not.toBeInTheDocument();
    lepas();
    expect(await screen.findByText('Hak kategori · Sales Manager')).toBeInTheDocument();
  });

  it('galat memuat role ikut dimuat ulang oleh Coba lagi', async () => {
    pasangDasar();
    server.use(http.get(`${API}/admin/perusahaan/roles`, () => HttpResponse.json({ detail: 'Role gagal dimuat dari server.' }, { status: 500 })));
    const { pengguna } = tampilkan();
    const galat = await screen.findByRole('alert');
    expect(within(galat).getByText('Role gagal dimuat dari server.')).toBeInTheDocument();

    pasangDasar();
    await pengguna.click(within(galat).getByRole('button', { name: /coba lagi/i }));
    expect(await screen.findByText('Hak kategori · Sales Manager')).toBeInTheDocument();
  });
});
