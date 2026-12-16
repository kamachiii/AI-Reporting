// Pemuatan Global KB: kirim pencarian saat bukan halaman 1 hanya menghasilkan satu permintaan daftar yang benar, dan galat
// statistik ditampilkan tanpa memblokir daftar. Memuat ulang setelah tulis diuji di KnowledgeBaseTab.spec.jsx.
import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import KnowledgeBaseTab from '../../../src/components/Admin/KnowledgeBaseTab';
import { server, http, HttpResponse, API } from '../server.js';
import { renderAdmin, ambil, galat500 } from './bantuAdmin.jsx';

vi.setConfig({ testTimeout: 20000 });

const butirHalaman = (offset) => Array.from({ length: 15 }, (_, i) => ({
  id: offset + i + 1, kind: 'text', content: `Aturan nomor ${offset + i + 1}`, question: null, sql_example: null,
}));

function pasangDasar() {
  ambil('/admin/tenants', { tenants: [{ branch_code: 'KB_GUARD', branch_name: 'KB Guard', db_engine: 'postgresql', db_name_label: 'DB Guard' }] });
  ambil('/admin/tenants/KB_GUARD/knowledge-base', { branch_code: 'KB_GUARD', knowledge_base: { glossary: [], catatan_kolom: {} }, sumber: 'tersimpan' });
}

// Daftar item yang mencatat `offset` dan `q` tiap permintaan; total 40 supaya ada beberapa halaman.
function pasangItem() {
  const permintaan = [];
  server.use(http.get(`${API}/admin/global-kb/items`, ({ request }) => {
    const url = new URL(request.url);
    const offset = Number(url.searchParams.get('offset') || 0);
    permintaan.push({ offset, q: url.searchParams.get('q') });
    return HttpResponse.json({ items: butirHalaman(offset), total: 40 });
  }));
  return permintaan;
}

async function bukaGlobal(pengguna) {
  await pengguna.click(await screen.findByRole('button', { name: /^KB Global$/ }));
  await screen.findByText('Global Knowledge Base');
}

describe('Global KB: pemuatan daftar dan statistik', () => {
  it('kirim pencarian dari halaman 2 hanya meminta halaman 1: tanpa permintaan offset lama', async () => {
    pasangDasar();
    ambil('/admin/global-kb/stats', { total: 40, text: 40, example: 0 });
    const permintaan = pasangItem();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlobal(pengguna);
    await screen.findByText('Aturan nomor 1');

    await pengguna.click(screen.getByRole('button', { name: 'Halaman berikutnya' }));
    await screen.findByText('Aturan nomor 16');
    expect(permintaan.map((p) => p.offset)).toEqual([0, 15]);

    const kolom = screen.getByPlaceholderText('Cari kata kunci...');
    await pengguna.type(kolom, 'omzet');
    await new Promise((selesai) => setTimeout(selesai, 300)); // pemuatan akibat mengetik selesai dulu
    const sebelum = permintaan.length;

    await pengguna.type(kolom, '{Enter}');
    await waitFor(() => expect(permintaan.length).toBeGreaterThan(sebelum));
    await new Promise((selesai) => setTimeout(selesai, 300)); // beri kesempatan permintaan susulan tiba
    expect(permintaan.slice(sebelum)).toEqual([{ offset: 0, q: 'omzet' }]);
    expect(await screen.findByText('1 / 3')).toBeInTheDocument();
    expect(screen.getByText('Aturan nomor 1')).toBeInTheDocument();
  });

  it('kirim pencarian di halaman 1 memuat ulang tepat sekali dengan kata kunci terkini', async () => {
    pasangDasar();
    ambil('/admin/global-kb/stats', { total: 40, text: 40, example: 0 });
    const permintaan = pasangItem();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlobal(pengguna);
    await screen.findByText('Aturan nomor 1');

    await pengguna.type(screen.getByPlaceholderText('Cari kata kunci...'), 'x');
    await waitFor(() => expect(permintaan.at(-1)).toEqual({ offset: 0, q: 'x' }));
    const sebelum = permintaan.length;
    await pengguna.type(screen.getByPlaceholderText('Cari kata kunci...'), '{Enter}');
    await waitFor(() => expect(permintaan.length).toBe(sebelum + 1));
    await new Promise((selesai) => setTimeout(selesai, 300));
    expect(permintaan.length).toBe(sebelum + 1);
    expect(permintaan.at(-1)).toEqual({ offset: 0, q: 'x' });
  });

  it('galat statistik menampilkan pesan di bilah statistik dan daftar tetap tampil', async () => {
    pasangDasar();
    galat500('get', '/admin/global-kb/stats', 'Statistik sedang tidak tersedia');
    pasangItem();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlobal(pengguna);

    expect(await screen.findByText('Aturan nomor 1')).toBeInTheDocument();
    const pesan = await screen.findByRole('alert');
    expect(pesan).toHaveTextContent('Statistik sedang tidak tersedia');
  });

  it('muat ulang setelah tulis tetap memperbarui daftar walau statistik gagal', async () => {
    pasangDasar();
    galat500('get', '/admin/global-kb/stats', 'Statistik sedang tidak tersedia');
    const dunia = { items: [{ id: 1, kind: 'text', content: 'Aturan lama', question: null, sql_example: null }] };
    ambil('/admin/global-kb/items', () => ({ items: dunia.items, total: dunia.items.length }));
    server.use(http.post(`${API}/admin/global-kb/items`, async ({ request }) => {
      const badan = await request.json();
      dunia.items = [...dunia.items, { id: 2, ...badan }];
      return HttpResponse.json({ id: 2 });
    }));
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlobal(pengguna);
    await screen.findByText('Aturan lama');

    await pengguna.click(screen.getByRole('button', { name: /Tambah Item/ }));
    const dialog = await screen.findByRole('dialog');
    await pengguna.type(within(dialog).getByPlaceholderText(/Tuliskan aturan bisnis/), 'Aturan baru');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Buat Item' }));

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(await screen.findByText('Aturan baru')).toBeInTheDocument();
    expect(screen.queryByText('Gagal memuat item Global KB')).not.toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Statistik sedang tidak tersedia');
  });
});
