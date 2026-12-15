import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { Route, Routes, useLocation } from 'react-router-dom';
import ErrorCenterTab from '../../../src/components/Admin/ErrorCenterTab';
import { API, HttpResponse, http, rekam, server } from '../server.js';
import { renderDenganRouter } from '../bantu.jsx';

// Seratus kartu dirender ulang tiap halaman; jsdom lambat, jadi tunggu lebih lama dari bawaan.
const LAMA = { timeout: 10000 };

const insiden = (id, ubah = {}) => ({
  id, category: 'role_scope_configuration', code: 'permission_row_missing', cause_type: 'unknown',
  reason_code: 'permission_row_missing', branch_code: 'BR_01', role: 'sales_manager',
  summary: 'Verifikasi izin role gagal.', first_seen_at: '2026-11-04T00:00:00Z',
  last_seen_at: '2026-11-04T00:00:01Z', occurrence_count: 1, status: 'open', last_audit_id: 44, ...ubah,
});

// Peladen daftar insiden: mencatat parameter query tiap permintaan GET /admin/errors.
function daftarInsiden(balasan) {
  const permintaan = [];
  server.use(http.get(`${API}/admin/errors`, ({ request }) => {
    const url = new URL(request.url);
    permintaan.push(Object.fromEntries(url.searchParams));
    return balasan(url.searchParams);
  }));
  return permintaan;
}

function Lokasi() {
  const l = useLocation();
  return <p data-testid="lokasi">{l.pathname}{l.search}</p>;
}

function tampilkan(rute = '/admin/error-alert', props = {}) {
  return renderDenganRouter(
    <Routes>
      <Route path="/admin/error-alert" element={<><ErrorCenterTab {...props} /><Lokasi /></>} />
      <Route path="*" element={<Lokasi />} />
    </Routes>,
    { rute },
  );
}

vi.setConfig({ testTimeout: 20000 });

describe('ErrorCenterTab', () => {
  it('menampilkan insiden setelah data dimuat', async () => {
    daftarInsiden(() => HttpResponse.json({ data: [insiden(8, { occurrence_count: 3 })], total: 1 }));
    tampilkan();
    expect(await screen.findByText('Verifikasi izin role gagal.')).toBeInTheDocument();
    expect(screen.getByText('3 kali')).toBeInTheDocument();
    expect(screen.getByText('Belum ditangani', { selector: 'span' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Tandai ditangani' })).toBeInTheDocument();
    expect(screen.getByText('Menampilkan 1–1 dari 1 insiden')).toBeInTheDocument();
  });

  it('menampilkan kerangka memuat selagi permintaan berjalan', async () => {
    let lepas;
    const tahan = new Promise(r => { lepas = r; });
    server.use(http.get(`${API}/admin/errors`, async () => { await tahan; return HttpResponse.json({ data: [], total: 0 }); }));
    tampilkan();
    expect(await screen.findByText('Memuat insiden…')).toBeInTheDocument();
    lepas();
    expect(await screen.findByText('Tidak ada insiden yang menunggu penanganan.')).toBeInTheDocument();
    expect(screen.queryByText('Memuat insiden…')).not.toBeInTheDocument();
  });

  it('galat server (500) menampilkan pesan dan tombol Coba lagi yang memuat ulang dan berhasil', async () => {
    let gagal = true;
    const permintaan = daftarInsiden(() => (gagal
      ? new HttpResponse(null, { status: 500 })
      : HttpResponse.json({ data: [insiden(8)], total: 1 })));
    const { pengguna } = tampilkan();
    const alarm = await screen.findByRole('alert');
    expect(alarm).toHaveTextContent('Pusat error belum berhasil dimuat. Periksa koneksi, lalu coba lagi.');
    const dimuat = permintaan.length;
    gagal = false;
    await pengguna.click(within(alarm).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('Verifikasi izin role gagal.')).toBeInTheDocument();
    expect(permintaan.length).toBeGreaterThan(dimuat);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('keadaan kosong: pesan berbeda untuk filter Belum ditangani dan filter lain', async () => {
    daftarInsiden(() => HttpResponse.json({ data: [], total: 0 }));
    const { pengguna } = tampilkan();
    expect(await screen.findByText('Tidak ada insiden yang menunggu penanganan.')).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: 'Selesai' }));
    expect(await screen.findByText('Tidak ada insiden pada status ini.')).toBeInTheDocument();
  });

  it('respons yang bentuknya tidak valid dianggap galat, bukan daftar kosong', async () => {
    daftarInsiden(() => HttpResponse.json({ data: 'bukan-daftar' }));
    tampilkan();
    expect(await screen.findByRole('alert')).toHaveTextContent('Pusat error belum berhasil dimuat');
    expect(screen.queryByText('Tidak ada insiden yang menunggu penanganan.')).not.toBeInTheDocument();
  });

  it('filter status mengirim parameter status, limit, dan offset yang benar', async () => {
    const permintaan = daftarInsiden(() => HttpResponse.json({ data: [insiden(8)], total: 1 }));
    const { pengguna } = tampilkan();
    await screen.findByText('Verifikasi izin role gagal.');
    expect(permintaan.at(-1)).toEqual({ status: 'open', limit: '100', offset: '0' });
    await pengguna.click(screen.getByRole('button', { name: 'Semua' }));
    await waitFor(() => expect(permintaan.at(-1)).toEqual({ status: 'all', limit: '100', offset: '0' }));
    expect(screen.getByRole('button', { name: 'Semua' })).toHaveAttribute('aria-pressed', 'true');
    await pengguna.click(screen.getByRole('button', { name: 'Sedang ditangani' }));
    await waitFor(() => expect(permintaan.at(-1).status).toBe('acknowledged'));
  });

  it('tombol muat ulang meminta daftar sekali lagi', async () => {
    const permintaan = daftarInsiden(() => HttpResponse.json({ data: [insiden(8)], total: 1 }));
    const { pengguna } = tampilkan();
    await screen.findByText('Verifikasi izin role gagal.');
    const awal = permintaan.length;
    await pengguna.click(screen.getByRole('button', { name: 'Muat ulang insiden' }));
    await waitFor(() => expect(permintaan.length).toBeGreaterThan(awal));
  });

  it('alur status: Tandai ditangani mengirim PATCH status acknowledged lalu memuat ulang daftar', async () => {
    // Server menjawab dengan status baru begitu PATCH tercatat, sehingga muat ulang tidak berebut dengan tes.
    let patch = [];
    const permintaan = daftarInsiden(() => HttpResponse.json({ data: [insiden(8, { status: patch.length ? 'acknowledged' : 'open' })], total: 1 }));
    patch = rekam('patch', '/admin/errors/8/status', { id: 8, status: 'acknowledged' });
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Tandai ditangani' }));
    await waitFor(() => expect(patch).toHaveLength(1));
    expect(patch[0].badan).toEqual({ status: 'acknowledged' });
    expect(patch[0].csrf).toBe('csrf-uji');
    // Setelah berhasil, daftar dimuat ulang dan kartu memperlihatkan tombol Selesaikan (tanpa Tandai ditangani).
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Tandai ditangani' })).not.toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Selesaikan' })).toBeInTheDocument();
    expect(screen.getByText('Sedang ditangani', { selector: 'span' })).toBeInTheDocument();
    expect(permintaan.length).toBeGreaterThan(1);
  });

  it('Selesaikan mengirim status resolved; Buka kembali pada insiden selesai mengirim status open', async () => {
    const permintaan = daftarInsiden(() => HttpResponse.json({ data: [insiden(8, { status: 'acknowledged' })], total: 1 }));
    const patch = rekam('patch', '/admin/errors/8/status');
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Selesaikan' }));
    await waitFor(() => expect(patch).toHaveLength(1));
    expect(patch[0].badan).toEqual({ status: 'resolved' });

    server.use(http.get(`${API}/admin/errors`, () => HttpResponse.json({ data: [insiden(8, { status: 'resolved' })], total: 1 })));
    await pengguna.click(await screen.findByRole('button', { name: 'Buka kembali' }));
    await waitFor(() => expect(patch).toHaveLength(2));
    expect(patch[1].badan).toEqual({ status: 'open' });
    expect(permintaan.length).toBeGreaterThan(0);
  });

  it('galat saat memperbarui status menampilkan pesan dan daftar tetap utuh', async () => {
    daftarInsiden(() => HttpResponse.json({ data: [insiden(8)], total: 1 }));
    server.use(http.patch(`${API}/admin/errors/8/status`, () => new HttpResponse(null, { status: 500 })));
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Tandai ditangani' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Status insiden belum berhasil diperbarui. Coba lagi.');
    expect(screen.getByText('Verifikasi izin role gagal.')).toBeInTheDocument();
  });

  it('paginasi menjangkau insiden setelah 100 pertama (offset 100) dan kembali', { timeout: 30000 }, async () => {
    const baris = id => insiden(id, { category: 'provider_error', code: 'provider_failure', reason_code: 'provider_failure', role: null, last_audit_id: null, summary: `Gagal ke penyedia ${id}.` });
    const permintaan = daftarInsiden(params => {
      const offset = Number(params.get('offset') || 0);
      const data = Array.from({ length: Math.min(100, 101 - offset) }, (_, i) => baris(offset + i + 1));
      return HttpResponse.json({ data, total: 101, limit: 100, offset, status: 'open' });
    });
    const { pengguna } = tampilkan();
    expect(await screen.findByText('Menampilkan 1–100 dari 101 insiden', {}, LAMA)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Sebelumnya' })).toBeDisabled();
    await pengguna.click(screen.getByRole('button', { name: 'Berikutnya' }));
    expect(await screen.findByText('Menampilkan 101–101 dari 101 insiden', {}, LAMA)).toBeInTheDocument();
    expect(permintaan.at(-1).offset).toBe('100');
    expect(screen.getByText('Gagal ke penyedia 101.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Berikutnya' })).toBeDisabled();
    await pengguna.click(screen.getByRole('button', { name: 'Sebelumnya' }));
    expect(await screen.findByText('Menampilkan 1–100 dari 101 insiden', {}, LAMA)).toBeInTheDocument();
    expect(permintaan.at(-1).offset).toBe('0');
  });

  it('pulih dari galat sementara (503) setelah Coba lagi dan menampilkan keadaan kosong', async () => {
    let pulih = false;
    const permintaan = daftarInsiden(() => (pulih
      ? HttpResponse.json({ data: [], total: 0, limit: 100, offset: 0, status: 'open' })
      : HttpResponse.json({ detail: 'unavailable' }, { status: 503 })));
    const { pengguna } = tampilkan();
    const alarm = await screen.findByRole('alert');
    expect(alarm).toHaveTextContent('Pusat error belum berhasil dimuat.');
    const gagal = permintaan.length;
    pulih = true;
    await pengguna.click(within(alarm).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('Tidak ada insiden yang menunggu penanganan.')).toBeInTheDocument();
    expect(permintaan.length).toBeGreaterThan(gagal);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('Buka log audit menuju log dengan sumber penuh dan log_id insiden', async () => {
    daftarInsiden(() => HttpResponse.json({ data: [insiden(8)], total: 1 }));
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Buka log audit' }));
    expect(await screen.findByTestId('lokasi')).toHaveTextContent('/admin/audit-log?period=all&sumber=semua&log_id=44');
  });

  it('tombol langkah berikutnya hanya muncul untuk halaman yang tersedia bagi akun ini', async () => {
    daftarInsiden(() => HttpResponse.json({ data: [insiden(8, { code: 'provider_failure', reason_code: 'provider_failure' })], total: 1 }));
    const { pengguna, unmount } = tampilkan('/admin/error-alert', { halamanTersedia: ['ai-config'] });
    await pengguna.click(await screen.findByRole('button', { name: 'Buka Penyedia & Model AI' }));
    expect(await screen.findByTestId('lokasi')).toHaveTextContent('/admin/ai-config');
    unmount();
    tampilkan('/admin/error-alert', { halamanTersedia: ['kuota-ai'] });
    await screen.findByText(/Penyedia AI menolak/);
    expect(screen.queryByRole('button', { name: 'Buka Penyedia & Model AI' })).not.toBeInTheDocument();
  });

  it('?insiden=<id> membuka filter Semua dan menandai kartu insiden itu', async () => {
    const permintaan = daftarInsiden(() => HttpResponse.json({ data: [insiden(7), insiden(8, { status: 'resolved' })], total: 2 }));
    tampilkan('/admin/error-alert?insiden=8');
    await screen.findAllByText('Verifikasi izin role gagal.');
    expect(permintaan[0].status).toBe('all');
    expect(screen.getByRole('button', { name: 'Semua' })).toHaveAttribute('aria-pressed', 'true');
    const kartu = document.getElementById('insiden-8');
    expect(kartu).toHaveAttribute('aria-current', 'true');
    expect(document.getElementById('insiden-7')).not.toHaveAttribute('aria-current');
  });
});
