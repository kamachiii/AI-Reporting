// Tes rangka panel admin (AdminLayout): menu, rute, akses per tingkat admin, lencana insiden, dan penjaga
// "perubahan belum disimpan". Isi tiap tab diganti pengganti ringan (stubTabAdmin.jsx) karena isi tab punya tes
// sendiri; yang diuji di sini adalah apa yang dilakukan rangka terhadap URL dan navigasi.
// AdminLayout memakai useBlocker, jadi dirender di router data (createMemoryRouter + RouterProvider).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen, waitFor, within, configure } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { RouterProvider, createMemoryRouter } from 'react-router-dom';
import AdminLayout from '../../../src/components/Admin/AdminLayout';
import { lupakanSemuaKeadaan } from '../../../src/utils/adminNavigationGuard';
import { notify } from '../../../src/utils/notification';
import { API, HttpResponse, http, server } from '../server.js';

// Berkas ini mengisi banyak formulir lewat userEvent; di mesin yang sedang sibuk 5 detik bawaan tidak cukup.
vi.setConfig({ testTimeout: 30_000 });
configure({ asyncUtilTimeout: 4000 });

// Satu tab ditahan di gerbang supaya kerangka memuat (Suspense) bisa diamati; sisanya langsung tersedia.
const { gerbang, stub } = vi.hoisted(() => {
  const g = {};
  g.janji = new Promise((lepas) => { g.lepas = lepas; });
  return {
    gerbang: g,
    // Pabrik pengganti tab; vi.mock diangkat ke atas berkas, jadi pembantunya ikut diangkat.
    stub: (label) => async () => (await import('./stubTabAdmin.jsx')).stubTab(label),
  };
});
vi.mock('../../../src/components/Admin/AdminDashboard', stub('Dashboard'));
vi.mock('../../../src/components/Admin/CompanyBranchesTab', stub('Perusahaan & Cabang'));
vi.mock('../../../src/components/Admin/TenantsTab', stub('Database & Tenant'));
vi.mock('../../../src/components/Admin/KnowledgeBaseTab', stub('Knowledge Base'));
vi.mock('../../../src/components/Admin/AIConfigTab', stub('Penyedia & Model AI'));
vi.mock('../../../src/components/Admin/AIQuotasPage', async () => {
  await gerbang.janji;
  return (await import('./stubTabAdmin.jsx')).stubTab('Kuota & Langganan AI');
});
vi.mock('../../../src/components/Admin/ErrorCenterTab', stub('Error & Alert'));
vi.mock('../../../src/components/Admin/EvaluasiTab', stub('Evaluasi'));
vi.mock('../../../src/components/Admin/PenggunaTab', stub('Pengguna'));
vi.mock('../../../src/components/Admin/kategori/KategoriTab', stub('Kategori Akses'));
vi.mock('../../../src/components/Admin/kategori/DelegasiTab', stub('Delegasi Admin'));
vi.mock('../../../src/components/Admin/kategori/RolePerusahaanTab', stub('Role Perusahaan'));
vi.mock('../../../src/components/Admin/katalog/KatalogDataTab', stub('Katalog Data'));
// Halaman Log memakai cangkang aslinya (subnavigasi per jenis); hanya isi tiap jenis yang diganti.
vi.mock('../../../src/components/Admin/AuditLogTab', stub('Log Aktivitas'));
vi.mock('../../../src/components/Admin/audit/LlmLogTab', stub('Log Panggilan LLM'));
vi.mock('../../../src/components/Admin/audit/SqlLogTab', stub('Log Query SQL'));
vi.mock('../../../src/components/Admin/audit/AdminLogTab', stub('Log Tindakan Admin'));

const SISTEM = { id: 1, role: 'admin', username: 'root' };
const DELEGASI = { id: 2, role: 'user', username: 'sari', is_platform_admin: true };
const PERUSAHAAN = { id: 9, role: 'user', username: 'dewi', is_company_admin: true, admin_branches: [], companies: ['AUTO'] };
const CABANG = { id: 10, role: 'user', username: 'eko', is_company_admin: true, admin_branches: ['JKT'], companies: ['AUTO'] };

// Seluruh menu admin sistem, urut sesuai kelompok di sidebar.
const MENU_SISTEM = [
  ['Dashboard', 'dashboard'],
  ['Perusahaan & Cabang', 'perusahaan-cabang'],
  ['Database & Tenant', 'database-tenant'],
  ['Knowledge Base', 'basis-pengetahuan'],
  ['Katalog Data', 'katalog-data'],
  ['Penyedia & Model AI', 'ai-config'],
  ['Kuota & Langganan AI', 'kuota-ai'],
  ['Evaluasi', 'evaluasi'],
  ['Pengguna', 'pengguna'],
  ['Kategori Akses', 'kategori-akses'],
  ['Delegasi Admin', 'delegasi-admin'],
  ['Role Perusahaan', 'role-perusahaan'],
  ['Log', 'audit-log'],
  ['Error & Alert', 'error-alert'],
];

function ringkasanInsiden(balasan) {
  server.use(http.get(`${API}/admin/errors/summary`, () => (
    typeof balasan === 'function' ? balasan() : HttpResponse.json(balasan)
  )));
}

beforeEach(() => {
  ringkasanInsiden({ open_count: 0, latest_activity: null });
});

afterEach(() => {
  // Kantong keadaan navigasi hidup selama proses; tiap tes harus mulai kosong.
  lupakanSemuaKeadaan();
});

function tampilkan(user, rute = '/admin/dashboard') {
  const onLogout = vi.fn();
  const router = createMemoryRouter([
    { path: '/admin/:tabSlug/*', element: <AdminLayout user={user} onLogout={onLogout} /> },
    { path: '/chat', element: <p>Halaman Chat</p> },
    { path: '*', element: <p>Di luar panel admin</p> },
  ], { initialEntries: [rute] });
  const pengguna = userEvent.setup();
  render(<RouterProvider router={router} />);
  const jalur = () => router.state.location.pathname;
  return { router, pengguna, onLogout, jalur };
}

const menu = (nama) => within(screen.getByRole('navigation', { name: 'Navigasi admin' })).getByRole('link', { name: nama, exact: true });
const daftarMenu = () => within(screen.getByRole('navigation', { name: 'Navigasi admin' })).getAllByRole('link').map((a) => a.textContent);

describe('AdminLayout: tampil dan memuat', () => {
  it('menampilkan judul tab, lencana tingkat, isi tab, dan judul dokumen setelah dimuat', async () => {
    tampilkan(SISTEM);
    expect(await screen.findByText('Isi tab Dashboard')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'Dashboard' })).toBeInTheDocument();
    expect(screen.getByText('Aktivitas, pemakaian AI, dan kuota')).toBeInTheDocument();
    expect(screen.getByText('Admin Sistem · root')).toBeInTheDocument();
    expect(screen.getByText('Panel Admin Sistem')).toBeInTheDocument();
    expect(document.title).toBe('Dashboard · DMS AI Platform');
    expect(menu('Dashboard')).toHaveAttribute('aria-current', 'page');
    expect(menu('Pengguna')).not.toHaveAttribute('aria-current');
  });

  it('menampilkan kerangka memuat selagi isi tab diunduh, lalu isinya', async () => {
    const { jalur } = tampilkan(SISTEM, '/admin/kuota-ai');
    expect(await screen.findByText('Memuat data…')).toBeInTheDocument();
    // Judul dan menu rangka sudah tampil selagi isi tab belum ada.
    expect(screen.getByRole('heading', { level: 2, name: 'Kuota & Langganan AI' })).toBeInTheDocument();
    expect(screen.queryByText('Isi tab Kuota & Langganan AI')).not.toBeInTheDocument();
    gerbang.lepas();
    expect(await screen.findByText('Isi tab Kuota & Langganan AI')).toBeInTheDocument();
    expect(screen.queryByText('Memuat data…')).not.toBeInTheDocument();
    expect(jalur()).toBe('/admin/kuota-ai');
  });

  it('mengelompokkan menu admin sistem sesuai urutan sidebar', async () => {
    tampilkan(SISTEM);
    await screen.findByText('Isi tab Dashboard');
    expect(daftarMenu()).toEqual(MENU_SISTEM.map(([label]) => label));
    for (const kelompok of ['Ringkasan', 'Data & konfigurasi', 'Pengelolaan AI', 'Akses & kategori', 'Audit']) {
      expect(screen.getByText(kelompok)).toBeInTheDocument();
    }
    // Tautan sungguhan, supaya bisa dibuka di tab baru.
    expect(menu('Database & Tenant')).toHaveAttribute('href', '/admin/database-tenant');
  });

  it('admin sistem tidak diberi tombol Chat Analitik (server menolaknya)', async () => {
    tampilkan(SISTEM);
    await screen.findByText('Isi tab Dashboard');
    expect(screen.queryByRole('button', { name: 'Buka Chat Analitik' })).not.toBeInTheDocument();
  });
});

describe('AdminLayout: routing menu', () => {
  it('tiap menu mengubah URL, judul, isi tab, dan penanda halaman aktif', async () => {
    const { pengguna, jalur } = tampilkan(SISTEM);
    await screen.findByText('Isi tab Dashboard');
    for (const [label, path] of MENU_SISTEM.filter(([, p]) => p !== 'kuota-ai' && p !== 'dashboard')) {
      await pengguna.click(menu(label));
      await waitFor(() => expect(jalur()).toBe(`/admin/${path}`));
      expect(await screen.findByRole('heading', { level: 2, name: label })).toBeInTheDocument();
      expect(menu(label)).toHaveAttribute('aria-current', 'page');
      // Halaman Log menampilkan jenis Aktivitas lebih dulu.
      expect(await screen.findByText(`Isi tab ${label === 'Log' ? 'Log Aktivitas' : label}`)).toBeInTheDocument();
      expect(document.title).toBe(`${label} · DMS AI Platform`);
    }
  });

  it('menu Kuota & Langganan AI juga mengubah URL walau isinya belum selesai diunduh', async () => {
    const { pengguna, jalur } = tampilkan(SISTEM);
    await screen.findByText('Isi tab Dashboard');
    await pengguna.click(menu('Kuota & Langganan AI'));
    await waitFor(() => expect(jalur()).toBe('/admin/kuota-ai'));
    expect(menu('Kuota & Langganan AI')).toHaveAttribute('aria-current', 'page');
  });

  it('pemilih halaman untuk layar kecil memindahkan halaman dengan cara yang sama', async () => {
    const { pengguna, jalur } = tampilkan(SISTEM);
    await screen.findByText('Isi tab Dashboard');
    await pengguna.selectOptions(screen.getByRole('combobox', { name: 'Halaman admin' }), 'users');
    await waitFor(() => expect(jalur()).toBe('/admin/pengguna'));
    expect(await screen.findByText('Isi tab Pengguna')).toBeInTheDocument();
  });

  it('klik menu halaman yang sedang dibuka tidak menambah riwayat', async () => {
    const { pengguna, jalur, router } = tampilkan(SISTEM, '/admin/pengguna');
    await screen.findByText('Isi tab Pengguna');
    const aksiSebelum = router.state.historyAction;
    await pengguna.click(menu('Pengguna'));
    expect(jalur()).toBe('/admin/pengguna');
    expect(router.state.historyAction).toBe(aksiSebelum);
  });

  it('peristiwa dms-navigate (mis. dari tombol di toast) memindahkan ke tab yang boleh dibuka', async () => {
    const { jalur } = tampilkan(SISTEM);
    await screen.findByText('Isi tab Dashboard');
    act(() => { window.dispatchEvent(new CustomEvent('dms-navigate', { detail: 'tenants' })); });
    await waitFor(() => expect(jalur()).toBe('/admin/database-tenant'));
    act(() => { window.dispatchEvent(new CustomEvent('dms-navigate', { detail: 'tidak-ada' })); });
    expect(jalur()).toBe('/admin/database-tenant');
  });
});

describe('AdminLayout: halaman Log dan subrute', () => {
  it('tiap jenis log punya subrute, menandai halaman aktif, dan Aktivitas kembali ke induk', async () => {
    const { pengguna, jalur } = tampilkan(SISTEM, '/admin/audit-log');
    const jenis = await screen.findByRole('navigation', { name: 'Jenis log' });
    expect(await screen.findByText('Isi tab Log Aktivitas')).toBeInTheDocument();
    expect(within(jenis).getByRole('link', { name: 'Aktivitas', exact: true })).toHaveAttribute('aria-current', 'page');

    for (const [label, path, isi] of [
      ['Panggilan LLM', 'llm', 'Log Panggilan LLM'],
      ['Query SQL', 'sql', 'Log Query SQL'],
      ['Tindakan Admin', 'admin', 'Log Tindakan Admin'],
    ]) {
      await pengguna.click(within(jenis).getByRole('link', { name: label, exact: true }));
      await waitFor(() => expect(jalur()).toBe(`/admin/audit-log/${path}`));
      expect(within(jenis).getByRole('link', { name: label, exact: true })).toHaveAttribute('aria-current', 'page');
      expect(await screen.findByText(`Isi tab ${isi}`)).toBeInTheDocument();
      // Menu samping tetap menandai Log sebagai halaman aktif.
      expect(menu('Log')).toHaveAttribute('aria-current', 'page');
    }
    await pengguna.click(within(jenis).getByRole('link', { name: 'Aktivitas', exact: true }));
    await waitFor(() => expect(jalur()).toBe('/admin/audit-log'));
    expect(await screen.findByText('Isi tab Log Aktivitas')).toBeInTheDocument();
  });

  it('membuka subrute langsung lewat URL menampilkan jenis log yang benar', async () => {
    tampilkan(SISTEM, '/admin/audit-log/sql');
    expect(await screen.findByText('Isi tab Log Query SQL')).toBeInTheDocument();
    const jenis = screen.getByRole('navigation', { name: 'Jenis log' });
    expect(within(jenis).getByRole('link', { name: 'Query SQL', exact: true })).toHaveAttribute('aria-current', 'page');
  });

  it('klik menu Log dari subrute kembali ke halaman utama Log', async () => {
    const { pengguna, jalur } = tampilkan(SISTEM, '/admin/audit-log/llm');
    await screen.findByText('Isi tab Log Panggilan LLM');
    await pengguna.click(menu('Log'));
    await waitFor(() => expect(jalur()).toBe('/admin/audit-log'));
  });
});

describe('AdminLayout: URL tidak sah dialihkan', () => {
  it('slug ngawur dialihkan ke halaman pertama yang boleh (Dashboard)', async () => {
    const { jalur } = tampilkan(SISTEM, '/admin/halaman-ngawur');
    await waitFor(() => expect(jalur()).toBe('/admin/dashboard'));
    expect(await screen.findByText('Isi tab Dashboard')).toBeInTheDocument();
  });

  it('slug lama pengguna-cabang tetap hidup sebagai alias ke Pengguna', async () => {
    const { jalur } = tampilkan(SISTEM, '/admin/pengguna-cabang');
    await waitFor(() => expect(jalur()).toBe('/admin/pengguna'));
    expect(await screen.findByText('Isi tab Pengguna')).toBeInTheDocument();
  });

  it('subpath di tab selain Log dialihkan ke beranda', async () => {
    const { jalur } = tampilkan(SISTEM, '/admin/pengguna/lain');
    await waitFor(() => expect(jalur()).toBe('/admin/dashboard'));
  });

  it('pengalihan memakai replace: tombol kembali tidak terjebak di URL ngawur', async () => {
    const { router } = tampilkan(SISTEM, '/admin/halaman-ngawur');
    await waitFor(() => expect(router.state.location.pathname).toBe('/admin/dashboard'));
    expect(router.state.historyAction).toBe('REPLACE');
  });
});

describe('AdminLayout: akses per tingkat admin', () => {
  it('admin perusahaan hanya melihat Dashboard, Pengguna, dan Role Perusahaan', async () => {
    tampilkan(PERUSAHAAN);
    expect(await screen.findByText('Isi tab Dashboard')).toBeInTheDocument();
    expect(daftarMenu()).toEqual(['Dashboard', 'Pengguna', 'Role Perusahaan']);
    expect(screen.getByText('Panel Admin Perusahaan')).toBeInTheDocument();
    expect(screen.getByText('Admin Perusahaan · dewi')).toBeInTheDocument();
    // Kelompok menu yang kosong tidak dirender.
    expect(screen.queryByText('Pengelolaan AI')).not.toBeInTheDocument();
    expect(screen.queryByText('Audit')).not.toBeInTheDocument();
    expect(screen.queryByText('Data & konfigurasi')).not.toBeInTheDocument();
    const pemilih = screen.getByRole('combobox', { name: 'Halaman admin' });
    expect(within(pemilih).getAllByRole('option').map((o) => o.textContent)).toEqual(['Dashboard', 'Pengguna', 'Role Perusahaan']);
  });

  it('admin cabang memakai menu yang sama dengan admin perusahaan, berlabel Admin Cabang', async () => {
    tampilkan(CABANG);
    await screen.findByText('Isi tab Dashboard');
    expect(daftarMenu()).toEqual(['Dashboard', 'Pengguna', 'Role Perusahaan']);
    expect(screen.getByText('Admin Cabang · eko')).toBeInTheDocument();
  });

  it.each([
    'perusahaan-cabang', 'database-tenant', 'basis-pengetahuan', 'katalog-data', 'ai-config', 'kuota-ai',
    'evaluasi', 'kategori-akses', 'delegasi-admin', 'audit-log', 'error-alert',
  ])('URL halaman platform /admin/%s dialihkan ke Dashboard untuk admin perusahaan', async (slug) => {
    const { jalur } = tampilkan(PERUSAHAAN, `/admin/${slug}`);
    await waitFor(() => expect(jalur()).toBe('/admin/dashboard'));
    expect(await screen.findByText('Isi tab Dashboard')).toBeInTheDocument();
  });

  it('admin perusahaan boleh membuka Role Perusahaan dan Pengguna lewat menu', async () => {
    const { pengguna, jalur } = tampilkan(PERUSAHAAN);
    await screen.findByText('Isi tab Dashboard');
    await pengguna.click(menu('Role Perusahaan'));
    await waitFor(() => expect(jalur()).toBe('/admin/role-perusahaan'));
    expect(await screen.findByText('Isi tab Role Perusahaan')).toBeInTheDocument();
    await pengguna.click(menu('Pengguna'));
    await waitFor(() => expect(jalur()).toBe('/admin/pengguna'));
  });

  it('admin perusahaan mendapat tombol Chat Analitik yang membuka /chat', async () => {
    const { pengguna, jalur } = tampilkan(PERUSAHAAN);
    await screen.findByText('Isi tab Dashboard');
    const tombol = screen.getAllByRole('button', { name: 'Buka Chat Analitik' });
    expect(tombol.length).toBeGreaterThan(0);
    await pengguna.click(tombol[0]);
    await waitFor(() => expect(jalur()).toBe('/chat'));
    expect(await screen.findByText('Halaman Chat')).toBeInTheDocument();
  });

  it('akun delegasi platform (non-root) tetap melihat semua menu platform', async () => {
    tampilkan(DELEGASI);
    await screen.findByText('Isi tab Dashboard');
    expect(daftarMenu()).toEqual(MENU_SISTEM.map(([label]) => label));
    expect(screen.getByText('Admin Sistem · sari')).toBeInTheDocument();
  });
});

describe('AdminLayout: lencana insiden', () => {
  it('menampilkan jumlah insiden terbuka di menu Error & Alert', async () => {
    ringkasanInsiden({ open_count: 3, latest_activity: { id: 5, occurrence_count: 1, last_seen_at: '2026-12-01T00:00:00Z' } });
    tampilkan(SISTEM);
    await screen.findByText('Isi tab Dashboard');
    expect(await screen.findByLabelText('3 insiden belum ditangani')).toHaveTextContent('3');
  });

  it('jumlah di atas 99 ditulis 99+', async () => {
    ringkasanInsiden({ open_count: 150, latest_activity: null });
    tampilkan(SISTEM);
    expect(await screen.findByLabelText('150 insiden belum ditangani')).toHaveTextContent('99+');
  });

  it('tanpa insiden terbuka tidak ada lencana', async () => {
    tampilkan(SISTEM);
    await screen.findByText('Isi tab Dashboard');
    await waitFor(() => expect(screen.queryByLabelText(/insiden belum ditangani/)).not.toBeInTheDocument());
  });

  it('galat server pada ringkasan tidak merusak halaman dan tidak menampilkan lencana', async () => {
    ringkasanInsiden(() => new HttpResponse(null, { status: 500 }));
    tampilkan(SISTEM);
    expect(await screen.findByText('Isi tab Dashboard')).toBeInTheDocument();
    expect(screen.queryByLabelText(/insiden belum ditangani/)).not.toBeInTheDocument();
    expect(daftarMenu()).toContain('Error & Alert');
  });
});

describe('AdminLayout: pemberitahuan insiden berulang', () => {
  // Pengganti skenario e2e admin-error-notifications: jam dipercepat dengan menangkap jadwal polling 15 detik.
  function tangkapJadwalPolling() {
    const jadwal = [];
    const asli = window.setTimeout.bind(window);
    vi.spyOn(window, 'setTimeout').mockImplementation((fn, ms, ...args) => {
      if (ms === 15000) { jadwal.push(fn); return 0; }
      return asli(fn, ms, ...args);
    });
    return jadwal;
  }

  it('insiden yang sudah dideduplikasi terjadi lagi: muncul pemberitahuan, dan tidak sebelum itu', async () => {
    const info = vi.spyOn(notify, 'info').mockImplementation(() => {});
    const jadwal = tangkapJadwalPolling();
    let kejadian = 1;
    ringkasanInsiden(() => HttpResponse.json({
      open_count: 1,
      latest_activity: { id: 9, occurrence_count: kejadian, last_seen_at: `2026-11-04T00:00:0${kejadian}Z` },
    }));
    tampilkan(SISTEM);
    expect(await screen.findByLabelText('1 insiden belum ditangani')).toBeInTheDocument();
    expect(info).not.toHaveBeenCalled(); // pembacaan pertama hanya mencatat penanda

    // Polling kedua tanpa perubahan: tetap tidak ada pemberitahuan.
    await act(async () => { jadwal.shift()(); });
    await waitFor(() => expect(jadwal.length).toBe(1));
    expect(info).not.toHaveBeenCalled();

    // Kejadian yang sama terulang (jumlah kemunculan naik): pemberitahuan muncul.
    kejadian = 2;
    await act(async () => { jadwal.shift()(); });
    await waitFor(() => expect(info).toHaveBeenCalledWith('Ada kegagalan baru tercatat. Periksa tab Error & Alert.'));
    expect(info).toHaveBeenCalledTimes(1);
  });
});

describe('AdminLayout: penjaga perubahan belum disimpan', () => {
  async function bukaKotor(rute = '/admin/basis-pengetahuan', user = SISTEM) {
    const alat = tampilkan(user, rute);
    await alat.pengguna.click(await screen.findByRole('button', { name: 'Ubah isian' }));
    expect(screen.getByText('Ada perubahan')).toBeInTheDocument();
    return alat;
  }

  it('tanpa perubahan, pindah menu langsung tanpa pertanyaan', async () => {
    const { pengguna, jalur } = tampilkan(SISTEM, '/admin/basis-pengetahuan');
    await screen.findByText('Bersih');
    await pengguna.click(menu('Pengguna'));
    await waitFor(() => expect(jalur()).toBe('/admin/pengguna'));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('pindah menu saat ada perubahan menampilkan dialog; Batal menahan di halaman dan perubahan tetap ada', async () => {
    const { pengguna, jalur } = await bukaKotor();
    await pengguna.click(menu('Pengguna'));
    const dialog = await screen.findByRole('dialog', { name: 'Perubahan belum disimpan' });
    expect(within(dialog).getByText(/Pindah halaman dan buang perubahan tersebut\?/)).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(jalur()).toBe('/admin/basis-pengetahuan');
    expect(screen.getByText('Ada perubahan')).toBeInTheDocument();
    expect(menu('Knowledge Base')).toHaveAttribute('aria-current', 'page');
  });

  it('tombol X pada dialog juga menahan di halaman', async () => {
    const { pengguna, jalur } = await bukaKotor();
    await pengguna.click(menu('Pengguna'));
    const dialog = await screen.findByRole('dialog', { name: 'Perubahan belum disimpan' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(jalur()).toBe('/admin/basis-pengetahuan');
  });

  it('konfirmasi "Tinggalkan halaman" berpindah, dan kunjungan kembali tidak bertanya lagi', async () => {
    const { pengguna, jalur } = await bukaKotor();
    await pengguna.click(menu('Pengguna'));
    const dialog = await screen.findByRole('dialog', { name: 'Perubahan belum disimpan' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tinggalkan halaman' }));
    await waitFor(() => expect(jalur()).toBe('/admin/pengguna'));
    expect(await screen.findByText('Isi tab Pengguna')).toBeInTheDocument();
    // Dialog tidak ditanyakan dua kali untuk satu perpindahan.
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    await pengguna.click(menu('Knowledge Base'));
    await waitFor(() => expect(jalur()).toBe('/admin/basis-pengetahuan'));
    expect(await screen.findByText('Bersih')).toBeInTheDocument();
    await pengguna.click(menu('Pengguna'));
    await waitFor(() => expect(jalur()).toBe('/admin/pengguna'));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('pemilih halaman layar kecil juga menanyakan perubahan yang belum disimpan', async () => {
    const { pengguna, jalur } = await bukaKotor();
    await pengguna.selectOptions(screen.getByRole('combobox', { name: 'Halaman admin' }), 'users');
    const dialog = await screen.findByRole('dialog', { name: 'Perubahan belum disimpan' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(jalur()).toBe('/admin/basis-pengetahuan');
  });

  it('navigasi di luar menu (mis. tombol kembali) ditahan dialog "Tinggalkan halaman ini?"; Batal menahan, Tinggalkan melanjutkan', async () => {
    const { router, pengguna, jalur } = await bukaKotor();
    act(() => { router.navigate('/admin/pengguna'); });
    const dialog = await screen.findByRole('dialog', { name: 'Tinggalkan halaman ini?' });
    expect(within(dialog).getByText('Perubahan pada halaman ini belum disimpan dan akan hilang.')).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(jalur()).toBe('/admin/basis-pengetahuan');
    expect(screen.getByText('Ada perubahan')).toBeInTheDocument();

    act(() => { router.navigate('/admin/pengguna'); });
    const lagi = await screen.findByRole('dialog', { name: 'Tinggalkan halaman ini?' });
    await pengguna.click(within(lagi).getByRole('button', { name: 'Tinggalkan' }));
    await waitFor(() => expect(jalur()).toBe('/admin/pengguna'));
    expect(await screen.findByText('Isi tab Pengguna')).toBeInTheDocument();
  });

  it('navigasi di luar menu tanpa perubahan lolos tanpa dialog', async () => {
    const { router, jalur } = tampilkan(SISTEM, '/admin/basis-pengetahuan');
    await screen.findByText('Bersih');
    act(() => { router.navigate('/admin/pengguna'); });
    await waitFor(() => expect(jalur()).toBe('/admin/pengguna'));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('admin perusahaan: tombol Chat Analitik ikut ditahan penjaga saat Role Perusahaan punya perubahan', async () => {
    const { pengguna, jalur } = await bukaKotor('/admin/role-perusahaan', PERUSAHAAN);
    await pengguna.click(screen.getAllByRole('button', { name: 'Buka Chat Analitik' })[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Tinggalkan halaman ini?' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(jalur()).toBe('/admin/role-perusahaan');

    await pengguna.click(screen.getAllByRole('button', { name: 'Buka Chat Analitik' })[0]);
    const lagi = await screen.findByRole('dialog', { name: 'Tinggalkan halaman ini?' });
    await pengguna.click(within(lagi).getByRole('button', { name: 'Tinggalkan' }));
    await waitFor(() => expect(jalur()).toBe('/chat'));
  });

  it('saat halaman sibuk menyimpan, perpindahan menu diabaikan tanpa dialog', async () => {
    const { pengguna, jalur } = tampilkan(SISTEM, '/admin/basis-pengetahuan');
    await pengguna.click(await screen.findByRole('button', { name: 'Ganti sibuk' }));
    await pengguna.click(menu('Pengguna'));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(jalur()).toBe('/admin/basis-pengetahuan');
  });

  it('menutup tab peramban ditahan dialog bawaan hanya bila ada perubahan', async () => {
    tampilkan(SISTEM, '/admin/basis-pengetahuan');
    const bersih = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(bersih);
    expect(bersih.defaultPrevented).toBe(false);

    await userEvent.click(await screen.findByRole('button', { name: 'Ubah isian' }));
    await waitFor(() => {
      const kotor = new Event('beforeunload', { cancelable: true });
      window.dispatchEvent(kotor);
      expect(kotor.defaultPrevented).toBe(true);
    });
  });
});

describe('AdminLayout: keluar', () => {
  it('tanpa perubahan, Keluar langsung memanggil onLogout', async () => {
    const { pengguna, onLogout } = tampilkan(SISTEM);
    await screen.findByText('Isi tab Dashboard');
    await pengguna.click(screen.getAllByRole('button', { name: 'Keluar' })[0]);
    expect(onLogout).toHaveBeenCalledTimes(1);
  });

  it('dengan perubahan, Keluar bertanya dulu: Batal tidak keluar, konfirmasi keluar', async () => {
    const { pengguna, onLogout } = tampilkan(SISTEM, '/admin/basis-pengetahuan');
    await pengguna.click(await screen.findByRole('button', { name: 'Ubah isian' }));
    await pengguna.click(screen.getAllByRole('button', { name: 'Keluar' })[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Keluar dengan perubahan belum disimpan?' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(onLogout).not.toHaveBeenCalled();

    await pengguna.click(screen.getAllByRole('button', { name: 'Keluar' })[0]);
    const lagi = await screen.findByRole('dialog', { name: 'Keluar dengan perubahan belum disimpan?' });
    await pengguna.click(within(lagi).getByRole('button', { name: 'Keluar' }));
    await waitFor(() => expect(onLogout).toHaveBeenCalledTimes(1));
  });
});
