// Role Perusahaan: jaring pengaman untuk kebijakan akses. Yang dikunci di sini adalah ISI PERSIS permintaan tulis
// (hak kategori per role, per cabang, pencabutan, buat role, setelan role) karena itu kebijakan akses data.
import { beforeEach, describe, expect, it } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import RolePerusahaanTab from '../../../src/components/Admin/kategori/RolePerusahaanTab';
import { API, HttpResponse, http, rekam, server } from '../server.js';
import { renderDenganRouter as renderBiasa } from '../bantu.jsx';

const ADMIN_SISTEM = { role: 'admin', is_platform_admin: true };
const POHON = [
  {
    id: 1, nama: 'Keuangan', kode: 'finance',
    children: [
      { id: 2, nama: 'Faktur', kode: 'faktur', children: [] },
      { id: 3, nama: 'Kas', kode: 'kas', children: [] },
    ],
  },
  { id: 4, nama: 'Servis', kode: 'servis', children: [] },
];
const ROLES = [
  { role: 'sales_manager', label: 'Sales Manager', company_code: 'C1', kategori: { semua_cabang: { izin: [4] } } },
  { role: 'kasir', label: 'Kasir', company_code: 'C1', kategori: { semua_cabang: { izin: [] } } },
];

function pasangDasar({ grant = {} } = {}) {
  server.use(
    http.get(`${API}/admin/perusahaan/ringkasan`, () => HttpResponse.json({ items: [{ code: 'C1', name: 'AutoDealer Corp' }] })),
    http.get(`${API}/admin/perusahaan/katalog-kategori`, () => HttpResponse.json({ items: POHON })),
    http.get(`${API}/admin/perusahaan/cabang`, () => HttpResponse.json({ items: [{ code: 'B1', name: 'Cabang Satu' }] })),
    http.get(`${API}/admin/perusahaan/roles`, () => HttpResponse.json({ items: ROLES })),
    http.get(`${API}/admin/perusahaan/roles/:role/kategori`, ({ params }) => HttpResponse.json(
      params.role === 'sales_manager' ? { semua_cabang: { izin: [4] }, per_cabang: {}, ...grant } : { semua_cabang: { izin: [] }, per_cabang: {} },
    )),
  );
}

async function renderHalaman() {
  const hasil = renderBiasa(<RolePerusahaanTab user={ADMIN_SISTEM} onNavigationStateChange={() => {}} />);
  await screen.findByText('Hak kategori · Sales Manager');
  // Judul muncul sebelum hak role selesai dimuat; tunggu sampai pilihan role terlihat di pohon.
  await waitFor(() => expect(screen.getByRole('checkbox', { name: 'Servis' })).toBeChecked());
  return hasil;
}

describe('RolePerusahaanTab', () => {
  beforeEach(() => pasangDasar());

  it('memuat perusahaan, role, dan hak role pertama', async () => {
    await renderHalaman();
    expect(screen.getByText('Sales Manager', { selector: 'span' })).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'Servis' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'Keuangan' })).not.toBeChecked();
  });

  it('menampilkan galat bila perusahaan gagal dimuat dan bisa dicoba lagi', async () => {
    server.use(http.get(`${API}/admin/perusahaan/ringkasan`, () => HttpResponse.json({ detail: 'Akses ditolak' }, { status: 403 })));
    renderBiasa(<RolePerusahaanTab user={ADMIN_SISTEM} onNavigationStateChange={() => {}} />);
    expect(await screen.findByText('Akses ditolak')).toBeInTheDocument();
    pasangDasar();
    const pengguna = (await import('@testing-library/user-event')).default.setup();
    await pengguna.click(screen.getByRole('button', { name: /coba lagi/i }));
    expect(await screen.findByText('Hak kategori · Sales Manager')).toBeInTheDocument();
  });

  it('menyimpan hak semua cabang dengan badan permintaan persis', async () => {
    const dicatat = rekam('put', '/admin/perusahaan/roles/:role/kategori', { peringatan: [] });
    const { pengguna } = await renderHalaman();
    await pengguna.click(screen.getByRole('checkbox', { name: 'Keuangan' }));
    await pengguna.click(screen.getByRole('button', { name: /Simpan hak kategori/ }));
    await pengguna.click(await screen.findByRole('button', { name: /Simpan sekarang/ }));
    await waitFor(() => expect(dicatat).toHaveLength(1));
    expect(dicatat[0].url.pathname).toBe('/admin/perusahaan/roles/sales_manager/kategori');
    expect(dicatat[0].badan).toEqual({ company_code: 'C1', branch_code: null, izin_ids: [1, 4], tolak_ids: [] });
    expect(dicatat[0].csrf).toBe('csrf-uji');
  });

  it('memilih sebagian anak menyimpan id anak itu saja (bukan induknya)', async () => {
    const dicatat = rekam('put', '/admin/perusahaan/roles/:role/kategori', {});
    const { pengguna } = await renderHalaman();
    await pengguna.click(screen.getByRole('button', { name: 'Buka sub-kategori' }));
    await pengguna.click(await screen.findByRole('checkbox', { name: 'Faktur' }));
    await pengguna.click(screen.getByRole('button', { name: /Simpan hak kategori/ }));
    await pengguna.click(await screen.findByRole('button', { name: /Simpan sekarang/ }));
    await waitFor(() => expect(dicatat).toHaveLength(1));
    expect(dicatat[0].badan.izin_ids).toEqual([2, 4]);
  });

  it('mengosongkan semua hak mengirim daftar kosong, tidak menghilangkan field', async () => {
    const dicatat = rekam('put', '/admin/perusahaan/roles/:role/kategori', {});
    const { pengguna } = await renderHalaman();
    await pengguna.click(screen.getByRole('checkbox', { name: 'Servis' }));
    await pengguna.click(screen.getByRole('button', { name: /Simpan hak kategori/ }));
    await pengguna.click(await screen.findByRole('button', { name: /Simpan sekarang/ }));
    await waitFor(() => expect(dicatat).toHaveLength(1));
    expect(dicatat[0].badan).toEqual({ company_code: 'C1', branch_code: null, izin_ids: [], tolak_ids: [] });
  });

  async function pilihCabang(pengguna) {
    await pengguna.click(screen.getByRole('button', { name: /Berlaku di/ }));
    await pengguna.click(await screen.findByRole('option', { name: /Cabang Satu/ }));
  }

  it('hak khusus satu cabang membawa branch_code dan izin cabang itu saja', async () => {
    const dicatat = rekam('put', '/admin/perusahaan/roles/:role/kategori', {});
    const { pengguna } = await renderHalaman();
    await pilihCabang(pengguna);
    await waitFor(() => expect(screen.getByRole('checkbox', { name: 'Servis' })).not.toBeChecked());
    await pengguna.click(screen.getByRole('checkbox', { name: 'Servis' }));
    await pengguna.click(screen.getByRole('button', { name: /Simpan hak kategori/ }));
    await pengguna.click(await screen.findByRole('button', { name: /Simpan sekarang/ }));
    await waitFor(() => expect(dicatat).toHaveLength(1));
    expect(dicatat[0].badan).toEqual({ company_code: 'C1', branch_code: 'B1', izin_ids: [4], tolak_ids: [] });
  });

  it('mencabut kategori di satu cabang mengirim tolak_ids, bukan menghapus hak semua cabang', async () => {
    pasangDasar({ grant: { semua_cabang: { izin: [1, 4] } } });
    const dicatat = rekam('put', '/admin/perusahaan/roles/:role/kategori', {});
    const { pengguna } = await renderHalaman();
    await pilihCabang(pengguna);
    await pengguna.click(await screen.findByRole('button', { name: 'Cabut Servis di cabang B1' }));
    expect(await screen.findByText('dicabut')).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: /Simpan hak kategori/ }));
    await pengguna.click(await screen.findByRole('button', { name: /Simpan sekarang/ }));
    await waitFor(() => expect(dicatat).toHaveLength(1));
    expect(dicatat[0].badan).toEqual({ company_code: 'C1', branch_code: 'B1', izin_ids: [], tolak_ids: [4] });
  });

  it('memindah role dengan perubahan belum disimpan meminta konfirmasi; Batal tidak mengirim apa pun', async () => {
    const dicatat = rekam('put', '/admin/perusahaan/roles/:role/kategori', {});
    const { pengguna } = await renderHalaman();
    await pengguna.click(screen.getByRole('checkbox', { name: 'Keuangan' }));
    await pengguna.click(screen.getByRole('button', { name: /Kasir/ }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('heading', { name: /belum disimpan/i })).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByText('Hak kategori · Sales Manager')).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'Keuangan' })).toBeChecked();
    expect(dicatat).toHaveLength(0);
  });

  it('"Buang perubahan" pindah ke role lain dan memuat hak role itu', async () => {
    const { pengguna } = await renderHalaman();
    await pengguna.click(screen.getByRole('checkbox', { name: 'Keuangan' }));
    await pengguna.click(screen.getByRole('button', { name: /Kasir/ }));
    await pengguna.click(await screen.findByRole('button', { name: 'Buang perubahan' }));
    expect(await screen.findByText('Hak kategori · Kasir')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('checkbox', { name: 'Servis' })).not.toBeChecked());
  });

  it('grant yang datang terlambat untuk role lama tidak menimpa role yang baru dipilih', async () => {
    let lepaskan;
    const tertahan = new Promise((r) => { lepaskan = r; });
    server.use(http.get(`${API}/admin/perusahaan/roles/:role/kategori`, async ({ params }) => {
      if (params.role === 'sales_manager') { await tertahan; return HttpResponse.json({ semua_cabang: { izin: [1, 4] }, per_cabang: {} }); }
      return HttpResponse.json({ semua_cabang: { izin: [] }, per_cabang: {} });
    }));
    const { pengguna } = renderBiasa(<RolePerusahaanTab user={ADMIN_SISTEM} onNavigationStateChange={() => {}} />);
    await screen.findByText('Hak kategori · Sales Manager');
    await pengguna.click(screen.getByRole('button', { name: /Kasir/ }));
    await screen.findByText('Hak kategori · Kasir');
    lepaskan();
    await waitFor(() => expect(screen.getByRole('checkbox', { name: 'Keuangan' })).toBeEnabled());
    expect(screen.getByRole('checkbox', { name: 'Keuangan' })).not.toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'Servis' })).not.toBeChecked();
  });

  it('membuat role lokal mengirim kode, nama, deskripsi yang dipangkas', async () => {
    const dicatat = rekam('post', '/admin/perusahaan/roles', { role: 'kasir_baru' });
    const { pengguna } = await renderHalaman();
    await pengguna.click(screen.getByRole('button', { name: /Buat role/ }));
    const dialog = await screen.findByRole('dialog');
    await pengguna.type(within(dialog).getByPlaceholderText('mis. kasir'), '  kasir_baru ');
    await pengguna.type(within(dialog).getByPlaceholderText('mis. Kasir Cabang'), ' Kasir Baru ');
    await pengguna.click(within(dialog).getByRole('button', { name: /Buat role|Simpan/ }));
    await waitFor(() => expect(dicatat).toHaveLength(1));
    expect(dicatat[0].badan).toEqual({ company_code: 'C1', role: 'kasir_baru', label: 'Kasir Baru', description: '' });
  });

  it('tombol X pada modal buat role menutupnya tanpa mengirim apa pun', async () => {
    const dicatat = rekam('post', '/admin/perusahaan/roles', {});
    const { pengguna } = await renderHalaman();
    await pengguna.click(screen.getByRole('button', { name: /Buat role/ }));
    const dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(dicatat).toHaveLength(0);
  });

  it('setelan role: memuat cakupan lalu menyimpannya lewat PUT /admin/roles/:role/cakupan', async () => {
    server.use(http.get(`${API}/admin/roles/:role/cakupan`, () => HttpResponse.json({ allowed_branches_mode: 'own', denied_columns: [] })));
    const dicatat = rekam('put', '/admin/roles/:role/cakupan', {});
    const { pengguna } = await renderHalaman();
    await pengguna.click(screen.getByRole('button', { name: /Setelan role/ }));
    const dialog = await screen.findByRole('dialog');
    const radios = await within(dialog).findAllByRole('radio');
    await pengguna.click(radios[1]); // urutan di layar: Cabang sendiri, Semua cabang
    await pengguna.click(within(dialog).getByRole('button', { name: /Simpan setelan/ }));
    await waitFor(() => expect(dicatat).toHaveLength(1));
    expect(dicatat[0].url.pathname).toBe('/admin/roles/sales_manager/cakupan');
    expect(dicatat[0].badan).toEqual({ allowed_branches_mode: 'all', denied_columns: [] });
  });

  it('admin perusahaan tidak melihat tombol Setelan role', async () => {
    renderBiasa(<RolePerusahaanTab user={{ role: 'user', is_company_admin: true, admin_branches: [] }} onNavigationStateChange={() => {}} />);
    await screen.findByText('Hak kategori · Sales Manager');
    expect(screen.queryByRole('button', { name: /Setelan role/ })).not.toBeInTheDocument();
  });
});
