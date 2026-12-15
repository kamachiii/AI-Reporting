// Tes halaman Delegasi Admin (DelegasiTab): daftar admin sistem dan admin perusahaan, angkat, dan cabut.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within, configure } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import toast, { Toaster } from 'react-hot-toast';
import DelegasiTab from '../../../src/components/Admin/kategori/DelegasiTab';
import { API, HttpResponse, http, rekam, server } from '../server.js';

// Berkas ini mengisi banyak formulir lewat userEvent; di mesin yang sedang sibuk 5 detik bawaan tidak cukup.
vi.setConfig({ testTimeout: 30_000 });
configure({ asyncUtilTimeout: 4000 });

afterEach(() => { toast.remove(); });

const ROOT = { id: 1, role: 'admin', is_root_admin: true, username: 'root' };
const ADMIN_DELEGASI = { id: 2, role: 'user', is_platform_admin: true, username: 'sari' };

const PLATFORM = { items: [
  { user_id: 1, username: 'root', is_active: true },
  { user_id: 2, username: 'sari', is_active: true },
  { user_id: 3, username: 'nonaktif', is_active: false },
] };
const PERUSAHAAN = { items: [
  { user_id: 4, username: 'dewi', company_code: 'AUTO', company_name: 'Auto Corp', branch_codes: [] },
  { user_id: 5, username: 'eko', company_code: 'AUTO', company_name: 'Auto Corp', branch_codes: ['JKT', 'BDG'] },
] };
// 1-5 sudah memegang peran; 6 dan 7 adalah kandidat. Akun admin utama (role admin) tidak pernah jadi kandidat.
const PENGGUNA = [
  { id: 1, username: 'root', role: 'admin', is_active: true },
  { id: 2, username: 'sari', role: 'user', is_active: true },
  { id: 4, username: 'dewi', role: 'user', is_active: true },
  { id: 5, username: 'eko', role: 'user', is_active: true },
  { id: 6, username: 'budi', role: 'sales', is_active: true },
  { id: 7, username: 'tono', role: 'servis', is_active: true },
  { id: 8, username: 'libur', role: 'sales', is_active: false },
];
const PERUSAHAAN_DB = [
  { code: 'AUTO', name: 'Auto Corp', is_active: true },
  { code: 'MOTO', name: 'Moto Jaya', is_active: true },
  { code: 'TUTUP', name: 'Perusahaan Tutup', is_active: false },
];

function pasangData({ platform = PLATFORM, perusahaan = PERUSAHAAN, pengguna = PENGGUNA, companies = PERUSAHAAN_DB } = {}) {
  const cacah = { muat: 0 };
  server.use(
    http.get(`${API}/admin/platform-admins`, () => { cacah.muat += 1; return HttpResponse.json(platform); }),
    http.get(`${API}/admin/company-admins`, () => HttpResponse.json(perusahaan)),
    http.get(`${API}/admin/users`, () => HttpResponse.json(pengguna)),
    http.get(`${API}/admin/companies`, () => HttpResponse.json(companies)),
  );
  return cacah;
}

function tampilkan(user = ROOT) {
  const pengguna = userEvent.setup();
  return { pengguna, ...render(<><Toaster /><DelegasiTab user={user} /></>) };
}

async function tutupSelesai(nama) {
  await waitFor(() => expect(screen.queryByRole('dialog', { name: nama })).not.toBeInTheDocument());
}

async function pilihDariPemilih(pengguna, modal, labelTombol, judulDaftar, namaOpsi) {
  await pengguna.click(within(modal).getByRole('button', { name: labelTombol }));
  const daftar = await screen.findByRole('listbox', { name: judulDaftar });
  await pengguna.click(within(daftar).getByRole('option', { name: namaOpsi }));
}

describe('DelegasiTab: tampil, memuat, galat, kosong', () => {
  it('menampilkan admin sistem (tanpa yang nonaktif) dan admin perusahaan per perusahaan', async () => {
    pasangData();
    tampilkan();
    expect(await screen.findByRole('heading', { name: 'Admin sistem' })).toBeInTheDocument();
    expect(screen.getByText('2 akun')).toBeInTheDocument();
    expect(screen.queryByText('nonaktif')).not.toBeInTheDocument();
    // Akun sendiri ditandai "Anda".
    const baris = screen.getByText('root').closest('li');
    expect(within(baris).getByText('Anda')).toBeInTheDocument();

    expect(screen.getByText('2 penugasan')).toBeInTheDocument();
    expect(screen.getByText('Seluruh perusahaan')).toBeInTheDocument();
    expect(screen.getByText('Cabang JKT, BDG')).toBeInTheDocument();
    expect(screen.getByText('Hanya mengelola cabang tersebut')).toBeInTheDocument();
    expect(screen.getByText('2 admin')).toBeInTheDocument();
  });

  it('menampilkan kerangka memuat selagi permintaan berjalan', async () => {
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    server.use(
      http.get(`${API}/admin/platform-admins`, async () => { await tahan; return HttpResponse.json(PLATFORM); }),
      http.get(`${API}/admin/company-admins`, () => HttpResponse.json(PERUSAHAAN)),
      http.get(`${API}/admin/users`, () => HttpResponse.json(PENGGUNA)),
      http.get(`${API}/admin/companies`, () => HttpResponse.json(PERUSAHAAN_DB)),
    );
    tampilkan();
    expect(await screen.findByText('Memuat delegasi…')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Admin sistem' })).not.toBeInTheDocument();
    lepas();
    expect(await screen.findByRole('heading', { name: 'Admin sistem' })).toBeInTheDocument();
    expect(screen.queryByText('Memuat delegasi…')).not.toBeInTheDocument();
  });

  it('menampilkan galat server dan memulihkan lewat Coba lagi', async () => {
    server.use(
      http.get(`${API}/admin/platform-admins`, () => HttpResponse.json({ detail: 'Tidak bisa membaca delegasi.' }, { status: 500 })),
      http.get(`${API}/admin/company-admins`, () => HttpResponse.json(PERUSAHAAN)),
      http.get(`${API}/admin/users`, () => HttpResponse.json(PENGGUNA)),
      http.get(`${API}/admin/companies`, () => HttpResponse.json(PERUSAHAAN_DB)),
    );
    const { pengguna } = tampilkan();
    const galat = await screen.findByRole('alert');
    expect(within(galat).getByText('Data delegasi belum bisa dimuat')).toBeInTheDocument();
    expect(within(galat).getByText('Tidak bisa membaca delegasi.')).toBeInTheDocument();

    pasangData();
    await pengguna.click(within(galat).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByRole('heading', { name: 'Admin sistem' })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('memakai pesan bawaan bila galat tanpa detail', async () => {
    server.use(
      http.get(`${API}/admin/platform-admins`, () => new HttpResponse(null, { status: 500 })),
      http.get(`${API}/admin/company-admins`, () => HttpResponse.json(PERUSAHAAN)),
      http.get(`${API}/admin/users`, () => HttpResponse.json(PENGGUNA)),
      http.get(`${API}/admin/companies`, () => HttpResponse.json(PERUSAHAAN_DB)),
    );
    tampilkan();
    expect(await screen.findByText('Data delegasi gagal dimuat.')).toBeInTheDocument();
  });

  it('menampilkan keadaan kosong dan menonaktifkan tombol angkat bila tidak ada kandidat', async () => {
    pasangData({ platform: { items: [] }, perusahaan: { items: [] }, pengguna: [], companies: [] });
    tampilkan();
    expect(await screen.findByText('Belum ada admin sistem tambahan')).toBeInTheDocument();
    expect(screen.getByText('Belum ada admin perusahaan')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Angkat admin sistem' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Angkat admin perusahaan' })).toBeDisabled();
  });
});

describe('DelegasiTab: angkat admin sistem', () => {
  it('X dan Batal menutup modal tanpa mengirim apa pun', async () => {
    pasangData();
    const catatan = rekam('post', '/admin/platform-admins', {});
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Angkat admin sistem' }));
    const modal = await screen.findByRole('dialog', { name: 'Angkat admin sistem' });
    await pengguna.click(within(modal).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Angkat admin sistem');

    await pengguna.click(screen.getByRole('button', { name: 'Angkat admin sistem' }));
    const lagi = await screen.findByRole('dialog', { name: 'Angkat admin sistem' });
    await pengguna.click(within(lagi).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Angkat admin sistem');
    expect(catatan).toHaveLength(0);
  });

  it('hanya menawarkan kandidat yang belum memegang peran, lalu POST dengan user_id yang dipilih', async () => {
    const cacah = pasangData();
    const catatan = rekam('post', '/admin/platform-admins', { ok: true });
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Angkat admin sistem' }));
    const modal = await screen.findByRole('dialog', { name: 'Angkat admin sistem' });
    const kirim = within(modal).getByRole('button', { name: 'Angkat admin' });
    expect(kirim).toBeDisabled();

    await pengguna.click(within(modal).getByRole('button', { name: /^Pengguna:/ }));
    const daftar = await screen.findByRole('listbox', { name: 'Pilih pengguna' });
    // Hanya budi dan tono: admin utama, admin sistem, admin perusahaan, dan akun nonaktif tidak ditawarkan.
    const opsi = within(daftar).getAllByRole('option').map((o) => o.textContent);
    expect(opsi).toHaveLength(2);
    expect(opsi.join(' ')).toMatch(/budi/);
    expect(opsi.join(' ')).toMatch(/tono/);
    await pengguna.click(within(daftar).getByRole('option', { name: /tono/ }));
    expect(kirim).toBeEnabled();

    const sebelum = cacah.muat;
    await pengguna.click(kirim);
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/platform-admins');
    expect(catatan[0].badan).toEqual({ user_id: 7 });
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Admin sistem ditambahkan.')).toBeInTheDocument();
    await tutupSelesai('Angkat admin sistem');
    expect(cacah.muat).toBeGreaterThan(sebelum);
  });

  it('galat server (mis. rangkap peran) ditampilkan dan modal tetap terbuka', async () => {
    pasangData();
    server.use(http.post(`${API}/admin/platform-admins`, () => HttpResponse.json({ detail: 'Akun sudah menjadi admin perusahaan.' }, { status: 409 })));
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Angkat admin sistem' }));
    const modal = await screen.findByRole('dialog', { name: 'Angkat admin sistem' });
    await pilihDariPemilih(pengguna, modal, /^Pengguna:/, 'Pilih pengguna', /budi/);
    await pengguna.click(within(modal).getByRole('button', { name: 'Angkat admin' }));
    expect(await screen.findByText('Akun sudah menjadi admin perusahaan.')).toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Angkat admin sistem' })).toBeInTheDocument();
  });
});

describe('DelegasiTab: cabut admin sistem', () => {
  it('X dan Batal tidak mengirim apa pun; konfirmasi mengirim DELETE ke user yang benar', async () => {
    const cacah = pasangData();
    const catatan = rekam('delete', '/admin/platform-admins/2', { ok: true });
    const { pengguna } = tampilkan();
    const cabut = await screen.findByRole('button', { name: 'Cabut sari dari admin sistem' });

    await pengguna.click(cabut);
    const dialog = await screen.findByRole('dialog', { name: 'Cabut admin sistem' });
    expect(within(dialog).getByText(/"sari" tidak akan bisa lagi membuka menu admin sistem/)).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Cabut admin sistem');

    await pengguna.click(cabut);
    const kedua = await screen.findByRole('dialog', { name: 'Cabut admin sistem' });
    await pengguna.click(within(kedua).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Cabut admin sistem');
    expect(catatan).toHaveLength(0);

    const sebelum = cacah.muat;
    await pengguna.click(cabut);
    const ketiga = await screen.findByRole('dialog', { name: 'Cabut admin sistem' });
    await pengguna.click(within(ketiga).getByRole('button', { name: 'Cabut akses' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/platform-admins/2');
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Akses admin sistem dicabut.')).toBeInTheDocument();
    expect(cacah.muat).toBeGreaterThan(sebelum);
  });

  it('akun delegasi non-root tidak melihat aksi angkat/cabut admin sistem, hanya penjelasan', async () => {
    pasangData();
    tampilkan(ADMIN_DELEGASI);
    expect(await screen.findByRole('heading', { name: 'Admin sistem' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Angkat admin sistem' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /dari admin sistem$/ })).not.toBeInTheDocument();
    expect(screen.getByText('Hanya akun admin utama yang bisa mengangkat atau mencabut admin sistem.')).toBeInTheDocument();
    // Admin perusahaan tetap bisa dikelola oleh admin sistem delegasi.
    expect(screen.getByRole('button', { name: 'Angkat admin perusahaan' })).toBeEnabled();
  });
});

describe('DelegasiTab: admin perusahaan', () => {
  it('X dan Batal menutup modal tanpa mengirim apa pun', async () => {
    pasangData();
    const catatan = rekam('post', '/admin/company-admins', {});
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Angkat admin perusahaan' }));
    const modal = await screen.findByRole('dialog', { name: 'Angkat admin perusahaan' });
    await pengguna.click(within(modal).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Angkat admin perusahaan');

    await pengguna.click(screen.getByRole('button', { name: 'Angkat admin perusahaan' }));
    const lagi = await screen.findByRole('dialog', { name: 'Angkat admin perusahaan' });
    await pengguna.click(within(lagi).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Angkat admin perusahaan');
    expect(catatan).toHaveLength(0);
  });

  it('butuh pengguna dan perusahaan, lalu POST dengan user_id dan company_code; perusahaan nonaktif tidak ditawarkan', async () => {
    pasangData();
    const catatan = rekam('post', '/admin/company-admins', { ok: true });
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Angkat admin perusahaan' }));
    const modal = await screen.findByRole('dialog', { name: 'Angkat admin perusahaan' });
    const kirim = within(modal).getByRole('button', { name: 'Angkat admin' });
    expect(kirim).toBeDisabled();

    await pilihDariPemilih(pengguna, modal, /^Pengguna:/, 'Pilih pengguna', /budi/);
    // Baru pengguna: tombol masih nonaktif.
    expect(kirim).toBeDisabled();

    await pengguna.click(within(modal).getByRole('button', { name: /^Perusahaan:/ }));
    const daftar = await screen.findByRole('listbox', { name: 'Pilih perusahaan' });
    expect(within(daftar).getAllByRole('option')).toHaveLength(2);
    expect(within(daftar).queryByRole('option', { name: /Perusahaan Tutup/ })).not.toBeInTheDocument();
    await pengguna.click(within(daftar).getByRole('option', { name: /Moto Jaya/ }));
    expect(kirim).toBeEnabled();

    await pengguna.click(kirim);
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/company-admins');
    expect(catatan[0].badan).toEqual({ user_id: 6, company_code: 'MOTO' });
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Admin perusahaan ditambahkan.')).toBeInTheDocument();
    await tutupSelesai('Angkat admin perusahaan');
  });

  it('kandidat admin perusahaan boleh akun yang sudah admin perusahaan lain, tetapi bukan admin sistem', async () => {
    pasangData();
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Angkat admin perusahaan' }));
    const modal = await screen.findByRole('dialog', { name: 'Angkat admin perusahaan' });
    await pengguna.click(within(modal).getByRole('button', { name: /^Pengguna:/ }));
    const daftar = await screen.findByRole('listbox', { name: 'Pilih pengguna' });
    const teks = within(daftar).getAllByRole('option').map((o) => o.textContent).join(' ');
    // dewi dan eko (admin perusahaan) ditawarkan lagi untuk perusahaan lain; sari (admin sistem) tidak.
    expect(teks).toMatch(/dewi/);
    expect(teks).toMatch(/eko/);
    expect(teks).not.toMatch(/sari/);
    expect(teks).not.toMatch(/libur/);
  });

  it('cabut: X dan Batal tidak mengirim apa pun; konfirmasi mengirim DELETE dengan user dan perusahaan', async () => {
    pasangData();
    const catatan = rekam('delete', '/admin/company-admins/5/AUTO', { ok: true });
    const { pengguna } = tampilkan();
    const cabut = await screen.findByRole('button', { name: 'Cabut eko dari AUTO' });

    await pengguna.click(cabut);
    const dialog = await screen.findByRole('dialog', { name: 'Cabut admin perusahaan' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Cabut admin perusahaan');

    await pengguna.click(cabut);
    const kedua = await screen.findByRole('dialog', { name: 'Cabut admin perusahaan' });
    await pengguna.click(within(kedua).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Cabut admin perusahaan');
    expect(catatan).toHaveLength(0);

    await pengguna.click(cabut);
    const ketiga = await screen.findByRole('dialog', { name: 'Cabut admin perusahaan' });
    await pengguna.click(within(ketiga).getByRole('button', { name: 'Cabut wewenang' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/company-admins/5/AUTO');
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Wewenang admin perusahaan dicabut.')).toBeInTheDocument();
  });

  it('galat saat mencabut ditampilkan sebagai notifikasi', async () => {
    pasangData();
    server.use(http.delete(`${API}/admin/company-admins/4/AUTO`, () => HttpResponse.json({ detail: 'Tidak boleh mencabut diri sendiri.' }, { status: 403 })));
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Cabut dewi dari AUTO' }));
    const dialog = await screen.findByRole('dialog', { name: 'Cabut admin perusahaan' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Cabut wewenang' }));
    expect(await screen.findByText('Tidak boleh mencabut diri sendiri.')).toBeInTheDocument();
  });
});
