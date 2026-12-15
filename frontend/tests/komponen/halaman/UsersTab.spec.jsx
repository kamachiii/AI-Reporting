import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { Toaster } from 'react-hot-toast';
import UsersTab from '../../../src/components/Admin/UsersTab';
import { API, HttpResponse, http, rekam, server } from '../server.js';
import { renderBiasa } from '../bantu.jsx';

vi.setConfig({ testTimeout: 20000 });

const peran = { company_code: 'C1', company_name: 'PT Maju', role: 'sales_manager', allowed_branches_mode: 'own', branch_codes: ['BR_01'] };
const PENGGUNA = [
  { id: 1, username: 'budi', email: 'budi@maju.test', role: 'user', is_active: true, company_roles_configured: true, company_roles: [peran], branches: [] },
  { id: 2, username: 'root', email: null, role: 'admin', is_active: true, company_roles_configured: false, company_roles: [], branches: [] },
  { id: 3, username: 'sari', email: 'sari@maju.test', role: 'user', is_active: false, company_roles_configured: true, company_roles: [peran], branches: [] },
];
const CABANG = [
  { code: 'BR_01', name: 'Cabang Jakarta', company_code: 'C1', is_active: true, company_active: true },
  { code: 'BR_02', name: 'Cabang Bandung', company_code: 'C1', is_active: true, company_active: true },
];
const PERUSAHAAN = [{ code: 'C1', name: 'PT Maju', is_active: true }];
const ROLE = { items: [{ role: 'sales_manager', label: 'Sales Manager', requires_source_mapping: false, allowed_branches_mode: 'own' }] };

function muatSemua({ pengguna = PENGGUNA } = {}) {
  server.use(
    http.get(`${API}/admin/users`, () => HttpResponse.json(pengguna)),
    http.get(`${API}/admin/branches`, () => HttpResponse.json(CABANG)),
    http.get(`${API}/admin/roles`, () => HttpResponse.json(ROLE)),
    http.get(`${API}/admin/companies`, () => HttpResponse.json(PERUSAHAAN)),
  );
}

function tampilkan() {
  return renderBiasa(<><UsersTab /><Toaster /></>);
}

const bukaTambah = async pengguna => {
  await pengguna.click(await screen.findByRole('button', { name: 'Tambah pengguna' }));
  return screen.findByRole('dialog', { name: 'Tambah User Baru' });
};

describe('UsersTab', () => {
  it('menampilkan daftar pengguna, peran, dan cabang setelah data dimuat', async () => {
    muatSemua();
    tampilkan();
    expect(await screen.findByText('budi')).toBeInTheDocument();
    expect(screen.getByText('budi@maju.test')).toBeInTheDocument();
    // budi dan sari sama-sama memegang peran ini di PT Maju.
    expect(screen.getAllByText('PT Maju · Sales Manager', { selector: 'span.truncate' })).toHaveLength(2);
    expect(screen.getByText('Admin sistem')).toBeInTheDocument();
    expect(screen.getByText('Tanpa email')).toBeInTheDocument();
    expect(screen.getByText('Semua cabang')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Semua ?3$/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Aktif ?2$/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Nonaktif ?1$/ })).toBeInTheDocument();
  });

  it('menampilkan kerangka memuat selagi data diminta', async () => {
    let lepas;
    const tahan = new Promise(r => { lepas = r; });
    muatSemua();
    server.use(http.get(`${API}/admin/users`, async () => { await tahan; return HttpResponse.json(PENGGUNA); }));
    tampilkan();
    expect(await screen.findByRole('status')).toBeInTheDocument();
    expect(screen.queryByText('budi')).not.toBeInTheDocument();
    lepas();
    expect(await screen.findByText('budi')).toBeInTheDocument();
  });

  it('galat server (500) menampilkan pesan dan Coba lagi memuat ulang dengan berhasil', async () => {
    muatSemua();
    let gagal = true;
    server.use(http.get(`${API}/admin/users`, () => (gagal ? new HttpResponse(null, { status: 500 }) : HttpResponse.json(PENGGUNA))));
    const { pengguna } = tampilkan();
    const alarm = await screen.findByRole('alert');
    expect(alarm).toHaveTextContent('Gagal memuat pengguna');
    gagal = false;
    await pengguna.click(within(alarm).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('budi')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('keadaan kosong: belum ada user terdaftar', async () => {
    muatSemua({ pengguna: [] });
    tampilkan();
    expect(await screen.findByText('Belum ada user terdaftar')).toBeInTheDocument();
    expect(screen.getByText('Tambahkan akun pertama untuk mulai memberi akses cabang.')).toBeInTheDocument();
  });

  it('pencarian menyaring daftar dan pesan kosong berubah saat tidak ada yang cocok', async () => {
    muatSemua();
    const { pengguna } = tampilkan();
    await screen.findByText('budi');
    await pengguna.type(screen.getByRole('searchbox', { name: /Cari username/ }), 'sari');
    await waitFor(() => expect(screen.queryByText('budi')).not.toBeInTheDocument());
    expect(screen.getByText('sari')).toBeInTheDocument();
    await pengguna.clear(screen.getByRole('searchbox', { name: /Cari username/ }));
    await pengguna.type(screen.getByRole('searchbox', { name: /Cari username/ }), 'tidak-ada-orang-ini');
    expect(await screen.findByText('Tidak ada akun yang cocok')).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: 'Bersihkan pencarian' }));
    expect(await screen.findByText('budi')).toBeInTheDocument();
  });

  it('saringan status Nonaktif hanya menampilkan akun nonaktif', async () => {
    muatSemua();
    const { pengguna } = tampilkan();
    await screen.findByText('budi');
    await pengguna.click(screen.getByRole('button', { name: /^Nonaktif ?1$/ }));
    expect(screen.getByText('sari')).toBeInTheDocument();
    expect(screen.queryByText('budi')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Nonaktif ?1$/ })).toHaveAttribute('aria-pressed', 'true');
  });

  it('paginasi: 8 per halaman, halaman berikutnya menampilkan sisanya', async () => {
    const banyak = Array.from({ length: 10 }, (_, i) => ({
      id: 100 + i, username: `user${String(i).padStart(2, '0')}`, email: null, role: 'user', is_active: true,
      company_roles_configured: false, company_roles: [], branches: ['BR_01'],
    }));
    muatSemua({ pengguna: banyak });
    const { pengguna } = tampilkan();
    await screen.findByText('user00');
    expect(screen.getByText('user07')).toBeInTheDocument();
    expect(screen.queryByText('user08')).not.toBeInTheDocument();
    expect(screen.getByText('Halaman 1 dari 2')).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: 'Halaman berikutnya' }));
    expect(await screen.findByText('user08')).toBeInTheDocument();
    expect(screen.queryByText('user00')).not.toBeInTheDocument();
  });

  describe('Tambah pengguna', () => {
    it('buka lalu tutup lewat tombol X atau Batal tidak mengirim permintaan', async () => {
      muatSemua();
      const tulis = rekam('post', '/admin/users', {});
      const { pengguna } = tampilkan();
      let dialog = await bukaTambah(pengguna);
      await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
      dialog = await bukaTambah(pengguna);
      await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
      expect(tulis).toHaveLength(0);
    });

    it('Escape menutup modal', async () => {
      muatSemua();
      const { pengguna } = tampilkan();
      await bukaTambah(pengguna);
      await pengguna.keyboard('{Escape}');
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    });

    it('alur buat user: mengirim POST dengan isian persis, menutup modal, memuat ulang, dan memberi toast', async () => {
      let muat = 0;
      muatSemua();
      server.use(http.get(`${API}/admin/users`, () => { muat += 1; return HttpResponse.json(PENGGUNA); }));
      const tulis = rekam('post', '/admin/users', { id: 9 });
      const { pengguna } = tampilkan();
      const dialog = await bukaTambah(pengguna);
      await pengguna.type(within(dialog).getByLabelText('Username'), 'andi_bdg');
      await pengguna.type(within(dialog).getByLabelText(/^Email/), 'andi@maju.test');
      await pengguna.type(within(dialog).getByLabelText(/^Password/), 'rahasia-uji-123');
      await pengguna.click(within(dialog).getByRole('button', { name: 'Tambah perusahaan' }));
      await pengguna.click(within(dialog).getByRole('checkbox', { name: /BR_02/ }));
      await pengguna.click(within(dialog).getByRole('button', { name: 'Buat User' }));
      await waitFor(() => expect(tulis).toHaveLength(1));
      expect(tulis[0].csrf).toBe('csrf-uji');
      expect(tulis[0].badan).toEqual({
        username: 'andi_bdg',
        email: 'andi@maju.test',
        password: 'rahasia-uji-123',
        role: 'user',
        branch_codes: [],
        company_roles: [{ company_code: 'C1', role: 'user', branch_codes: ['BR_02'] }],
      });
      expect(await screen.findByText("User 'andi_bdg' berhasil dibuat")).toBeInTheDocument();
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
      expect(muat).toBeGreaterThan(1);
    });

    it('validasi: username pendek dan tanpa perusahaan ditolak tanpa permintaan', async () => {
      muatSemua();
      const tulis = rekam('post', '/admin/users', {});
      const { pengguna } = tampilkan();
      const dialog = await bukaTambah(pengguna);
      // Tombol Buat User nonaktif selama belum ada penugasan perusahaan.
      expect(within(dialog).getByRole('button', { name: 'Buat User' })).toBeDisabled();
      await pengguna.click(within(dialog).getByRole('button', { name: 'Tambah perusahaan' }));
      await pengguna.type(within(dialog).getByLabelText('Username'), 'ab');
      await pengguna.type(within(dialog).getByLabelText(/^Password/), 'rahasia-uji-123');
      // Validasi bawaan peramban (minLength) menahan kirim; hapus supaya pesan aplikasi yang diuji.
      within(dialog).getByRole('button', { name: 'Buat User' }).closest('form').noValidate = true;
      await pengguna.click(within(dialog).getByRole('button', { name: 'Buat User' }));
      expect(await within(dialog).findByRole('alert')).toHaveTextContent('Username minimal 3 karakter.');
      expect(tulis).toHaveLength(0);
    });

    it('galat server saat menyimpan menampilkan detail lewat toast dan modal tetap terbuka', async () => {
      muatSemua();
      server.use(http.post(`${API}/admin/users`, () => HttpResponse.json({ detail: 'Username sudah dipakai.' }, { status: 409 })));
      const { pengguna } = tampilkan();
      const dialog = await bukaTambah(pengguna);
      await pengguna.type(within(dialog).getByLabelText('Username'), 'budi');
      await pengguna.type(within(dialog).getByLabelText(/^Password/), 'rahasia-uji-123');
      await pengguna.click(within(dialog).getByRole('button', { name: 'Tambah perusahaan' }));
      await pengguna.click(within(dialog).getByRole('button', { name: 'Buat User' }));
      expect(await screen.findByText('Username sudah dipakai.')).toBeInTheDocument();
      expect(screen.getByRole('dialog', { name: 'Tambah User Baru' })).toBeInTheDocument();
    });
  });

  it('Edit pengguna: username terkunci, PUT tanpa username dan tanpa password bila tidak diubah', async () => {
    muatSemua();
    const ubah = rekam('put', '/admin/users/1', {});
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Edit pengguna budi' }));
    const dialog = await screen.findByRole('dialog', { name: 'Edit User - budi' });
    expect(within(dialog).getByLabelText('Username')).toBeDisabled();
    const surel = within(dialog).getByLabelText(/^Email/);
    await pengguna.clear(surel);
    await pengguna.type(surel, 'budi.baru@maju.test');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Perubahan' }));
    await waitFor(() => expect(ubah).toHaveLength(1));
    expect(ubah[0].badan).toEqual({
      email: 'budi.baru@maju.test',
      role: 'user',
      branch_codes: [],
      company_roles: [peran],
    });
    expect(await screen.findByText("User 'budi' berhasil diperbarui")).toBeInTheDocument();
  });

  describe('konfirmasi status dan hapus', () => {
    it('Nonaktifkan: Batal dan tombol X tidak mengirim permintaan; konfirmasi mengirim PUT status', async () => {
      muatSemua();
      const status = rekam('put', '/admin/users/1/status', {});
      const { pengguna } = tampilkan();
      await pengguna.click(await screen.findByRole('button', { name: 'Nonaktifkan pengguna budi' }));
      let dialog = await screen.findByRole('dialog', { name: 'Nonaktifkan User?' });
      expect(dialog).toHaveTextContent('User budi tidak akan bisa login sampai diaktifkan kembali.');
      await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
      await pengguna.click(screen.getByRole('button', { name: 'Nonaktifkan pengguna budi' }));
      dialog = await screen.findByRole('dialog', { name: 'Nonaktifkan User?' });
      await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
      expect(status).toHaveLength(0);

      await pengguna.click(screen.getByRole('button', { name: 'Nonaktifkan pengguna budi' }));
      dialog = await screen.findByRole('dialog', { name: 'Nonaktifkan User?' });
      await pengguna.click(within(dialog).getByRole('button', { name: 'Nonaktifkan' }));
      await waitFor(() => expect(status).toHaveLength(1));
      expect(status[0].badan).toEqual({ is_active: false });
      expect(await screen.findByText("User 'budi' berhasil dinonaktifkan")).toBeInTheDocument();
    });

    it('akun nonaktif bisa diaktifkan: PUT status dengan is_active true', async () => {
      muatSemua();
      const status = rekam('put', '/admin/users/3/status', {});
      const { pengguna } = tampilkan();
      await pengguna.click(await screen.findByRole('button', { name: 'Aktifkan pengguna sari' }));
      const dialog = await screen.findByRole('dialog', { name: 'Aktifkan User?' });
      await pengguna.click(within(dialog).getByRole('button', { name: 'Aktifkan' }));
      await waitFor(() => expect(status).toHaveLength(1));
      expect(status[0].badan).toEqual({ is_active: true });
    });

    it('Hapus: peringatan permanen, Batal tidak menghapus, konfirmasi mengirim DELETE', async () => {
      muatSemua();
      const hapus = rekam('delete', '/admin/users/1', {});
      const { pengguna } = tampilkan();
      await pengguna.click(await screen.findByRole('button', { name: 'Hapus pengguna budi' }));
      let dialog = await screen.findByRole('dialog', { name: 'Hapus User?' });
      expect(dialog).toHaveTextContent('dihapus PERMANEN');
      await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
      expect(hapus).toHaveLength(0);
      await pengguna.click(screen.getByRole('button', { name: 'Hapus pengguna budi' }));
      dialog = await screen.findByRole('dialog', { name: 'Hapus User?' });
      await pengguna.click(within(dialog).getByRole('button', { name: 'Hapus' }));
      await waitFor(() => expect(hapus).toHaveLength(1));
      expect(hapus[0].csrf).toBe('csrf-uji');
      expect(await screen.findByText("User 'budi' berhasil dihapus")).toBeInTheDocument();
    });

    it('galat server saat menghapus menampilkan detailnya', async () => {
      muatSemua();
      server.use(http.delete(`${API}/admin/users/1`, () => HttpResponse.json({ detail: 'Akun masih dipakai.' }, { status: 409 })));
      const { pengguna } = tampilkan();
      await pengguna.click(await screen.findByRole('button', { name: 'Hapus pengguna budi' }));
      const dialog = await screen.findByRole('dialog', { name: 'Hapus User?' });
      await pengguna.click(within(dialog).getByRole('button', { name: 'Hapus' }));
      expect(await screen.findByText('Akun masih dipakai.')).toBeInTheDocument();
    });
  });
});
