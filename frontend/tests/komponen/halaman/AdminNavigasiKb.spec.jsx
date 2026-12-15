// Navigasi panel admin ke tab Knowledge Base lewat AdminLayout (data router, karena AdminLayout memakai useBlocker).
// Memuat skenario e2e: admin-kb-navigation.spec.mjs (Back ditahan saat ada draf KB) dan qa_admin.spec.mjs QA-A05.
// Tab admin dimuat lazy, jadi menunggu pertama diberi waktu lebih lama.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { RouterProvider, createMemoryRouter } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import AdminLayout from '../../../src/components/Admin/AdminLayout';
import { lupakanKeadaanNavigasi } from '../../../src/utils/adminNavigationGuard';
import { ambil, galat500 } from './bantuAdmin.jsx';

vi.setConfig({ testTimeout: 30000 });

const ADMIN = { role: 'admin', username: 'navigation-guard-test' };
const LAMA = { timeout: 15000 };

function pasangEndpoint() {
  ambil('/admin/errors/summary', { open_count: 0, latest_activity: null });
  // Isi dashboard tidak diperiksa di sini; galat membuat dashboard tampil sebagai keadaan galat tanpa grafik.
  galat500('get', '/admin/ai-metrics/dashboard');
  ambil('/admin/tenants', { tenants: [{ branch_code: 'KB_GUARD', branch_name: 'KB Guard', db_engine: 'postgresql' }] });
  ambil('/admin/tenants/KB_GUARD/knowledge-base', { branch_code: 'KB_GUARD', knowledge_base: {}, sumber: 'default' });
  ambil('/admin/global-kb/stats', { total: 0, text: 0, example: 0 });
  ambil('/admin/global-kb/items', { items: [], total: 0 });
}

function renderPanel(awal) {
  const router = createMemoryRouter(
    [{ path: '/admin/:tabSlug/*', element: <AdminLayout user={ADMIN} onLogout={() => {}} /> }],
    { initialEntries: awal },
  );
  const pengguna = userEvent.setup();
  render(<><Toaster /><RouterProvider router={router} /></>);
  return { router, pengguna };
}

const jalur = (router) => router.state.location.pathname;
const bukaKb = async (pengguna, router) => {
  await pengguna.click(await screen.findByRole('link', { name: 'Knowledge Base' }, LAMA));
  await screen.findByRole('heading', { name: 'Pengetahuan cabang' }, LAMA);
  expect(jalur(router)).toBe('/admin/basis-pengetahuan');
};

afterEach(() => { lupakanKeadaanNavigasi('/admin/basis-pengetahuan'); });

describe('Navigasi panel admin ke Knowledge Base', () => {
  it('tab Knowledge Base terpisah: judul, sub-tab KB per Tenant, dan KB Global termuat (QA-A05)', async () => {
    pasangEndpoint();
    const { router, pengguna } = renderPanel(['/admin/basis-pengetahuan']);

    expect(await screen.findByRole('heading', { name: 'Knowledge Base' }, LAMA)).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: /KB per Tenant/ }, LAMA)).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: /^KB Global$/ }));
    expect(await screen.findByText('Global Knowledge Base')).toBeInTheDocument();
    expect(jalur(router)).toBe('/admin/basis-pengetahuan');
  });

  it('tanpa draf, pindah tab dan tombol Back berjalan langsung tanpa pertanyaan', async () => {
    pasangEndpoint();
    const { router, pengguna } = renderPanel(['/admin/dashboard']);
    await bukaKb(pengguna, router);

    await act(async () => { await router.navigate(-1); });
    await waitFor(() => expect(jalur(router)).toBe('/admin/dashboard'));
    expect(screen.queryByRole('dialog', { name: 'Tinggalkan halaman ini?' })).not.toBeInTheDocument();
  });

  it('Back peramban saat menyusun entri KB ditahan modal aplikasi: Batal tetap di sini, Tinggalkan kembali ke dashboard', async () => {
    pasangEndpoint();
    const { router, pengguna } = renderPanel(['/admin/dashboard']);
    await bukaKb(pengguna, router);
    await pengguna.click(screen.getByRole('button', { name: 'Tambah entri' }));
    expect(await screen.findByRole('dialog', { name: /Tambah definisi/ })).toBeInTheDocument();

    await act(async () => { router.navigate(-1); });
    const tanya = await screen.findByRole('dialog', { name: 'Tinggalkan halaman ini?' });
    expect(tanya).toHaveTextContent('belum disimpan');

    await pengguna.click(within(tanya).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Tinggalkan halaman ini?' })).not.toBeInTheDocument());
    expect(jalur(router)).toBe('/admin/basis-pengetahuan');
    expect(screen.getByRole('dialog', { name: /Tambah definisi/ })).toBeInTheDocument();

    await act(async () => { router.navigate(-1); });
    const tanyaLagi = await screen.findByRole('dialog', { name: 'Tinggalkan halaman ini?' });
    await pengguna.click(within(tanyaLagi).getByRole('button', { name: 'Tinggalkan' }));
    await waitFor(() => expect(jalur(router)).toBe('/admin/dashboard'));
  });

  it('klik tab lain di sidebar saat ada draf ditanyakan lewat dialog sendiri: Batal bertahan, Tinggalkan halaman berpindah', async () => {
    pasangEndpoint();
    const { router, pengguna } = renderPanel(['/admin/dashboard']);
    await bukaKb(pengguna, router);
    await pengguna.click(screen.getByRole('button', { name: 'Tambah entri' }));
    await screen.findByRole('dialog', { name: /Tambah definisi/ });

    await pengguna.click(screen.getByRole('link', { name: 'Dashboard' }));
    let tanya = await screen.findByRole('dialog', { name: 'Perubahan belum disimpan' });
    expect(tanya).toHaveTextContent('Pindah halaman dan buang perubahan tersebut?');
    await pengguna.click(within(tanya).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Perubahan belum disimpan' })).not.toBeInTheDocument());
    expect(jalur(router)).toBe('/admin/basis-pengetahuan');

    await pengguna.click(screen.getByRole('link', { name: 'Dashboard' }));
    tanya = await screen.findByRole('dialog', { name: 'Perubahan belum disimpan' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Tinggalkan halaman' }));
    await waitFor(() => expect(jalur(router)).toBe('/admin/dashboard'));
  });
});
