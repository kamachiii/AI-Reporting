// Tes halaman Database & Tenant (TenantsTab + tenants/*: registry database, pemetaan cabang, modal daftar/ubah).
// Memuat skenario e2e: admin-status-controls.spec.mjs, qa_order.spec.mjs, qa_toolbar.spec.mjs.
import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import TenantsTab from '../../../src/components/Admin/TenantsTab';
import { server, http, HttpResponse, API } from '../server.js';
import { renderAdmin, ambil, tahan, galat500, tulis } from './bantuAdmin.jsx';

// Alur banyak langkah dengan modal bertumpuk bisa melewati batas 5 dtk bawaan saat seluruh suite berjalan bersama.
vi.setConfig({ testTimeout: 20000 });

const DB = {
  id: 1, name: 'Shared DB', db_host: '127.0.0.1', db_port: 5432, db_name: 'dms', db_username: 'readonly',
  db_engine: 'postgresql', is_active: true, used_by: 1,
};
const TENANT = {
  branch_code: 'BR_01', db_connection_id: 1, db_name_label: 'Shared DB', db_host: '127.0.0.1', db_port: 5432,
  db_name: 'dms', is_active: true,
};
const CABANG = [{ code: 'BR_01', name: 'Branch 01', company_code: 'CO_01', is_active: true, company_active: true }];

function pasangDunia(awal = {}) {
  const dunia = { connections: [{ ...DB }], tenants: [{ ...TENANT }], branches: CABANG.map((b) => ({ ...b })), ...awal };
  const dibaca = {
    connections: ambil('/admin/db-connections', () => dunia.connections),
    tenants: ambil('/admin/tenants', () => dunia.tenants),
    branches: ambil('/admin/branches', () => dunia.branches),
    status: ambil('/admin/db-connections/status', () => Object.fromEntries(dunia.connections.map((c) => [String(c.id), { status: 'connected' }]))),
    mesin: ambil('/admin/db-engines', [{ id: 'postgresql', available: true, driver: 'asyncpg' }]),
  };
  return { dunia, dibaca };
}

const bukaTab = async (pengguna, nama) => { await pengguna.click(await screen.findByRole('tab', { name: nama })); };
const tungguDialogTutup = async () => { await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument()); };

describe('TenantsTab: memuat dan keadaan halaman', () => {
  it('menampilkan database terdaftar dengan alamat, engine, penggunaan, dan status koneksi', async () => {
    pasangDunia();
    renderAdmin(<TenantsTab />);

    const baris = (await screen.findByText('Shared DB')).closest('tr');
    expect(within(baris).getByText('127.0.0.1:5432')).toBeInTheDocument();
    expect(within(baris).getByText('dms')).toBeInTheDocument();
    expect(within(baris).getByText('Boleh dipakai')).toBeInTheDocument();
    expect(within(baris).getByText('Dipakai 1 cabang')).toBeInTheDocument();
    expect(await within(baris).findByText('Terhubung')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /^Database\s*1$/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: /^Pemetaan cabang\s*1$/ })).toBeInTheDocument();
  });

  it('menampilkan kerangka memuat sampai data tiba', async () => {
    pasangDunia();
    const lepas = tahan('get', '/admin/db-connections', [DB]);
    renderAdmin(<TenantsTab />);

    expect(screen.getByRole('status')).toHaveTextContent('Memuat data…');
    expect(screen.queryByText('Shared DB')).not.toBeInTheDocument();
    lepas();
    expect(await screen.findByText('Shared DB')).toBeInTheDocument();
  });

  it('galat server menampilkan pesan galat dan "Coba lagi" memuat ulang hingga berhasil', async () => {
    pasangDunia();
    galat500('get', '/admin/tenants');
    const { pengguna } = renderAdmin(<TenantsTab />);

    const peringatan = await screen.findByRole('alert');
    expect(peringatan).toHaveTextContent('Gagal memuat database & tenant');
    expect(screen.queryByText('Belum ada database terdaftar')).not.toBeInTheDocument();

    ambil('/admin/tenants', [TENANT]);
    await pengguna.click(screen.getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('Shared DB')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('keadaan kosong untuk database dan untuk pemetaan cabang', async () => {
    pasangDunia({ connections: [], tenants: [] });
    const { pengguna } = renderAdmin(<TenantsTab />);

    expect(await screen.findByText('Belum ada database terdaftar')).toBeInTheDocument();
    await bukaTab(pengguna, /Pemetaan cabang/);
    expect(await screen.findByText('Belum ada koneksi')).toBeInTheDocument();
  });

  it('kegagalan memeriksa status koneksi tidak menyembunyikan daftar dan memberi tombol coba lagi', async () => {
    pasangDunia();
    galat500('get', '/admin/db-connections/status');
    const { pengguna } = renderAdmin(<TenantsTab />);

    expect(await screen.findByText('Shared DB')).toBeInTheDocument();
    const peringatan = await screen.findByRole('alert');
    expect(peringatan).toHaveTextContent('Status koneksi belum dapat diperbarui');

    ambil('/admin/db-connections/status', { 1: { status: 'connected' } });
    await pengguna.click(within(peringatan).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('Terhubung')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
  });

  it('pencarian menyaring database dan hasil kosong memakai keadaan kosong', async () => {
    pasangDunia({ connections: [DB, { ...DB, id: 2, name: 'DB Lain', db_name: 'lain', used_by: 0 }] });
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Shared DB');

    await pengguna.type(screen.getByRole('searchbox'), 'lain');
    await waitFor(() => expect(screen.queryByText('Shared DB')).not.toBeInTheDocument());
    expect(screen.getByText('DB Lain')).toBeInTheDocument();
    await pengguna.clear(screen.getByRole('searchbox'));
    await pengguna.type(screen.getByRole('searchbox'), 'zzz');
    expect(await screen.findByText('Belum ada database terdaftar')).toBeInTheDocument();
  });
});

// Port: qa_order.spec.mjs dan qa_toolbar.spec.mjs. jsdom tidak punya tata letak, jadi "urutan" diperiksa dari
// urutan dokumen (kiri-ke-kanan/atas-ke-bawah pada alur DOM), bukan koordinat piksel.
describe('TenantsTab: susunan bilah alat', () => {
  const sebelum = (a, b) => Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);

  it('urutan: tab jenis pengelolaan, pencarian, Perbarui status, aksi utama', async () => {
    pasangDunia();
    renderAdmin(<TenantsTab />);
    await screen.findByText('Shared DB');

    const tab = screen.getByRole('tablist', { name: 'Jenis pengelolaan' });
    const cari = screen.getByRole('searchbox');
    expect(cari).toHaveAttribute('id', 'tenant-search');
    // Selama status diperiksa label tombol berubah menjadi "Memeriksa…".
    const perbarui = screen.getByRole('button', { name: /Perbarui status|Memeriksa/ });
    const aksi = screen.getByRole('button', { name: /Daftarkan Database/ });
    expect(sebelum(tab, cari)).toBe(true);
    expect(sebelum(cari, perbarui)).toBe(true);
    expect(sebelum(perbarui, aksi)).toBe(true);
  });

  it('tab Database <-> Pemetaan cabang mengganti aksi utama; Perbarui status tetap ada dan memeriksa ulang status', async () => {
    const { dibaca } = pasangDunia();
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Shared DB');
    await waitFor(() => expect(dibaca.status.jumlah).toBeGreaterThanOrEqual(1));
    expect(screen.getByRole('button', { name: /Daftarkan Database/ })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Hubungkan Cabang/ })).not.toBeInTheDocument();

    await bukaTab(pengguna, /Pemetaan cabang/);
    expect(await screen.findByRole('button', { name: /Hubungkan Cabang/ })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Daftarkan Database/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Perbarui status/ })).toBeInTheDocument();

    const sebelumPerbarui = dibaca.status.jumlah;
    await pengguna.click(screen.getByRole('button', { name: /Perbarui status/ }));
    await waitFor(() => expect(dibaca.status.jumlah).toBe(sebelumPerbarui + 1));
    expect(await screen.findByRole('button', { name: /Perbarui status/ })).toBeEnabled();
  });
});

describe('TenantsTab: mendaftarkan dan mengubah database', () => {
  it('mendaftarkan database: dua langkah, badan POST persis, modal tertutup, daftar dimuat ulang', async () => {
    const { dunia } = pasangDunia({ connections: [], tenants: [] });
    const post = tulis('post', '/admin/db-connections', (badan) => {
      dunia.connections = [{ id: 7, is_active: true, used_by: 0, ...badan }];
      return { id: 7 };
    });
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Belum ada database terdaftar');

    await pengguna.click(screen.getByRole('button', { name: /Daftarkan Database/ }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('heading', { name: 'Daftarkan Database' })).toBeInTheDocument();
    await pengguna.type(within(dialog).getByLabelText(/Nama koneksi/), 'DMS Pusat');
    await pengguna.type(within(dialog).getByLabelText(/^Host/), 'db.pusat.lokal');
    await pengguna.type(within(dialog).getByLabelText(/Nama Database/), 'dealer_dms');
    await within(dialog).findByText('Driver PostgreSQL tersedia');
    await pengguna.click(within(dialog).getByRole('button', { name: /Selanjutnya/ }));
    await pengguna.type(await within(dialog).findByLabelText(/^Username/), 'akun_baca');
    await pengguna.type(within(dialog).getByLabelText(/^Password/), 'rahasia-uji');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Daftarkan' }));

    expect(await screen.findByText('Database berhasil didaftarkan')).toBeInTheDocument();
    expect(post).toHaveLength(1);
    expect(post[0].csrf).toBe('csrf-uji');
    expect(post[0].badan).toEqual({
      name: 'DMS Pusat', db_host: 'db.pusat.lokal', db_port: 5432, db_name: 'dealer_dms', db_username: 'akun_baca',
      db_password: 'rahasia-uji', db_engine: 'postgresql', db_schemas: ['public'],
      connection_options: { tls_mode: 'verify', ca_file: null, server_hostname: null },
    });
    expect(await screen.findByText('DMS Pusat')).toBeInTheDocument();
    await tungguDialogTutup();
  });

  it('validasi: langkah pertama menolak isian kosong dan langkah kedua mewajibkan password baru', async () => {
    pasangDunia({ connections: [], tenants: [] });
    const post = tulis('post', '/admin/db-connections');
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Belum ada database terdaftar');

    await pengguna.click(screen.getByRole('button', { name: /Daftarkan Database/ }));
    const dialog = await screen.findByRole('dialog');
    await within(dialog).findByText('Driver PostgreSQL tersedia');
    await pengguna.click(within(dialog).getByRole('button', { name: /Selanjutnya/ }));
    expect(await within(dialog).findByText('Nama koneksi wajib diisi.')).toBeInTheDocument();
    expect(within(dialog).getByText('Host wajib diisi.')).toBeInTheDocument();
    expect(within(dialog).getByText('Nama database wajib diisi.')).toBeInTheDocument();

    await pengguna.type(within(dialog).getByLabelText(/Nama koneksi/), 'DMS Pusat');
    await pengguna.type(within(dialog).getByLabelText(/^Host/), 'db.lokal');
    await pengguna.type(within(dialog).getByLabelText(/Nama Database/), 'dms');
    await pengguna.click(within(dialog).getByRole('button', { name: /Selanjutnya/ }));
    await pengguna.type(await within(dialog).findByLabelText(/^Username/), 'akun');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Daftarkan' }));
    expect(await within(dialog).findByText('Password wajib diisi untuk koneksi baru.')).toBeInTheDocument();
    expect(post).toHaveLength(0);
  });

  it('galat simpan dari server tampil di dalam modal dan modal tetap terbuka', async () => {
    pasangDunia({ connections: [], tenants: [] });
    server.use(http.post(`${API}/admin/db-connections`, () => HttpResponse.json({ detail: 'Host tidak dapat dijangkau' }, { status: 400 })));
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Belum ada database terdaftar');

    await pengguna.click(screen.getByRole('button', { name: /Daftarkan Database/ }));
    const dialog = await screen.findByRole('dialog');
    await within(dialog).findByText('Driver PostgreSQL tersedia');
    await pengguna.type(within(dialog).getByLabelText(/Nama koneksi/), 'DMS');
    await pengguna.type(within(dialog).getByLabelText(/^Host/), 'salah');
    await pengguna.type(within(dialog).getByLabelText(/Nama Database/), 'dms');
    await pengguna.click(within(dialog).getByRole('button', { name: /Selanjutnya/ }));
    await pengguna.type(await within(dialog).findByLabelText(/^Username/), 'akun');
    await pengguna.type(within(dialog).getByLabelText(/^Password/), 'x');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Daftarkan' }));

    expect((await within(dialog).findAllByText('Host tidak dapat dijangkau')).length).toBeGreaterThan(0);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('menutup modal yang belum diisi (X dan Batal) tidak mengirim permintaan', async () => {
    pasangDunia();
    const post = tulis('post', '/admin/db-connections');
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Shared DB');

    await pengguna.click(screen.getByRole('button', { name: /Daftarkan Database/ }));
    let dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tungguDialogTutup();

    await pengguna.click(screen.getByRole('button', { name: /Daftarkan Database/ }));
    dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();
    expect(post).toHaveLength(0);
  });

  it('menutup modal yang sudah diisi meminta konfirmasi buang isian; "Lanjut mengisi" mempertahankan isian', async () => {
    pasangDunia();
    const post = tulis('post', '/admin/db-connections');
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Shared DB');

    await pengguna.click(screen.getByRole('button', { name: /Daftarkan Database/ }));
    const dialog = await screen.findByRole('dialog', { name: /Daftarkan Database/ });
    await pengguna.type(within(dialog).getByLabelText(/Nama koneksi/), 'Setengah jadi');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));

    const tanya = await screen.findByRole('dialog', { name: 'Tinggalkan pengaturan?' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Lanjut mengisi' }));
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Tinggalkan pengaturan?' })).not.toBeInTheDocument());
    expect(within(dialog).getByLabelText(/Nama koneksi/)).toHaveValue('Setengah jadi');

    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await pengguna.click(within(await screen.findByRole('dialog', { name: 'Tinggalkan pengaturan?' })).getByRole('button', { name: 'Buang isian' }));
    await tungguDialogTutup();
    expect(post).toHaveLength(0);
  });

  it('mengubah database: password dikosongkan berarti tidak diubah, PUT membawa isian baru', async () => {
    const { dunia } = pasangDunia();
    const put = tulis('put', '/admin/db-connections/1', (badan) => { dunia.connections = [{ ...dunia.connections[0], ...badan }]; });
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Shared DB');

    await pengguna.click(screen.getByRole('button', { name: 'Edit Shared DB' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('heading', { name: 'Edit Database Terdaftar' })).toBeInTheDocument();
    const nama = within(dialog).getByLabelText(/Nama koneksi/);
    expect(nama).toHaveValue('Shared DB');
    await pengguna.clear(nama);
    await pengguna.type(nama, 'Shared DB Baru');
    await within(dialog).findByText('Driver PostgreSQL tersedia');
    await pengguna.click(within(dialog).getByRole('button', { name: /Selanjutnya/ }));
    expect(await within(dialog).findByLabelText(/^Username/)).toHaveValue('readonly');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Perubahan' }));

    expect(await screen.findByText('Database berhasil diperbarui')).toBeInTheDocument();
    expect(put).toHaveLength(1);
    expect(put[0].badan).toEqual({
      name: 'Shared DB Baru', db_host: '127.0.0.1', db_port: 5432, db_name: 'dms', db_username: 'readonly',
      db_password: '', db_engine: 'postgresql', db_schemas: ['public'],
    });
    expect(await screen.findByText('Shared DB Baru')).toBeInTheDocument();
  });

  it('menghapus database: DELETE hanya setelah konfirmasi, Batal dan X tidak mengirim apa pun', async () => {
    const { dunia } = pasangDunia();
    const hapus = tulis('delete', '/admin/db-connections/1', () => { dunia.connections = []; });
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Shared DB');

    await pengguna.click(screen.getByRole('button', { name: 'Hapus Shared DB' }));
    let dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Hapus Database?')).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();

    await pengguna.click(screen.getByRole('button', { name: 'Hapus Shared DB' }));
    dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tungguDialogTutup();
    expect(hapus).toHaveLength(0);

    await pengguna.click(screen.getByRole('button', { name: 'Hapus Shared DB' }));
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Hapus' }));
    expect(await screen.findByText('Database dihapus dari registry')).toBeInTheDocument();
    expect(hapus).toHaveLength(1);
    expect(await screen.findByText('Belum ada database terdaftar')).toBeInTheDocument();
  });

  it('uji koneksi registry mengirim POST dan memperbarui status baris', async () => {
    pasangDunia();
    const uji = tulis('post', '/admin/db-connections/1/test-connection', () => ({ status: 'disconnected', message: 'timeout' }));
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Shared DB');
    await screen.findByText('Terhubung');

    await pengguna.click(screen.getByRole('button', { name: 'Uji koneksi Shared DB' }));
    expect(await screen.findByText('Gagal: timeout')).toBeInTheDocument();
    expect(uji).toHaveLength(1);
    expect(await screen.findByText('Terputus')).toBeInTheDocument();
  });
});

// Port: admin-status-controls.spec.mjs. Keadaan jeda dipegang `dunia` supaya muat ulang tetap konsisten, dan
// jumlah pemeriksaan status koneksi dihitung: menjeda/mengaktifkan TIDAK boleh memicu pemeriksaan ulang.
describe('TenantsTab: jeda registry dan pemetaan terpisah dari kesehatan koneksi', () => {
  it('menjeda dan mengaktifkan database tanpa memeriksa ulang status koneksi', async () => {
    const { dunia, dibaca } = pasangDunia();
    const put = tulis('put', '/admin/db-connections/1/status', (badan) => {
      dunia.connections = dunia.connections.map((c) => ({ ...c, is_active: badan.is_active }));
      return { is_active: badan.is_active, used_by: 1 };
    });
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Terhubung');
    const pemeriksaanAwal = dibaca.status.jumlah;

    await pengguna.click(screen.getByRole('button', { name: 'Jeda database Shared DB' }));
    const tanya = await screen.findByRole('dialog');
    expect(within(tanya).getByText(/berhenti melayani 1 cabang/)).toBeInTheDocument();
    await pengguna.click(within(tanya).getByRole('button', { name: 'Jeda database' }));

    expect(await screen.findByRole('button', { name: 'Aktifkan database Shared DB' })).toBeInTheDocument();
    expect(screen.getByText('Dijeda', { exact: true })).toBeInTheDocument();
    expect(put[0].badan).toEqual({ is_active: false });
    expect(put[0].csrf).toBe('csrf-uji');
    await tungguDialogTutup();

    await pengguna.click(screen.getByRole('button', { name: 'Aktifkan database Shared DB' }));
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Aktifkan' }));
    expect(await screen.findByRole('button', { name: 'Jeda database Shared DB' })).toBeInTheDocument();
    expect(screen.getByText('Boleh dipakai', { exact: true })).toBeInTheDocument();
    expect(put[1].badan).toEqual({ is_active: true });
    expect(dibaca.status.jumlah).toBe(pemeriksaanAwal);
  });

  it('menjeda dan mengaktifkan pemetaan cabang: status koneksi tetap Terhubung dan tidak ada pemeriksaan ulang', async () => {
    const { dunia, dibaca } = pasangDunia();
    const put = tulis('put', '/admin/tenants/BR_01/status', (badan) => {
      dunia.tenants = dunia.tenants.map((t) => ({ ...t, is_active: badan.is_active }));
      return { is_active: badan.is_active };
    });
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Terhubung');
    const pemeriksaanAwal = dibaca.status.jumlah;

    await bukaTab(pengguna, /Pemetaan cabang/);
    await screen.findByText('BR_01');
    expect(await screen.findByText('Terhubung')).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: 'Jeda pemetaan BR_01' }));
    const tanya = await screen.findByRole('dialog');
    expect(within(tanya).getByText(/tidak dapat memakai database ini/)).toBeInTheDocument();
    await pengguna.click(within(tanya).getByRole('button', { name: 'Jeda pemetaan' }));

    expect(await screen.findByRole('button', { name: 'Aktifkan pemetaan BR_01' })).toBeInTheDocument();
    expect(screen.getByText('Pemetaan dijeda')).toBeInTheDocument();
    expect(screen.getByText('Terhubung')).toBeInTheDocument();
    expect(put[0].badan).toEqual({ is_active: false });
    await tungguDialogTutup();

    await pengguna.click(screen.getByRole('button', { name: 'Aktifkan pemetaan BR_01' }));
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Aktifkan pemetaan' }));
    expect(await screen.findByRole('button', { name: 'Jeda pemetaan BR_01' })).toBeInTheDocument();
    expect(screen.getByText('Terhubung')).toBeInTheDocument();
    expect(put[1].badan).toEqual({ is_active: true });
    expect(dibaca.status.jumlah).toBe(pemeriksaanAwal);
  });

  it('Batal dan X pada konfirmasi jeda tidak mengirim permintaan', async () => {
    pasangDunia();
    const putDb = tulis('put', '/admin/db-connections/1/status');
    const putTenant = tulis('put', '/admin/tenants/BR_01/status');
    const { pengguna } = renderAdmin(<TenantsTab />);
    await screen.findByText('Shared DB');

    await pengguna.click(screen.getByRole('button', { name: 'Jeda database Shared DB' }));
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();

    await bukaTab(pengguna, /Pemetaan cabang/);
    await pengguna.click(await screen.findByRole('button', { name: 'Jeda pemetaan BR_01' }));
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Tutup' }));
    await tungguDialogTutup();

    expect(putDb).toHaveLength(0);
    expect(putTenant).toHaveLength(0);
  });

  it('pemetaan yang induknya dijeda tidak bisa diaktifkan dan menjelaskan penyebabnya', async () => {
    pasangDunia({ tenants: [{ ...TENANT, is_active: true, company_active: false }] });
    const { pengguna } = renderAdmin(<TenantsTab />);
    await bukaTab(pengguna, /Pemetaan cabang/);

    expect(await screen.findByText('perusahaan dijeda')).toBeInTheDocument();
  });
});

describe('TenantsTab: pemetaan cabang', () => {
  it('menampilkan kode cabang, database, alamat, zona waktu, dan akses', async () => {
    pasangDunia();
    const { pengguna } = renderAdmin(<TenantsTab />);
    await bukaTab(pengguna, /Pemetaan cabang/);

    const baris = (await screen.findByText('BR_01')).closest('tr');
    expect(within(baris).getByText('Shared DB')).toBeInTheDocument();
    expect(within(baris).getByText('127.0.0.1:5432')).toBeInTheDocument();
    expect(within(baris).getByText('Aktif')).toBeInTheDocument();
    expect(within(baris).getByRole('combobox', { name: 'Zona waktu data BR_01' })).toHaveValue('Asia/Jakarta');
  });

  it('mengganti zona waktu data mengirim PUT dengan zona terpilih', async () => {
    pasangDunia();
    const put = tulis('put', '/admin/tenants/BR_01/zona-waktu');
    const { pengguna } = renderAdmin(<TenantsTab />);
    await bukaTab(pengguna, /Pemetaan cabang/);

    await pengguna.selectOptions(await screen.findByRole('combobox', { name: 'Zona waktu data BR_01' }), 'Asia/Makassar');
    expect(await screen.findByText('Zona waktu data BR_01 menjadi Asia/Makassar')).toBeInTheDocument();
    expect(put).toHaveLength(1);
    expect(put[0].badan).toEqual({ zona_waktu_data: 'Asia/Makassar' });
    expect(screen.getByRole('combobox', { name: 'Zona waktu data BR_01' })).toHaveValue('Asia/Makassar');
  });

  it('memperbarui skema cabang mengirim POST dan menampilkan pesan server', async () => {
    pasangDunia();
    const segarkan = tulis('post', '/admin/tenants/BR_01/refresh-schema', () => ({ message: 'Skema BR_01 selesai dibaca' }));
    const { pengguna } = renderAdmin(<TenantsTab />);
    await bukaTab(pengguna, /Pemetaan cabang/);

    await pengguna.click(await screen.findByRole('button', { name: 'Perbarui skema BR_01' }));
    expect(await screen.findByText('Skema BR_01 selesai dibaca')).toBeInTheDocument();
    expect(segarkan).toHaveLength(1);
  });

  it('memutus pemetaan: DELETE hanya setelah konfirmasi, lalu daftar dimuat ulang', async () => {
    const { dunia } = pasangDunia();
    const hapus = tulis('delete', '/admin/tenants/BR_01', () => { dunia.tenants = []; });
    const { pengguna } = renderAdmin(<TenantsTab />);
    await bukaTab(pengguna, /Pemetaan cabang/);

    await pengguna.click(await screen.findByRole('button', { name: 'Putuskan BR_01' }));
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();
    expect(hapus).toHaveLength(0);

    await pengguna.click(screen.getByRole('button', { name: 'Putuskan BR_01' }));
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Putuskan' }));
    expect(await screen.findByText('Koneksi BR_01 diputus')).toBeInTheDocument();
    expect(hapus).toHaveLength(1);
    expect(await screen.findByText('Belum ada koneksi')).toBeInTheDocument();
  });

  it('menghubungkan cabang: hanya cabang aktif yang belum terpetakan ditawarkan, POST membawa pilihan', async () => {
    const { dunia } = pasangDunia({
      tenants: [],
      branches: [
        { code: 'BR_01', name: 'Branch 01', company_code: 'CO_01', is_active: true, company_active: true },
        { code: 'BR_OFF', name: 'Branch Mati', company_code: 'CO_01', is_active: false, company_active: true },
        { code: 'BR_JEDA', name: 'Branch Induk Jeda', company_code: 'CO_02', is_active: true, company_active: false },
      ],
    });
    const post = tulis('post', '/admin/tenants', (badan) => {
      dunia.tenants = [{ ...TENANT, branch_code: badan.branch_code, db_connection_id: badan.db_connection_id }];
    });
    const { pengguna } = renderAdmin(<TenantsTab />);
    await bukaTab(pengguna, /Pemetaan cabang/);

    await pengguna.click(await screen.findByRole('button', { name: /Hubungkan Cabang/ }));
    // Dialog bernama lewat judulnya (labelId "pilih-database-judul" harus menunjuk ke judul itu).
    const dialog = await screen.findByRole('dialog', { name: 'Hubungkan Database' });
    expect(within(dialog).getByRole('heading', { name: 'Hubungkan Database' })).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: /Cabang \(belum terhubung\)/ }));
    const pilihan = await screen.findAllByRole('option');
    expect(pilihan).toHaveLength(1);
    expect(pilihan[0]).toHaveTextContent('Branch 01');
    await pengguna.click(pilihan[0]);
    await pengguna.click(await within(dialog).findByRole('button', { name: /Shared DB/ }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Hubungkan' }));

    expect(await screen.findByText('Database berhasil dihubungkan ke cabang')).toBeInTheDocument();
    expect(post).toHaveLength(1);
    expect(post[0].badan).toEqual({ branch_code: 'BR_01', db_connection_id: 1 });
    expect(await screen.findByText('BR_01')).toBeInTheDocument();
  });

  it('selama "Hubungkan" berjalan, X dinonaktifkan dan Escape tidak menutup dialog', async () => {
    const { dunia } = pasangDunia({ tenants: [] });
    let lepas;
    const gerbang = new Promise((selesai) => { lepas = selesai; });
    const post = tulis('post', '/admin/tenants', async (badan) => {
      await gerbang;
      dunia.tenants = [{ ...TENANT, branch_code: badan.branch_code, db_connection_id: badan.db_connection_id }];
    });
    const { pengguna } = renderAdmin(<TenantsTab />);
    await bukaTab(pengguna, /Pemetaan cabang/);

    await pengguna.click(await screen.findByRole('button', { name: /Hubungkan Cabang/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Hubungkan Database' });
    await pengguna.click(within(dialog).getByRole('button', { name: /Cabang \(belum terhubung\)/ }));
    await pengguna.click((await screen.findAllByRole('option'))[0]);
    await pengguna.click(await within(dialog).findByRole('button', { name: /Shared DB/ }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Hubungkan' }));
    await waitFor(() => expect(post).toHaveLength(1));

    expect(within(dialog).getByRole('button', { name: 'Tutup pemilih database' })).toBeDisabled();
    await pengguna.keyboard('{Escape}');
    expect(screen.getByRole('dialog', { name: 'Hubungkan Database' })).toBeInTheDocument();

    lepas();
    expect(await screen.findByText('Database berhasil dihubungkan ke cabang')).toBeInTheDocument();
  });

  it('X penutup memakai tombol tutup bersama dan menutup dialog saat tidak sibuk', async () => {
    pasangDunia({ tenants: [] });
    const { pengguna } = renderAdmin(<TenantsTab />);
    await bukaTab(pengguna, /Pemetaan cabang/);
    await pengguna.click(await screen.findByRole('button', { name: /Hubungkan Cabang/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Hubungkan Database' });
    const tutup = within(dialog).getByRole('button', { name: 'Tutup pemilih database' });
    expect(tutup).toHaveClass('size-9');
    await pengguna.click(tutup);
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Hubungkan Database' })).not.toBeInTheDocument());
  });
});

// Port qa_admin.spec.mjs QA-A06: knowledge base sudah pindah ke tab sendiri, halaman ini tidak boleh memuatnya.
describe('TenantsTab: bersih dari Knowledge Base', () => {
  it('teks halaman, pada tab Database maupun Pemetaan cabang, tidak menyebut KB global atau knowledge base', async () => {
    pasangDunia();
    const { pengguna, container } = renderAdmin(<TenantsTab />);
    await screen.findByText('Shared DB');
    const teks = () => container.textContent.toLowerCase();
    expect(teks()).not.toContain('global kb');
    expect(teks()).not.toContain('knowledge base');

    await bukaTab(pengguna, /Pemetaan cabang/);
    await screen.findByText('BR_01');
    expect(teks()).not.toContain('global kb');
    expect(teks()).not.toContain('knowledge base');
  });
});
