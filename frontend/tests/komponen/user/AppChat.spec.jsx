// Alur aplikasi sisi pengguna dari pintu masuk: login -> workspace chat -> logout. App dirender utuh (rute + sesi),
// jadi tes ini menjaga sambungan UserWorkspace dengan App (prop onLogout, hapus sesi, endpoint logout).
import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within, render } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import App from '../../../src/App';
import { server, http, HttpResponse, API } from '../server.js';
import { pasangBackendChat, kolomPertanyaan, tanya, tungguCabangSiap, streamLangsung, jawabanTabel } from './bantuChat.jsx';

vi.mock('../../../src/components/User/AnalyticsChart', () => ({ default: () => null }));
vi.mock('../../../src/components/User/blok/GrafikBlok', () => ({ default: () => null }));

const PROFIL = { user_id: 7, username: 'pengguna-uji', role: 'user', allowed_branches: ['JKT_01'] };
const CABANG_JKT = [{ code: 'JKT_01', name: 'Jakarta', source_engine: undefined }];
const main = () => within(screen.getByRole('main'));

function renderApp() {
  const pengguna = userEvent.setup();
  render(<MemoryRouter initialEntries={['/chat']}><App /></MemoryRouter>);
  return { pengguna };
}

// Sesi tersimpan: App memuat ulang profil dari /auth/me (sekaligus token CSRF).
function sesiTersimpan(backend = {}) {
  localStorage.setItem('user_data', JSON.stringify(PROFIL));
  server.use(http.get(`${API}/auth/me`, () => HttpResponse.json({ ...PROFIL, csrf_token: 'csrf-sesi' })));
  return pasangBackendChat({ cabang: CABANG_JKT, ...backend });
}

afterEach(() => { vi.restoreAllMocks(); });

describe('App: pengguna chat', () => {
  it('sesi tersimpan langsung membuka workspace dengan cabang aktif, kolom pertanyaan, dan Template', async () => {
    const catatan = sesiTersimpan();
    renderApp();
    expect(await screen.findByText('Terhubung ke Jakarta (JKT_01)')).toBeInTheDocument();
    await tungguCabangSiap(catatan);
    expect(kolomPertanyaan()).toHaveAttribute('placeholder', 'Ajukan pertanyaan…');
    expect(screen.getByRole('button', { name: 'Template' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Masuk ke Platform/ })).not.toBeInTheDocument();
  });

  it('login lalu workspace: akun mengisi form, server memberi sesi, dan chat siap dipakai', async () => {
    const dicatat = [];
    const catatan = pasangBackendChat({ cabang: CABANG_JKT });
    server.use(http.post(`${API}/auth/login`, async ({ request }) => {
      dicatat.push(await request.json());
      return HttpResponse.json({ ...PROFIL, csrf_token: 'csrf-login', access_token: 'tidak-dipakai' });
    }));
    const { pengguna } = renderApp();
    await pengguna.type(await screen.findByLabelText('Username'), 'pengguna-uji');
    await pengguna.type(screen.getByLabelText('Password'), 'kata-sandi-uji');
    await pengguna.click(screen.getByRole('button', { name: 'Masuk ke Platform' }));
    expect(await screen.findByText('Terhubung ke Jakarta (JKT_01)')).toBeInTheDocument();
    expect(dicatat).toEqual([{ username: 'pengguna-uji', password: 'kata-sandi-uji' }]);
    await tungguCabangSiap(catatan);
    // profil tersimpan tanpa token
    expect(JSON.parse(localStorage.getItem('user_data'))).toEqual(PROFIL);
  });

  it('tanya revenue lewat UI: pertanyaan terkirim dengan token CSRF sesi dan kartu jawaban tampil tanpa galat konsol', async () => {
    const galatKonsol = vi.spyOn(console, 'error').mockImplementation(() => {});
    const catatan = sesiTersimpan({ stream: streamLangsung(jawabanTabel({ ringkasan: 'Total revenue dealer 2025 adalah Rp 1 Miliar.' }), ['Memahami pertanyaan']) });
    const { pengguna } = renderApp();
    await screen.findByText('Terhubung ke Jakarta (JKT_01)');
    await tungguCabangSiap(catatan);
    await tanya(pengguna, 'total revenue dealer 2025');
    expect(await main().findByText('Total revenue dealer 2025 adalah Rp 1 Miliar.')).toBeInTheDocument();
    expect(main().getByRole('table')).toBeInTheDocument();
    expect(catatan.stream[0].badan).toEqual({ branch_code: 'JKT_01', question: 'total revenue dealer 2025' });
    expect(catatan.stream[0].csrf).toBe('csrf-sesi');
    await waitFor(() => expect(catatan.percakapan.length).toBeGreaterThanOrEqual(2));
    await waitFor(() => expect(catatan.layanan.length).toBeGreaterThanOrEqual(2));
    expect(galatKonsol).not.toHaveBeenCalled();
  });

  it('Keluar memanggil endpoint logout tanpa token CSRF, menghapus profil tersimpan, dan kembali ke halaman login', async () => {
    const catatan = sesiTersimpan();
    const header = [];
    server.use(http.post(`${API}/auth/logout`, ({ request }) => { header.push(request.headers.get('x-csrf-token')); return HttpResponse.json({ ok: true }); }));
    const { pengguna } = renderApp();
    await screen.findByText('Terhubung ke Jakarta (JKT_01)');
    await tungguCabangSiap(catatan);
    await pengguna.click(screen.getByRole('button', { name: 'Keluar dari sesi' }));
    expect(await screen.findByRole('button', { name: 'Masuk ke Platform' })).toBeInTheDocument();
    await waitFor(() => expect(header).toEqual([null]));
    expect(localStorage.getItem('user_data')).toBeNull();
    expect(screen.queryByRole('textbox', { name: 'Pertanyaan analitik' })).not.toBeInTheDocument();
  });

  it('logout tetap membersihkan sesi lokal walau server gagal merespons', async () => {
    const catatan = sesiTersimpan();
    server.use(http.post(`${API}/auth/logout`, () => HttpResponse.error()));
    const { pengguna } = renderApp();
    await screen.findByText('Terhubung ke Jakarta (JKT_01)');
    await tungguCabangSiap(catatan);
    await pengguna.click(screen.getByRole('button', { name: 'Keluar dari sesi' }));
    expect(await screen.findByRole('button', { name: 'Masuk ke Platform' })).toBeInTheDocument();
    expect(localStorage.getItem('user_data')).toBeNull();
  });
});
