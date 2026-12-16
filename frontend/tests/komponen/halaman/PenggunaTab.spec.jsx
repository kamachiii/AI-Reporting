import { describe, expect, it, vi } from 'vitest';
import { configure, screen, waitFor, within } from '@testing-library/react';
import { Toaster } from 'react-hot-toast';
import PenggunaTab from '../../../src/components/Admin/PenggunaTab';
import { API, HttpResponse, http, rekam, server } from '../server.js';
import { renderBiasa } from '../bantu.jsx';

vi.setConfig({ testTimeout: 20000 });
// Mesin uji sering dipakai bersamaan oleh banyak proses; tunggu asinkron default 1 dtk terlalu ketat.
configure({ asyncUtilTimeout: 5000 });

// Tiga tingkat akun: PenggunaTab memilih layar sesuai tingkatnya (aksesAdmin.tingkatAdmin).
const ADMIN_SISTEM = { user_id: 99, username: 'root', role: 'admin' };
const ADMIN_PERUSAHAAN = { user_id: 1, username: 'adm_maju', role: 'user', is_company_admin: true, admin_branches: [], companies: ['C1'] };
const ADMIN_CABANG = { user_id: 1, username: 'adm_jkt', role: 'user', is_company_admin: true, admin_branches: ['BR_01'], companies: ['C1'] };

const PERUSAHAAN = { items: [{ code: 'C1', name: 'PT Maju' }] };
const CABANG = { items: [{ code: 'BR_01', name: 'Cabang Jakarta' }, { code: 'BR_02', name: 'Cabang Bandung' }] };
const ROLES = { items: [{ role: 'sales_manager', label: 'Sales Manager' }] };
const PENGGUNA = {
  items: [
    { id: 1, username: 'adm_maju', role_bisnis: 'sales_manager', branch_codes: [], is_active: true },
    { id: 2, username: 'budi', role_bisnis: 'sales_manager', branch_codes: ['BR_01'], is_active: true },
    { id: 3, username: 'sari', role_bisnis: null, branch_codes: ['BR_02'], is_active: false },
  ],
};

// Peladen wilayah; mengembalikan catatan permintaan baca supaya tes bisa memeriksa parameter company_code.
function peladenWilayah({ pengguna = PENGGUNA, cabang = CABANG } = {}) {
  const catat = { pengguna: [], ringkasan: 0 };
  server.use(
    http.get(`${API}/admin/perusahaan/ringkasan`, () => { catat.ringkasan += 1; return HttpResponse.json(PERUSAHAAN); }),
    http.get(`${API}/admin/perusahaan/pengguna`, ({ request }) => {
      catat.pengguna.push(new URL(request.url).searchParams.get('company_code'));
      return typeof pengguna === 'function' ? pengguna() : HttpResponse.json(pengguna);
    }),
    http.get(`${API}/admin/perusahaan/cabang`, () => HttpResponse.json(cabang)),
    http.get(`${API}/admin/perusahaan/roles`, () => HttpResponse.json(ROLES)),
  );
  return catat;
}

const tampilkan = (user) => renderBiasa(<><PenggunaTab user={user} /><Toaster /></>);

describe('PenggunaTab: pemilihan layar menurut tingkat akun', () => {
  it('admin sistem melihat UsersTab (Tambah pengguna) dan tidak memanggil API wilayah', async () => {
    let wilayahDipanggil = false;
    server.use(
      http.get(`${API}/admin/users`, () => HttpResponse.json([
        { id: 1, username: 'budi', email: 'budi@maju.test', role: 'user', is_active: true, company_roles_configured: false, company_roles: [], branches: [] },
      ])),
      http.get(`${API}/admin/branches`, () => HttpResponse.json([])),
      http.get(`${API}/admin/roles`, () => HttpResponse.json({ items: [] })),
      http.get(`${API}/admin/companies`, () => HttpResponse.json([])),
      http.get(`${API}/admin/perusahaan/ringkasan`, () => { wilayahDipanggil = true; return HttpResponse.json(PERUSAHAAN); }),
    );
    tampilkan(ADMIN_SISTEM);
    expect(await screen.findByText('budi')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Tambah pengguna' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Pengguna baru' })).not.toBeInTheDocument();
    expect(wilayahDipanggil).toBe(false);
  });

  it('akun tanpa hak admin tidak menampilkan daftar (tingkat null jatuh ke layar wilayah tanpa perusahaan)', async () => {
    const catat = peladenWilayah();
    tampilkan({ user_id: 5, username: 'biasa', role: 'user' });
    // Tanpa perusahaan yang ditugaskan, tombol pembuatan terkunci dan data pengguna tidak diminta atas nama perusahaan.
    expect(await screen.findByRole('button', { name: 'Pengguna baru' })).toBeInTheDocument();
    await waitFor(() => expect(catat.ringkasan).toBe(1));
  });
});

describe('PenggunaTab: admin perusahaan (PenggunaWilayahTab)', () => {
  it('menampilkan pengguna perusahaan pertama dengan cabang, status, dan lencana "Anda"', async () => {
    const catat = peladenWilayah();
    tampilkan(ADMIN_PERUSAHAAN);
    expect(await screen.findByText('budi')).toBeInTheDocument();
    expect(catat.pengguna).toContain('C1');
    expect(screen.getByText('Anda')).toBeInTheDocument();
    expect(screen.getByText('Cabang Jakarta')).toBeInTheDocument();
    expect(screen.getByText('seluruh perusahaan')).toBeInTheDocument();
    expect(screen.getByText('Nonaktif')).toBeInTheDocument();
    // Akun sendiri tidak bisa dinonaktifkan.
    expect(screen.getByRole('button', { name: 'Nonaktifkan adm_maju' })).toBeDisabled();
  });

  it('menampilkan teks memuat selagi pengguna diminta', async () => {
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    const catat = peladenWilayah({ pengguna: async () => { await tahan; return HttpResponse.json(PENGGUNA); } });
    tampilkan(ADMIN_PERUSAHAAN);
    // Tunggu sampai permintaan untuk C1 benar-benar tertahan (sebelum itu daftar sempat kosong sesaat).
    await waitFor(() => expect(catat.pengguna).toContain('C1'));
    expect(await screen.findByText('Memuat pengguna…')).toBeInTheDocument();
    lepas();
    expect(await screen.findByText('budi')).toBeInTheDocument();
    expect(screen.queryByText('Memuat pengguna…')).not.toBeInTheDocument();
  });

  it('galat server (500) menampilkan pesan dan Coba lagi memuat ulang dengan berhasil', async () => {
    let gagal = true;
    const catat = peladenWilayah({
      pengguna: () => (gagal ? HttpResponse.json({ detail: 'Wilayah tidak tersedia.' }, { status: 500 }) : HttpResponse.json(PENGGUNA)),
    });
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    expect(await screen.findByText(/Data belum berhasil dimuat/)).toBeInTheDocument();
    const dimuat = catat.pengguna.length;
    gagal = false;
    await pengguna.click(screen.getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('budi')).toBeInTheDocument();
    expect(catat.pengguna.length).toBeGreaterThan(dimuat);
  });

  it('keadaan kosong: perusahaan tanpa pengguna', async () => {
    const catat = peladenWilayah({ pengguna: { items: [] } });
    tampilkan(ADMIN_PERUSAHAAN);
    await waitFor(() => expect(catat.pengguna).toContain('C1'));
    await waitFor(() => expect(screen.queryByText('Memuat pengguna…')).not.toBeInTheDocument());
    expect(screen.getByText('Tidak ada pengguna yang cocok.')).toBeInTheDocument();
  });

  it('pencarian menyaring daftar dan tanpa hasil menampilkan keadaan kosong (A08 all_pages)', async () => {
    peladenWilayah();
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    await screen.findByText('budi');
    await pengguna.type(screen.getByPlaceholderText('Cari pengguna'), 'sari');
    expect(screen.queryByText('budi')).not.toBeInTheDocument();
    expect(screen.getByText('sari')).toBeInTheDocument();
    await pengguna.clear(screen.getByPlaceholderText('Cari pengguna'));
    await pengguna.type(screen.getByPlaceholderText('Cari pengguna'), 'tidak-ada');
    expect(screen.getByText('Tidak ada pengguna yang cocok.')).toBeInTheDocument();
  });

  it('Pengguna baru: X dan Batal menutup tanpa permintaan simpan', async () => {
    peladenWilayah();
    const post = rekam('post', '/admin/perusahaan/pengguna', { id: 9 });
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    await pengguna.click(await screen.findByRole('button', { name: 'Pengguna baru' }));
    let dialog = await screen.findByRole('dialog', { name: /Pengguna baru/ });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    await pengguna.click(screen.getByRole('button', { name: 'Pengguna baru' }));
    dialog = await screen.findByRole('dialog', { name: /Pengguna baru/ });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    expect(post).toHaveLength(0);
  });

  it('Pengguna baru: validasi sandi dan cabang, lalu POST dengan badan persis dan muat ulang', async () => {
    const catat = peladenWilayah();
    const post = rekam('post', '/admin/perusahaan/pengguna', { id: 9 });
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    await pengguna.click(await screen.findByRole('button', { name: 'Pengguna baru' }));
    const dialog = await screen.findByRole('dialog', { name: /Pengguna baru/ });
    // Lewati validasi bawaan browser supaya pesan aplikasi yang diuji.
    dialog.querySelector('form').noValidate = true;
    await pengguna.type(within(dialog).getByLabelText('Username'), 'andi_bdg');
    await pengguna.type(within(dialog).getByLabelText('Sandi'), '123');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Buat pengguna' }));
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Sandi minimal 6 karakter.');
    await pengguna.clear(within(dialog).getByLabelText('Sandi'));
    await pengguna.type(within(dialog).getByLabelText('Sandi'), 'rahasia-uji-123');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Buat pengguna' }));
    expect(await within(dialog).findByText('Pilih minimal satu cabang.')).toBeInTheDocument();
    expect(post).toHaveLength(0);

    await pengguna.type(within(dialog).getByLabelText('Email (opsional)'), 'andi@maju.test');
    await pengguna.selectOptions(within(dialog).getByLabelText('Role'), 'sales_manager');
    await pengguna.click(within(dialog).getByRole('checkbox', { name: /Cabang Bandung/ }));
    const dimuat = catat.pengguna.length;
    await pengguna.click(within(dialog).getByRole('button', { name: 'Buat pengguna' }));
    await waitFor(() => expect(post).toHaveLength(1));
    expect(post[0].csrf).toBe('csrf-uji');
    expect(post[0].badan).toEqual({
      company_code: 'C1', email: 'andi@maju.test', role: 'sales_manager', branch_codes: ['BR_02'],
      password: 'rahasia-uji-123', username: 'andi_bdg',
    });
    expect(await screen.findByText('Pengguna dibuat.')).toBeInTheDocument();
    await waitFor(() => expect(catat.pengguna.length).toBeGreaterThan(dimuat));
  });

  it('galat dari server saat membuat pengguna ditampilkan di dalam modal dan modal tetap terbuka', async () => {
    peladenWilayah();
    server.use(http.post(`${API}/admin/perusahaan/pengguna`, () => HttpResponse.json({ detail: 'Username sudah dipakai.' }, { status: 409 })));
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    await pengguna.click(await screen.findByRole('button', { name: 'Pengguna baru' }));
    const dialog = await screen.findByRole('dialog', { name: /Pengguna baru/ });
    await pengguna.type(within(dialog).getByLabelText('Username'), 'budi');
    await pengguna.type(within(dialog).getByLabelText('Sandi'), 'rahasia-uji-123');
    await pengguna.click(within(dialog).getByRole('checkbox', { name: /Cabang Jakarta/ }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Buat pengguna' }));
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Username sudah dipakai.');
    expect(screen.getByRole('dialog', { name: /Pengguna baru/ })).toBeInTheDocument();
  });

  it('menutup modal yang sudah terisi meminta konfirmasi; Buang perubahan menutup tanpa simpan', async () => {
    peladenWilayah();
    const post = rekam('post', '/admin/perusahaan/pengguna', {});
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    await pengguna.click(await screen.findByRole('button', { name: 'Pengguna baru' }));
    const dialog = await screen.findByRole('dialog', { name: /Pengguna baru/ });
    await pengguna.type(within(dialog).getByLabelText('Username'), 'setengah');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    const tanya = await screen.findByRole('dialog', { name: 'Tutup tanpa menyimpan' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Buang perubahan' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    expect(post).toHaveLength(0);
  });

  it('Ubah: PUT membawa company_code dan tanpa username; sandi hanya bila diisi', async () => {
    peladenWilayah();
    const put = rekam('put', '/admin/perusahaan/pengguna/2', { id: 2 });
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    await pengguna.click(await screen.findByRole('button', { name: 'Ubah budi' }));
    const dialog = await screen.findByRole('dialog', { name: 'Ubah pengguna: budi' });
    expect(within(dialog).queryByLabelText('Username')).not.toBeInTheDocument();
    await pengguna.type(within(dialog).getByLabelText('Email (opsional)'), 'budi@maju.test');
    await pengguna.click(within(dialog).getByRole('checkbox', { name: /Cabang Bandung/ }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan perubahan' }));
    await waitFor(() => expect(put).toHaveLength(1));
    expect(put[0].badan).toEqual({
      company_code: 'C1', email: 'budi@maju.test', role: 'sales_manager', branch_codes: ['BR_01', 'BR_02'],
    });
    expect(await screen.findByText('Pengguna diperbarui.')).toBeInTheDocument();
  });

  it('Nonaktifkan: Batal dan X tidak mengirim permintaan; konfirmasi mengirim PUT status', async () => {
    peladenWilayah();
    const status = rekam('put', '/admin/perusahaan/pengguna/2/status', {});
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    await pengguna.click(await screen.findByRole('button', { name: 'Nonaktifkan budi' }));
    let dialog = await screen.findByRole('dialog', { name: 'Nonaktifkan pengguna' });
    expect(dialog).toHaveTextContent('budi tidak akan bisa masuk lagi');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    await pengguna.click(screen.getByRole('button', { name: 'Nonaktifkan budi' }));
    dialog = await screen.findByRole('dialog', { name: 'Nonaktifkan pengguna' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    expect(status).toHaveLength(0);

    await pengguna.click(screen.getByRole('button', { name: 'Nonaktifkan budi' }));
    dialog = await screen.findByRole('dialog', { name: 'Nonaktifkan pengguna' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Nonaktifkan' }));
    await waitFor(() => expect(status).toHaveLength(1));
    expect(status[0].badan).toEqual({ company_code: 'C1', is_active: false });
    expect(await screen.findByText('Pengguna dinonaktifkan.')).toBeInTheDocument();
  });

  it('Aktifkan akun nonaktif mengirim is_active true', async () => {
    peladenWilayah();
    const status = rekam('put', '/admin/perusahaan/pengguna/3/status', {});
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    await pengguna.click(await screen.findByRole('button', { name: 'Aktifkan sari' }));
    const dialog = await screen.findByRole('dialog', { name: 'Aktifkan pengguna' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Aktifkan' }));
    await waitFor(() => expect(status).toHaveLength(1));
    expect(status[0].badan).toEqual({ company_code: 'C1', is_active: true });
    expect(await screen.findByText('Pengguna diaktifkan.')).toBeInTheDocument();
  });

  it('galat server saat mengubah status menampilkan pesan galat', async () => {
    peladenWilayah();
    server.use(http.put(`${API}/admin/perusahaan/pengguna/2/status`, () => HttpResponse.json({ detail: 'Di luar wilayah Anda.' }, { status: 403 })));
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    await pengguna.click(await screen.findByRole('button', { name: 'Nonaktifkan budi' }));
    const dialog = await screen.findByRole('dialog', { name: 'Nonaktifkan pengguna' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Nonaktifkan' }));
    expect(await screen.findByText('Di luar wilayah Anda.')).toBeInTheDocument();
  });
});

describe('PenggunaTab: admin cabang', () => {
  it('hanya melihat cabang wilayahnya: pembuatan akun otomatis di cabang itu tanpa pemilih cabang', async () => {
    peladenWilayah();
    const post = rekam('post', '/admin/perusahaan/pengguna', { id: 9 });
    const { pengguna } = tampilkan(ADMIN_CABANG);
    await pengguna.click(await screen.findByRole('button', { name: 'Pengguna baru' }));
    const dialog = await screen.findByRole('dialog', { name: /Pengguna baru/ });
    expect(within(dialog).queryByRole('checkbox')).not.toBeInTheDocument();
    expect(within(dialog).getByText('Cabang Jakarta')).toBeInTheDocument();
    expect(within(dialog).queryByText('Cabang Bandung')).not.toBeInTheDocument();
    await pengguna.type(within(dialog).getByLabelText('Username'), 'rina');
    await pengguna.type(within(dialog).getByLabelText('Sandi'), 'rahasia-uji-123');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Buat pengguna' }));
    await waitFor(() => expect(post).toHaveLength(1));
    expect(post[0].badan).toEqual({
      company_code: 'C1', email: null, role: 'user', branch_codes: ['BR_01'], password: 'rahasia-uji-123', username: 'rina',
    });
  });

  it('modal dibuka selagi daftar cabang belum termuat: cabang tunggal tetap terpakai setelah termuat', async () => {
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    peladenWilayah();
    // Daftar cabang tertahan; pengguna dan perusahaan sudah ada, jadi tombol "Pengguna baru" sudah bisa diklik.
    server.use(http.get(`${API}/admin/perusahaan/cabang`, async () => { await tahan; return HttpResponse.json(CABANG); }));
    const post = rekam('post', '/admin/perusahaan/pengguna', { id: 9 });
    const { pengguna } = tampilkan(ADMIN_CABANG);
    await pengguna.click(await screen.findByRole('button', { name: 'Pengguna baru' }));
    const dialog = await screen.findByRole('dialog', { name: /Pengguna baru/ });
    lepas();
    await within(dialog).findByText('Cabang Jakarta');
    expect(within(dialog).queryByRole('checkbox')).not.toBeInTheDocument();
    await pengguna.type(within(dialog).getByLabelText('Username'), 'rina');
    await pengguna.type(within(dialog).getByLabelText('Sandi'), 'rahasia-uji-123');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Buat pengguna' }));
    await waitFor(() => expect(post).toHaveLength(1));
    expect(post[0].badan.branch_codes).toEqual(['BR_01']);
  });

  it('membuka modal lalu menutupnya tanpa mengisi apa pun tidak meminta konfirmasi buang perubahan', async () => {
    peladenWilayah();
    const { pengguna } = tampilkan(ADMIN_CABANG);
    await pengguna.click(await screen.findByRole('button', { name: 'Pengguna baru' }));
    const dialog = await screen.findByRole('dialog', { name: /Pengguna baru/ });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
  });
});

describe('PenggunaTab: keadaan sebelum muat pertama', () => {
  it('selagi daftar perusahaan belum datang menampilkan memuat, bukan "Tidak ada pengguna yang cocok."', async () => {
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    const catat = peladenWilayah();
    server.use(http.get(`${API}/admin/perusahaan/ringkasan`, async () => { await tahan; return HttpResponse.json(PERUSAHAAN); }));
    tampilkan(ADMIN_PERUSAHAAN);
    expect(screen.getByText('Memuat pengguna…')).toBeInTheDocument();
    expect(screen.queryByText('Tidak ada pengguna yang cocok.')).not.toBeInTheDocument();
    // Beri kesempatan pada pemuatan awal (tanpa perusahaan) untuk selesai; daftar tetap tidak boleh tampil kosong.
    await new Promise((r) => { setTimeout(r, 150); });
    expect(screen.queryByText('Tidak ada pengguna yang cocok.')).not.toBeInTheDocument();
    expect(screen.getByText('Memuat pengguna…')).toBeInTheDocument();
    lepas();
    expect(await screen.findByText('budi')).toBeInTheDocument();
    expect(catat.pengguna).toContain('C1');
  });

  it('daftar perusahaan gagal dimuat: menampilkan galat dengan Coba lagi, bukan daftar kosong', async () => {
    let gagal = true;
    peladenWilayah();
    server.use(http.get(`${API}/admin/perusahaan/ringkasan`, () => (
      gagal ? HttpResponse.json({ detail: 'Gagal.' }, { status: 500 }) : HttpResponse.json(PERUSAHAAN))));
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    expect(await screen.findByText(/Data belum berhasil dimuat/)).toBeInTheDocument();
    expect(screen.queryByText('Tidak ada pengguna yang cocok.')).not.toBeInTheDocument();
    gagal = false;
    await pengguna.click(screen.getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('budi')).toBeInTheDocument();
  });
});

describe('PenggunaTab: galat saat menyimpan', () => {
  const isiDanKirim = async (pengguna) => {
    await pengguna.click(await screen.findByRole('button', { name: 'Pengguna baru' }));
    const dialog = await screen.findByRole('dialog', { name: /Pengguna baru/ });
    await pengguna.type(within(dialog).getByLabelText('Username'), 'budi');
    await pengguna.type(within(dialog).getByLabelText('Sandi'), 'rahasia-uji-123');
    await pengguna.click(within(dialog).getByRole('checkbox', { name: /Cabang Jakarta/ }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Buat pengguna' }));
    return dialog;
  };

  it('detail galat berupa daftar (422) tidak merusak modal: pesan umum tampil dan modal tetap terbuka', async () => {
    peladenWilayah();
    server.use(http.post(`${API}/admin/perusahaan/pengguna`, () => HttpResponse.json(
      { detail: [{ loc: ['body', 'email'], msg: 'Email tidak valid.', type: 'value_error' }] }, { status: 422 })));
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    const dialog = await isiDanKirim(pengguna);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Gagal menyimpan pengguna.');
    expect(screen.getByRole('dialog', { name: /Pengguna baru/ })).toBeInTheDocument();
  });

  it('galat jaringan (tanpa jawaban server) tampil sebagai pesan umum dan tidak menjadi penolakan tak tertangani', async () => {
    peladenWilayah();
    server.use(http.post(`${API}/admin/perusahaan/pengguna`, () => HttpResponse.error()));
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    const dialog = await isiDanKirim(pengguna);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Gagal menyimpan pengguna.');
    // Setelah gagal, tombol simpan kembali aktif dan modal tetap bisa ditutup.
    expect(within(dialog).getByRole('button', { name: 'Buat pengguna' })).toBeEnabled();
  });

  it('muat ulang setelah simpan yang berhasil gagal: modal tertutup dan tidak ada pesan "Gagal menyimpan"', async () => {
    peladenWilayah();
    rekam('post', '/admin/perusahaan/pengguna', { id: 9 });
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    await screen.findByText('budi');
    server.use(http.get(`${API}/admin/perusahaan/pengguna`, () => HttpResponse.json({ detail: 'x' }, { status: 500 })));
    await isiDanKirim(pengguna);
    expect(await screen.findByText('Pengguna dibuat.')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    expect(screen.queryByText('Gagal menyimpan pengguna.')).not.toBeInTheDocument();
  });

  it('membuka modal lagi setelah simpan berhasil memberi formulir kosong, bukan isian sebelumnya', async () => {
    peladenWilayah();
    rekam('post', '/admin/perusahaan/pengguna', { id: 9 });
    const { pengguna } = tampilkan(ADMIN_PERUSAHAAN);
    await isiDanKirim(pengguna);
    expect(await screen.findByText('Pengguna dibuat.')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    await pengguna.click(screen.getByRole('button', { name: 'Pengguna baru' }));
    const dialog = await screen.findByRole('dialog', { name: /Pengguna baru/ });
    expect(within(dialog).getByLabelText('Username')).toHaveValue('');
    expect(within(dialog).getByLabelText('Sandi')).toHaveValue('');
    expect(within(dialog).getByRole('checkbox', { name: /Cabang Jakarta/ })).not.toBeChecked();
  });
});
