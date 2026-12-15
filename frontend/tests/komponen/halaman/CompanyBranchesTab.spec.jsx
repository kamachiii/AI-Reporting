// Tes halaman Perusahaan & Cabang (CompanyBranchesTab + company/ + branch/ + ConnectDbModal).
// Backend dipalsukan dengan MSW; keadaan palsu (`dunia`) berubah ketika tes menyimpan/menghapus, sehingga
// "daftar dimuat ulang" diperiksa dari baris yang muncul, bukan sekadar dari jumlah panggilan.
// Memuat skenario e2e: company-active-parent-gate.spec.mjs dan localhost-admin-branch-detail.spec.mjs.
import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import CompanyBranchesTab from '../../../src/components/Admin/CompanyBranchesTab';
import { server, http, HttpResponse, API } from '../server.js';
import { renderAdmin, ambil, tahan, galat500, tulis } from './bantuAdmin.jsx';

// Alur banyak langkah dengan modal bertumpuk bisa melewati batas 5 dtk bawaan saat seluruh suite berjalan bersama.
vi.setConfig({ testTimeout: 20000 });

const PERUSAHAAN = [
  { code: 'CO_01', name: 'Company One', address: 'Jl. Satu 1', is_active: true },
  { code: 'CO_02', name: 'Company Dua', address: '', is_active: true },
];
const CABANG = [
  { code: 'BR_ACTIVE', name: 'Branch Active', company_code: 'CO_01', address: '', is_active: true },
  { code: 'BR_DISABLED', name: 'Branch Disabled', company_code: 'CO_01', address: '', is_active: false },
];

// Pasang keempat GET dasar dengan keadaan yang bisa diubah tes.
function pasangDunia(awal = {}) {
  const dunia = { companies: [...PERUSAHAAN], branches: [...CABANG], connections: [], tenants: [], ...awal };
  const dibaca = {
    companies: ambil('/admin/companies', () => dunia.companies),
    branches: ambil('/admin/branches', () => dunia.branches),
    connections: ambil('/admin/db-connections', () => dunia.connections),
    tenants: ambil('/admin/tenants', () => dunia.tenants),
    status: ambil('/admin/db-connections/status', () => Object.fromEntries(dunia.connections.map((c) => [String(c.id), { status: 'connected' }]))),
  };
  return { dunia, dibaca };
}

const bukaTab = async (pengguna, nama) => { await pengguna.click(await screen.findByRole('tab', { name: nama })); };
const bukaMenu = async (pengguna, kode, butir) => {
  await pengguna.click(await screen.findByRole('button', { name: `Aksi lainnya untuk ${kode}` }));
  await pengguna.click(await screen.findByRole('menuitem', { name: butir }));
};
const tungguDialogTutup = async () => { await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument()); };

describe('CompanyBranchesTab: memuat dan keadaan halaman', () => {
  it('menampilkan perusahaan setelah data dimuat, lengkap dengan jumlah di tab', async () => {
    pasangDunia();
    renderAdmin(<CompanyBranchesTab />);

    expect(await screen.findByText('Company One')).toBeInTheDocument();
    expect(screen.getByText('Company Dua')).toBeInTheDocument();
    expect(screen.getByText('Jl. Satu 1')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /^Perusahaan\s*2$/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: /Cabang \/ Dealer\s*2/ })).toBeInTheDocument();
  });

  it('menampilkan kerangka memuat sampai semua data tiba', async () => {
    pasangDunia();
    const lepas = tahan('get', '/admin/companies', PERUSAHAAN);
    renderAdmin(<CompanyBranchesTab />);

    expect(screen.getByRole('status')).toHaveTextContent('Memuat data…');
    expect(screen.queryByText('Company One')).not.toBeInTheDocument();

    lepas();
    expect(await screen.findByText('Company One')).toBeInTheDocument();
    expect(screen.queryByText('Memuat data…')).not.toBeInTheDocument();
  });

  it('galat server menampilkan pesan galat, bukan daftar kosong, dan "Coba lagi" memuat ulang', async () => {
    pasangDunia();
    galat500('get', '/admin/companies');
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);

    const peringatan = await screen.findByRole('alert');
    expect(peringatan).toHaveTextContent('Gagal memuat perusahaan & cabang');
    expect(peringatan).toHaveTextContent('Ini bukan berarti daftarnya kosong');
    expect(screen.queryByText('Belum ada perusahaan')).not.toBeInTheDocument();

    ambil('/admin/companies', PERUSAHAAN);
    await pengguna.click(screen.getByRole('button', { name: 'Coba lagi' }));

    expect(await screen.findByText('Company One')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('format balasan yang bukan daftar diperlakukan sebagai galat', async () => {
    pasangDunia();
    ambil('/admin/companies', { bukan: 'daftar' });
    renderAdmin(<CompanyBranchesTab />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Gagal memuat perusahaan & cabang');
  });

  it('keadaan kosong: perusahaan dan cabang menampilkan ajakan menambah', async () => {
    pasangDunia({ companies: [], branches: [] });
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);

    expect(await screen.findByText('Belum ada perusahaan')).toBeInTheDocument();
    await bukaTab(pengguna, /Cabang \/ Dealer/);
    expect(await screen.findByText('Belum ada cabang')).toBeInTheDocument();
  });

  it('pencarian menyaring perusahaan setelah jeda, dan hasil kosong memakai keadaan kosong', async () => {
    pasangDunia();
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await screen.findByText('Company One');

    await pengguna.type(screen.getByRole('searchbox', { name: 'Cari perusahaan' }), 'Dua');
    await waitFor(() => expect(screen.queryByText('Company One')).not.toBeInTheDocument());
    expect(screen.getByText('Company Dua')).toBeInTheDocument();

    await pengguna.clear(screen.getByRole('searchbox', { name: 'Cari perusahaan' }));
    await pengguna.type(screen.getByRole('searchbox', { name: 'Cari perusahaan' }), 'tidak-ada');
    expect(await screen.findByText('Belum ada perusahaan')).toBeInTheDocument();
  });
});

describe('CompanyBranchesTab: perusahaan', () => {
  it('menambah perusahaan: badan POST persis, modal tertutup, daftar dimuat ulang', async () => {
    const { dunia, dibaca } = pasangDunia();
    const post = tulis('post', '/admin/companies', (badan) => { dunia.companies = [...dunia.companies, badan]; });
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await screen.findByText('Company One');
    const bacaAwal = dibaca.companies.jumlah;

    await pengguna.click(screen.getByRole('button', { name: /Tambah Perusahaan/ }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('heading', { name: 'Tambah Perusahaan Baru' })).toBeInTheDocument();
    await pengguna.type(within(dialog).getByPlaceholderText('CMP_01'), 'CO_99');
    await pengguna.type(within(dialog).getByPlaceholderText('AutoDealer Corp'), 'Perusahaan Baru');
    await pengguna.type(within(dialog).getByPlaceholderText('Jl. Sudirman No. 1'), 'Jl. Baru 9');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Perusahaan' }));

    expect(await screen.findByText('Perusahaan berhasil ditambahkan!')).toBeInTheDocument();
    expect(post).toHaveLength(1);
    expect(post[0].badan).toEqual({ code: 'CO_99', name: 'Perusahaan Baru', address: 'Jl. Baru 9', is_active: true });
    expect(post[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Perusahaan Baru')).toBeInTheDocument();
    expect(dibaca.companies.jumlah).toBe(bacaAwal + 1);
    await tungguDialogTutup();
  });

  it('validasi: kode dan nama wajib, tanpa itu tidak ada permintaan yang dikirim', async () => {
    pasangDunia();
    const post = tulis('post', '/admin/companies');
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await screen.findByText('Company One');

    await pengguna.click(screen.getByRole('button', { name: /Tambah Perusahaan/ }));
    const dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Perusahaan' }));

    expect(post).toHaveLength(0);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(within(dialog).getByPlaceholderText('CMP_01')).toBeInvalid();
  });

  it('tombol X dan Batal pada formulir menutup modal tanpa mengirim permintaan', async () => {
    pasangDunia();
    const post = tulis('post', '/admin/companies');
    const put = tulis('put', '/admin/companies/CO_01');
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await screen.findByText('Company One');

    await pengguna.click(screen.getByRole('button', { name: /Tambah Perusahaan/ }));
    let dialog = await screen.findByRole('dialog');
    await pengguna.type(within(dialog).getByPlaceholderText('CMP_01'), 'CO_X');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tungguDialogTutup();

    await pengguna.click(screen.getByRole('button', { name: 'Edit CO_01' }));
    dialog = await screen.findByRole('dialog');
    await pengguna.type(within(dialog).getByPlaceholderText('AutoDealer Corp'), ' diubah');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();

    expect(post).toHaveLength(0);
    expect(put).toHaveLength(0);
    expect(screen.getByText('Company One')).toBeInTheDocument();
  });

  it('mengubah perusahaan: kode terkunci dan PUT membawa isian baru', async () => {
    const { dunia } = pasangDunia();
    const put = tulis('put', '/admin/companies/CO_01', (badan) => {
      dunia.companies = dunia.companies.map((c) => (c.code === 'CO_01' ? { ...c, ...badan } : c));
    });
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await screen.findByText('Company One');

    await pengguna.click(screen.getByRole('button', { name: 'Edit CO_01' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('heading', { name: 'Edit Perusahaan' })).toBeInTheDocument();
    expect(within(dialog).getByPlaceholderText('CMP_01')).toBeDisabled();
    const nama = within(dialog).getByPlaceholderText('AutoDealer Corp');
    await pengguna.clear(nama);
    await pengguna.type(nama, 'Company Satu Baru');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Update Perusahaan' }));

    expect(await screen.findByText('Company Satu Baru')).toBeInTheDocument();
    expect(put).toHaveLength(1);
    expect(put[0].badan).toEqual({ code: 'CO_01', name: 'Company Satu Baru', address: 'Jl. Satu 1', is_active: true });
    expect(screen.getByText('Perusahaan berhasil diperbarui!')).toBeInTheDocument();
  });

  it('galat simpan dari server tampil sebagai pesan dan modal tetap terbuka', async () => {
    pasangDunia();
    server.use(http.post(`${API}/admin/companies`, () => HttpResponse.json({ detail: 'Kode sudah dipakai' }, { status: 409 })));
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await screen.findByText('Company One');

    await pengguna.click(screen.getByRole('button', { name: /Tambah Perusahaan/ }));
    const dialog = await screen.findByRole('dialog');
    await pengguna.type(within(dialog).getByPlaceholderText('CMP_01'), 'CO_01');
    await pengguna.type(within(dialog).getByPlaceholderText('AutoDealer Corp'), 'Duplikat');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Perusahaan' }));

    expect(await screen.findByText('Kode sudah dipakai')).toBeInTheDocument();
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('menghapus perusahaan hanya setelah konfirmasi; Batal dan X tidak mengirim DELETE', async () => {
    const { dunia } = pasangDunia();
    const hapus = tulis('delete', '/admin/companies/CO_02', () => { dunia.companies = dunia.companies.filter((c) => c.code !== 'CO_02'); });
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await screen.findByText('Company Dua');

    await bukaMenu(pengguna, 'CO_02', /Hapus/);
    let dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Hapus Perusahaan?')).toBeInTheDocument();
    expect(within(dialog).getByText(/Perusahaan CO_02 beserta semua cabang di bawahnya akan dihapus permanen/)).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();

    await bukaMenu(pengguna, 'CO_02', /Hapus/);
    dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tungguDialogTutup();
    expect(hapus).toHaveLength(0);

    await bukaMenu(pengguna, 'CO_02', /Hapus/);
    dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Hapus' }));

    expect(await screen.findByText('Perusahaan berhasil dihapus')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText('Company Dua')).not.toBeInTheDocument());
    expect(hapus).toHaveLength(1);
    expect(hapus[0].csrf).toBe('csrf-uji');
  });

  it('menolak hapus karena masih ada tenant: pesan galat server tampil dengan tombol ke menu Tenant', async () => {
    pasangDunia();
    server.use(http.delete(`${API}/admin/companies/CO_02`, () => HttpResponse.json({ detail: 'Masih ada tenant terhubung' }, { status: 409 })));
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await screen.findByText('Company Dua');
    const diminta = [];
    const dengar = (e) => diminta.push(e.detail);
    window.addEventListener('dms-navigate', dengar);

    await bukaMenu(pengguna, 'CO_02', /Hapus/);
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Hapus' }));
    await pengguna.click(await screen.findByRole('button', { name: 'Ke menu Tenant' }));
    window.removeEventListener('dms-navigate', dengar);

    expect(diminta).toEqual(['tenants']);
    expect(screen.getByText('Company Dua')).toBeInTheDocument();
  });
});

// Port: company-active-parent-gate.spec.mjs
describe('CompanyBranchesTab: jeda perusahaan menjadi gerbang akses cabang', () => {
  it('menjeda lalu mengaktifkan perusahaan tanpa mengubah status tiap cabang', async () => {
    const { dunia } = pasangDunia();
    const putPerusahaan = tulis('put', '/admin/companies/CO_01', (badan) => {
      dunia.companies = dunia.companies.map((c) => (c.code === 'CO_01' ? { ...c, ...badan } : c));
    });
    const putCabang = tulis('put', '/admin/branches/:kode/status');
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await screen.findByText('Company One');

    await bukaMenu(pengguna, 'CO_01', /Nonaktifkan/);
    const tanya = await screen.findByRole('dialog');
    expect(within(tanya).getByText(/Status aktif\/nonaktif tiap cabang tetap tersimpan/)).toBeInTheDocument();
    await pengguna.click(within(tanya).getByRole('button', { name: 'Jeda perusahaan' }));

    expect(await screen.findByText('Perusahaan berhasil dinonaktifkan')).toBeInTheDocument();
    expect(putPerusahaan).toHaveLength(1);
    expect(putPerusahaan[0].badan).toEqual({ name: 'Company One', address: 'Jl. Satu 1', is_active: false });
    expect(await screen.findByText('Nonaktif')).toBeInTheDocument();
    await tungguDialogTutup();

    await bukaTab(pengguna, /Cabang \/ Dealer/);
    expect(await screen.findByText('Perusahaan dijeda')).toBeInTheDocument();
    expect(screen.getByText('Cabang & perusahaan nonaktif')).toBeInTheDocument();

    await bukaTab(pengguna, /^Perusahaan/);
    await bukaMenu(pengguna, 'CO_01', /Aktifkan/);
    const tanyaLagi = await screen.findByRole('dialog');
    expect(within(tanyaLagi).getByText(/Cabang yang statusnya sendiri nonaktif akan tetap nonaktif/)).toBeInTheDocument();
    await pengguna.click(within(tanyaLagi).getByRole('button', { name: 'Aktifkan perusahaan' }));
    expect(await screen.findByText('Perusahaan berhasil diaktifkan')).toBeInTheDocument();
    expect(putPerusahaan[1].badan).toEqual({ name: 'Company One', address: 'Jl. Satu 1', is_active: true });
    await tungguDialogTutup();

    await bukaTab(pengguna, /Cabang \/ Dealer/);
    expect(await screen.findByText('Aktif', { exact: true })).toBeInTheDocument();
    expect(screen.getByText('Nonaktif', { exact: true })).toBeInTheDocument();
    expect(screen.queryByText('Perusahaan dijeda')).not.toBeInTheDocument();
    expect(putCabang).toHaveLength(0);
  });

  it('Batal pada konfirmasi jeda perusahaan tidak mengirim permintaan', async () => {
    pasangDunia();
    const put = tulis('put', '/admin/companies/CO_01');
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await screen.findByText('Company One');

    await bukaMenu(pengguna, 'CO_01', /Nonaktifkan/);
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();
    expect(put).toHaveLength(0);
  });
});

describe('CompanyBranchesTab: cabang', () => {
  it('menampilkan cabang dengan perusahaan induk dan status', async () => {
    pasangDunia();
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);

    const barisAktif = (await screen.findByText('BR_ACTIVE')).closest('tr');
    expect(within(barisAktif).getByText('Branch Active')).toBeInTheDocument();
    expect(within(barisAktif).getByText('Company One')).toBeInTheDocument();
    expect(within(barisAktif).getByText('Aktif')).toBeInTheDocument();
    expect(within(barisAktif).getByRole('button', { name: /Hubungkan Database/ })).toBeEnabled();
    const barisNon = screen.getByText('BR_DISABLED').closest('tr');
    expect(within(barisNon).getByText('Nonaktif')).toBeInTheDocument();
    expect(within(barisNon).getByRole('button', { name: /Hubungkan Database/ })).toBeDisabled();
  });

  it('menambah cabang: perusahaan wajib dipilih, lalu POST membawa kode perusahaan terpilih', async () => {
    const { dunia } = pasangDunia();
    const post = tulis('post', '/admin/branches', (badan) => { dunia.branches = [...dunia.branches, badan]; });
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);
    await screen.findByText('BR_ACTIVE');

    await pengguna.click(screen.getByRole('button', { name: /Tambah Cabang/ }));
    const dialog = await screen.findByRole('dialog');
    await pengguna.type(within(dialog).getByPlaceholderText('JKT_01'), 'JKT_01');
    await pengguna.type(within(dialog).getByPlaceholderText('Jakarta'), 'Jakarta Pusat');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Cabang' }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Pilih perusahaan dulu.');
    expect(post).toHaveLength(0);

    await pengguna.click(within(dialog).getByRole('button', { name: /Perusahaan: Pilih perusahaan/ }));
    await pengguna.click(await screen.findByRole('option', { name: /Company Dua/ }));
    await pengguna.type(within(dialog).getByPlaceholderText('Jl. Sudirman No. 1'), 'Jl. Merdeka 5');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Cabang' }));

    expect(await screen.findByText('Cabang berhasil ditambahkan!')).toBeInTheDocument();
    expect(post).toHaveLength(1);
    expect(post[0].badan).toEqual({ code: 'JKT_01', name: 'Jakarta Pusat', company_code: 'CO_02', address: 'Jl. Merdeka 5', is_active: true });
    expect(await screen.findByText('JKT_01')).toBeInTheDocument();
    await tungguDialogTutup();
  });

  it('pemilih perusahaan hanya menawarkan perusahaan aktif', async () => {
    pasangDunia({ companies: [...PERUSAHAAN, { code: 'CO_03', name: 'Company Mati', address: '', is_active: false }] });
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);
    await screen.findByText('BR_ACTIVE');

    await pengguna.click(screen.getByRole('button', { name: /Tambah Cabang/ }));
    const dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: /Perusahaan: Pilih perusahaan/ }));
    const pilihan = await screen.findAllByRole('option');
    expect(pilihan.map((o) => o.textContent)).toEqual(expect.arrayContaining([expect.stringContaining('Company One'), expect.stringContaining('Company Dua')]));
    expect(screen.queryByRole('option', { name: /Company Mati/ })).not.toBeInTheDocument();
  });

  it('menonaktifkan cabang lewat konfirmasi memanggil endpoint status khusus', async () => {
    const { dunia } = pasangDunia();
    const put = tulis('put', '/admin/branches/BR_ACTIVE/status', (badan) => {
      dunia.branches = dunia.branches.map((b) => (b.code === 'BR_ACTIVE' ? { ...b, is_active: badan.is_active } : b));
    });
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);
    await screen.findByText('BR_ACTIVE');

    await bukaMenu(pengguna, 'BR_ACTIVE', /Nonaktifkan Cabang/);
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(/Data dan pemetaan database tetap tersimpan/)).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Jeda cabang' }));

    expect(await screen.findByText('Cabang BR_ACTIVE berhasil dinonaktifkan')).toBeInTheDocument();
    expect(put).toHaveLength(1);
    expect(put[0].badan).toEqual({ is_active: false });
    await waitFor(() => expect(screen.getAllByText('Nonaktif')).toHaveLength(2));
  });

  it('menghapus cabang: DELETE hanya setelah konfirmasi', async () => {
    const { dunia } = pasangDunia();
    const hapus = tulis('delete', '/admin/branches/BR_DISABLED', () => { dunia.branches = dunia.branches.filter((b) => b.code !== 'BR_DISABLED'); });
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);
    await screen.findByText('BR_DISABLED');

    await bukaMenu(pengguna, 'BR_DISABLED', /Hapus Cabang/);
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();
    expect(hapus).toHaveLength(0);

    await bukaMenu(pengguna, 'BR_DISABLED', /Hapus Cabang/);
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Hapus' }));
    expect(await screen.findByText('Cabang berhasil dihapus')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText('BR_DISABLED')).not.toBeInTheDocument());
    expect(hapus).toHaveLength(1);
  });

  it('menghubungkan database ke cabang: pilih kartu, POST /admin/tenants, daftar dimuat ulang', async () => {
    const { dunia } = pasangDunia({
      connections: [{ id: 1, name: 'DB Utama', db_name: 'dms_utama', engine: 'postgresql', is_active: true, used_by: 0 }],
    });
    const post = tulis('post', '/admin/tenants', (badan) => {
      dunia.tenants = [{ branch_code: badan.branch_code, db_connection_id: badan.db_connection_id, db_name_label: 'DB Utama', db_host: 'db.lokal', db_port: 5432, db_name: 'dms_utama' }];
    });
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);
    const baris = (await screen.findByText('BR_ACTIVE')).closest('tr');

    await pengguna.click(within(baris).getByRole('button', { name: /Hubungkan Database/ }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('heading', { name: 'Hubungkan Database' })).toBeInTheDocument();
    const simpan = within(dialog).getByRole('button', { name: 'Hubungkan' });
    expect(simpan).toBeDisabled();
    await pengguna.click(await within(dialog).findByRole('button', { name: /DB Utama/ }));
    await pengguna.click(simpan);

    expect(await screen.findByText('Database berhasil dihubungkan ke cabang')).toBeInTheDocument();
    expect(post).toHaveLength(1);
    expect(post[0].badan).toEqual({ branch_code: 'BR_ACTIVE', db_connection_id: 1 });
    await waitFor(() => expect(within(screen.getByText('BR_ACTIVE').closest('tr')).getByText('DB Utama')).toBeInTheDocument());
    await tungguDialogTutup();
  });

  it('memutus koneksi database cabang membutuhkan konfirmasi; X pada konfirmasi tidak mengirim DELETE', async () => {
    const { dunia } = pasangDunia({
      connections: [{ id: 1, name: 'DB Utama', db_name: 'dms_utama', engine: 'postgresql', is_active: true, used_by: 1 }],
      tenants: [{ branch_code: 'BR_ACTIVE', db_connection_id: 1, db_name_label: 'DB Utama', db_host: 'db.lokal', db_port: 5432, db_name: 'dms_utama' }],
    });
    const hapus = tulis('delete', '/admin/tenants/BR_ACTIVE', () => { dunia.tenants = []; });
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);
    await screen.findByText('BR_ACTIVE');

    await pengguna.click(screen.getByRole('button', { name: 'Putuskan koneksi database BR_ACTIVE' }));
    let dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Putuskan Koneksi Database?')).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tungguDialogTutup();
    expect(hapus).toHaveLength(0);

    await pengguna.click(screen.getByRole('button', { name: 'Putuskan koneksi database BR_ACTIVE' }));
    dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Putuskan' }));
    expect(await screen.findByText('Koneksi database cabang BR_ACTIVE berhasil diputus')).toBeInTheDocument();
    expect(hapus).toHaveLength(1);
    await waitFor(() => expect(within(screen.getByText('BR_ACTIVE').closest('tr')).getByRole('button', { name: /Hubungkan Database/ })).toBeInTheDocument());
  });

  it('uji koneksi cabang mengirim POST dan menampilkan hasilnya', async () => {
    pasangDunia({
      connections: [{ id: 1, name: 'DB Utama', db_name: 'dms_utama', engine: 'postgresql', is_active: true, used_by: 1 }],
      tenants: [{ branch_code: 'BR_ACTIVE', db_connection_id: 1, db_name_label: 'DB Utama', db_host: 'db.lokal', db_port: 5432, db_name: 'dms_utama' }],
    });
    const uji = tulis('post', '/admin/tenants/BR_ACTIVE/test-connection', () => ({ status: 'connected' }));
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);
    await screen.findByText('BR_ACTIVE');

    await pengguna.click(screen.getByRole('button', { name: 'Uji koneksi BR_ACTIVE' }));
    expect(await screen.findByText('Koneksi berhasil!')).toBeInTheDocument();
    expect(uji).toHaveLength(1);
  });

  it('kegagalan pemeriksaan status koneksi tidak menyembunyikan daftar cabang', async () => {
    pasangDunia({
      connections: [{ id: 1, name: 'DB Utama', db_name: 'dms_utama', engine: 'postgresql', is_active: true, used_by: 1 }],
    });
    galat500('get', '/admin/db-connections/status');
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);

    expect(await screen.findByText('BR_ACTIVE')).toBeInTheDocument();
    const peringatan = await screen.findByRole('alert');
    expect(peringatan).toHaveTextContent('Status koneksi belum dapat diperiksa');
    expect(peringatan).toHaveTextContent('Kegagalan pemeriksaan belum membuktikan database terputus');
  });
});

// Port: localhost-admin-branch-detail.spec.mjs (bagian fungsional; ukuran/overflow butuh tata letak peramban).
describe('CompanyBranchesTab: detail cabang dan perusahaan', () => {
  const NAMA_PANJANG = `tenant_${'very_long_database_segment_'.repeat(8)}`;
  const dunia = {
    companies: [{ code: 'MOCK_CO', name: 'Mock Company', address: '', is_active: true }],
    branches: [{ code: 'MOCK_BR', name: 'Mock Branch', company_code: 'MOCK_CO', address: '', is_active: true }],
    connections: [{ id: 1, name: NAMA_PANJANG, db_name: NAMA_PANJANG, engine: 'postgresql', is_active: true, used_by: 1 }],
    tenants: [{
      branch_code: 'MOCK_BR', db_connection_id: 1, db_name_label: NAMA_PANJANG, db_host: '127.0.0.1',
      db_port: 5432, db_name: NAMA_PANJANG, db_username: 'mock_db_user', db_engine: 'postgresql',
    }],
  };

  it('detail cabang menampilkan akun dan nama database panjang utuh, lalu tertutup lewat tombol X', async () => {
    pasangDunia(dunia);
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);
    expect(await screen.findByText(NAMA_PANJANG, { exact: true })).toBeInTheDocument();

    await bukaMenu(pengguna, 'MOCK_BR', 'Lihat Detail');
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Username DB')).toBeInTheDocument();
    expect(within(dialog).getByText('mock_db_user', { exact: true })).toBeInTheDocument();
    expect(within(dialog).getByText('127.0.0.1')).toBeInTheDocument();
    expect(within(dialog).getByText('5432')).toBeInTheDocument();
    expect(within(dialog).getByText(NAMA_PANJANG, { exact: true })).toBeInTheDocument();
    expect(within(dialog).getByText('Mock Company')).toBeInTheDocument();

    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup detail cabang' }));
    await waitFor(() => expect(screen.queryByText('Username DB')).not.toBeInTheDocument());
  });

  it('pemilih "Ganti database" menampilkan kartu database bernama panjang dan menutup tanpa permintaan tulis', async () => {
    pasangDunia(dunia);
    const put = tulis('put', '/admin/tenants/MOCK_BR');
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);
    await screen.findByText('MOCK_BR');

    await pengguna.click(screen.getByRole('button', { name: 'Ganti database MOCK_BR' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('heading', { name: 'Ganti Database' })).toBeInTheDocument();
    const kartu = await within(dialog).findByRole('button', { name: new RegExp(NAMA_PANJANG) });
    expect(within(kartu).getAllByText(NAMA_PANJANG, { exact: true }).length).toBeGreaterThan(0);

    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup pemilih database' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Tutup pemilih database' })).not.toBeInTheDocument());
    expect(put).toHaveLength(0);
  });

  it('mengganti database cabang mengirim PUT dengan cabang dan database terpilih', async () => {
    pasangDunia({
      ...dunia,
      connections: [...dunia.connections, { id: 2, name: 'DB Kedua', db_name: 'dms_dua', engine: 'postgresql', is_active: true, used_by: 0 }],
    });
    const put = tulis('put', '/admin/tenants/MOCK_BR');
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await bukaTab(pengguna, /Cabang \/ Dealer/);
    await screen.findByText('MOCK_BR');

    await pengguna.click(screen.getByRole('button', { name: 'Ganti database MOCK_BR' }));
    const dialog = await screen.findByRole('dialog');
    await pengguna.click(await within(dialog).findByRole('button', { name: /DB Kedua/ }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Perubahan' }));

    expect(await screen.findByText('Database cabang berhasil diganti')).toBeInTheDocument();
    expect(put).toHaveLength(1);
    expect(put[0].badan).toEqual({ branch_code: 'MOCK_BR', db_connection_id: 2 });
  });

  it('detail perusahaan merangkum cabang dan status koneksinya, ditutup tanpa permintaan', async () => {
    pasangDunia(dunia);
    const { pengguna } = renderAdmin(<CompanyBranchesTab />);
    await screen.findByText('Mock Company');

    await pengguna.click(screen.getByRole('button', { name: 'Lihat detail MOCK_CO' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Cabang dapat diakses')).toBeInTheDocument();
    expect(await within(dialog).findByText(/MOCK_BR/)).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup detail perusahaan' }));
    await waitFor(() => expect(screen.queryByText('Cabang dapat diakses')).not.toBeInTheDocument());
  });
});
