// Tes penjaga akses di tingkat aplikasi (App.jsx): siapa yang boleh masuk panel admin dan ke mana URL dialihkan.
// Pengganti skenario e2e "role user tidak bisa membuka halaman admin" (qa_admin A03). Panel admin dan ruang kerja
// chat diganti pengganti ringan karena isinya punya tes sendiri; yang diuji di sini adalah keputusan rute.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { configure, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { API, HttpResponse, http, server } from '../server.js';

configure({ asyncUtilTimeout: 4000 });

vi.mock('../../../src/components/Admin/AdminLayout', () => ({
  default: ({ user }) => <p>{`Panel admin untuk ${user.username}`}</p>,
}));
vi.mock('../../../src/components/User/UserWorkspace', () => ({
  default: ({ user }) => <p>{`Ruang kerja chat untuk ${user.username}`}</p>,
}));

const { default: App } = await import('../../../src/App.jsx');

const USER_BIASA = { role: 'user', username: 'e2e-user', branch_code: 'JKT_01' };
const SISTEM = { role: 'admin', username: 'root' };
const PERUSAHAAN = { role: 'user', username: 'dewi', is_company_admin: true, admin_branches: [], companies: ['AUTO'] };

function Lokasi() {
  const l = useLocation();
  return <p data-testid="lokasi">{l.pathname}</p>;
}

// `me` = balasan /auth/me (keadaan hak terkini di server); tanpa ini server mengembalikan profil yang sama.
function tampilkan(profil, rute, me = profil) {
  if (profil) localStorage.setItem('user_data', JSON.stringify(profil));
  server.use(http.get(`${API}/auth/me`, () => HttpResponse.json({ ...me, csrf_token: 'csrf-uji' })));
  return render(<MemoryRouter initialEntries={[rute]}><App /><Lokasi /></MemoryRouter>);
}

const jalur = () => screen.getByTestId('lokasi').textContent;

afterEach(() => { localStorage.clear(); });

describe('App: akses panel admin', () => {
  it('pengguna belum masuk melihat formulir login, bukan panel admin', async () => {
    tampilkan(null, '/admin/pengguna');
    expect(await screen.findByRole('button', { name: 'Masuk ke Platform' })).toBeInTheDocument();
    expect(screen.queryByText(/Panel admin untuk/)).not.toBeInTheDocument();
    expect(jalur()).toBe('/admin/pengguna');
  });

  it('pengguna biasa yang membuka /admin/pengguna dialihkan ke chat dan tidak melihat panel admin', async () => {
    tampilkan(USER_BIASA, '/admin/pengguna');
    expect(await screen.findByText('Ruang kerja chat untuk e2e-user')).toBeInTheDocument();
    expect(jalur()).toBe('/chat');
    expect(screen.queryByText(/Panel admin untuk/)).not.toBeInTheDocument();
    const isi = document.body.textContent.toLowerCase();
    expect(isi).not.toContain('tambah pengguna');
  });

  it.each(['/admin/dashboard', '/admin/kategori-akses', '/admin', '/'])('pengguna biasa di %s berakhir di /chat', async (rute) => {
    tampilkan(USER_BIASA, rute);
    expect(await screen.findByText('Ruang kerja chat untuk e2e-user')).toBeInTheDocument();
    expect(jalur()).toBe('/chat');
  });

  it('admin sistem yang membuka / diarahkan ke Dashboard', async () => {
    tampilkan(SISTEM, '/');
    expect(await screen.findByText('Panel admin untuk root')).toBeInTheDocument();
    expect(jalur()).toBe('/admin/dashboard');
  });

  it('admin sistem yang membuka /chat dialihkan kembali ke panel admin', async () => {
    tampilkan(SISTEM, '/chat');
    expect(await screen.findByText('Panel admin untuk root')).toBeInTheDocument();
    expect(jalur()).toBe('/admin/dashboard');
    expect(screen.queryByText(/Ruang kerja chat/)).not.toBeInTheDocument();
  });

  it('admin perusahaan masuk panel admin lewat /admin', async () => {
    tampilkan(PERUSAHAAN, '/admin');
    expect(await screen.findByText('Panel admin untuk dewi')).toBeInTheDocument();
    expect(jalur()).toBe('/admin/dashboard');
  });

  it('admin perusahaan boleh membuka /chat', async () => {
    tampilkan(PERUSAHAAN, '/chat');
    expect(await screen.findByText('Ruang kerja chat untuk dewi')).toBeInTheDocument();
    expect(jalur()).toBe('/chat');
  });

  it('hak admin dicabut di server: profil tersimpan disegarkan dan pengguna dikeluarkan dari panel admin', async () => {
    // Profil lokal masih admin sistem, tetapi /auth/me sudah melaporkan pengguna biasa.
    tampilkan(SISTEM, '/admin/dashboard', { role: 'user', username: 'root' });
    await waitFor(() => expect(screen.getByText('Ruang kerja chat untuk root')).toBeInTheDocument());
    expect(jalur()).toBe('/chat');
    expect(JSON.parse(localStorage.getItem('user_data')).role).toBe('user');
    expect(JSON.parse(localStorage.getItem('user_data'))).not.toHaveProperty('csrf_token');
  });
});
