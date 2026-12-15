// Workspace chat: penjaga yang melekat pada orkestrasi (bukan pada satu bagian layar): penolakan hapus saat jawaban
// berjalan, penjaga balapan pemuatan riwayat, dan perilaku panel riwayat di layar sempit.
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import toast from 'react-hot-toast';
import { server, http, HttpResponse, API } from '../server.js';
import {
  aliranSse, balasanSse, renderWorkspace, kolomPertanyaan, tanyaDenganAliran, tungguCabangSiap, tungguSusulan,
  pasangDialogJsdom, jawabanTabel, ringkasanPercakapan, riwayat,
} from './bantuChat.jsx';

vi.mock('../../../src/components/User/AnalyticsChart', () => ({ default: () => null }));
vi.mock('../../../src/components/User/blok/GrafikBlok', () => ({ default: () => null }));

const main = () => within(screen.getByRole('main'));
const sidebar = () => within(screen.getByRole('complementary', { name: 'Riwayat Percakapan' }));
const DAFTAR = [ringkasanPercakapan(11, 'Penjualan unit 2025'), ringkasanPercakapan(12, 'Stok suku cadang')];
const PESAN = {
  11: riwayat(11, { pertanyaan: 'Berapa unit terjual?', jawaban: jawabanTabel({ conversation_id: 11, ringkasan: 'Unit terjual pada 2025 sebanyak 120.' }) }),
  12: riwayat(12, { pertanyaan: 'Stok apa yang menipis?', jawaban: jawabanTabel({ conversation_id: 12, ringkasan: 'Ada tiga suku cadang menipis.' }) }),
};

afterEach(() => { vi.restoreAllMocks(); });

describe('UserWorkspace: hapus saat jawaban berjalan', () => {
  it('menghapus percakapan yang sedang dijawab ditolak dengan pesan dan tidak mengirim DELETE', async () => {
    const galat = vi.spyOn(toast, 'error').mockImplementation(() => '');
    const a1 = aliranSse();
    const { pengguna, catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN, stream: () => balasanSse(a1) });
    await tungguCabangSiap(catatan);
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
    await tanyaDenganAliran(pengguna, catatan, a1, 'sedang berjalan');
    await pengguna.click(sidebar().getByRole('button', { name: 'Hapus percakapan Penjualan unit 2025' }));
    await pengguna.click(sidebar().getByRole('button', { name: 'Hapus' }));
    await waitFor(() => expect(galat).toHaveBeenCalledWith('Tunggu jawaban selesai atau batalkan dulu sebelum menghapus percakapan ini.'));
    expect(catatan.hapus).toHaveLength(0);
    expect(sidebar().getByRole('button', { name: 'Penjualan unit 2025' })).toBeInTheDocument();
    a1.selesai(jawabanTabel({ conversation_id: 11 }));
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('Bersihkan saat jawaban berjalan ditolak dengan pesan dan tidak mengirim DELETE', async () => {
    const galat = vi.spyOn(toast, 'error').mockImplementation(() => '');
    const a1 = aliranSse();
    const { pengguna, catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN, stream: () => balasanSse(a1) });
    await tungguCabangSiap(catatan);
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
    await tanyaDenganAliran(pengguna, catatan, a1, 'sedang berjalan');
    await pengguna.click(sidebar().getByRole('button', { name: /Bersihkan/ }));
    await pengguna.click(await screen.findByRole('button', { name: 'Hapus semua' }));
    await waitFor(() => expect(galat).toHaveBeenCalledWith('Tunggu jawaban selesai atau batalkan dulu sebelum menghapus semua riwayat.'));
    expect(catatan.hapusSemua).toHaveLength(0);
    a1.selesai(jawabanTabel({ conversation_id: 11 }));
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });
});

describe('UserWorkspace: penjaga balapan riwayat', () => {
  it('respons lambat percakapan yang sudah ditinggalkan tidak menimpa percakapan yang dipilih sesudahnya', async () => {
    const { pengguna, catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN });
    await tungguCabangSiap(catatan);
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
    let lepas;
    const tertahan = new Promise((selesai) => { lepas = selesai; });
    server.use(http.get(`${API}/chat/conversations/:id`, async ({ params }) => {
      if (params.id === '12') await tertahan;
      return HttpResponse.json(PESAN[params.id]);
    }));
    await pengguna.click(sidebar().getByRole('button', { name: 'Stok suku cadang' }));
    await waitFor(() => expect(kolomPertanyaan()).toBeDisabled());
    await pengguna.click(sidebar().getByRole('button', { name: 'Penjualan unit 2025' }));
    expect(await main().findByText('Unit terjual pada 2025 sebanyak 120.')).toBeInTheDocument();
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    lepas();
    await new Promise((selesai) => setTimeout(selesai, 100));
    expect(main().getByText('Unit terjual pada 2025 sebanyak 120.')).toBeInTheDocument();
    expect(main().queryByText('Ada tiga suku cadang menipis.')).not.toBeInTheDocument();
    expect(kolomPertanyaan()).toBeEnabled();
  });
});

// Pura-pura layar sempit: satu objek MediaQueryList yang dibagi, perubahan lebar dipicu tes.
function pasangLayar(sempit) {
  const pendengar = [];
  const media = { matches: sempit, addEventListener: (_, fungsi) => pendengar.push(fungsi), removeEventListener() {} };
  vi.spyOn(window, 'matchMedia').mockImplementation(() => media);
  return { ubah(nilai) { media.matches = nilai; act(() => pendengar.forEach((fungsi) => fungsi())); } };
}

describe('UserWorkspace: panel riwayat di layar sempit', () => {
  beforeAll(pasangDialogJsdom);

  it('mulai tertutup, dibuka dari header sebagai laci, dan menutup sendiri setelah memilih percakapan', async () => {
    pasangLayar(true);
    const { pengguna, catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN });
    await tungguCabangSiap(catatan);
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
    expect(screen.queryByRole('complementary', { name: 'Riwayat Percakapan' })).not.toBeInTheDocument();
    const buka = screen.getByRole('button', { name: 'Buka riwayat percakapan' });
    expect(buka).toHaveAttribute('aria-expanded', 'false');
    await pengguna.click(buka);
    const laci = await screen.findByRole('dialog', { name: 'Riwayat percakapan' });
    await pengguna.click(within(laci).getByRole('button', { name: 'Stok suku cadang' }));
    expect(await main().findByText('Ada tiga suku cadang menipis.')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Riwayat percakapan' })).not.toBeInTheDocument());
  });

  it('melebar ke layar besar membuka panel di samping, menyempit menutupnya lagi', async () => {
    const layar = pasangLayar(true);
    const { catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN });
    await tungguCabangSiap(catatan);
    expect(screen.queryByRole('complementary', { name: 'Riwayat Percakapan' })).not.toBeInTheDocument();
    layar.ubah(false);
    expect(await screen.findByRole('complementary', { name: 'Riwayat Percakapan' })).toBeInTheDocument();
    layar.ubah(true);
    await waitFor(() => expect(screen.queryByRole('complementary', { name: 'Riwayat Percakapan' })).not.toBeInTheDocument());
  });
});
