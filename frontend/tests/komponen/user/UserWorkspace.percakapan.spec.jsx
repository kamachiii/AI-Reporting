// Workspace chat: riwayat percakapan (sidebar), konteks sesi pada pertanyaan lanjutan, percakapan baru, hapus,
// serta alat di header (Template, Pemakaian, logout).
import { beforeAll, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { server, http, HttpResponse, API } from '../server.js';
import {
  aliranSse, balasanSse, streamLangsung, renderWorkspace, kolomPertanyaan, tanya, tanyaDenganAliran, tungguCabangSiap,
  tungguSusulan, pasangDialogJsdom, jawabanTabel, ringkasanPercakapan, riwayat,
} from './bantuChat.jsx';

vi.mock('../../../src/components/User/AnalyticsChart', () => ({ default: () => null }));
vi.mock('../../../src/components/User/blok/GrafikBlok', () => ({ default: () => null }));

const main = () => within(screen.getByRole('main'));
const sidebar = () => within(screen.getByRole('complementary', { name: 'Riwayat Percakapan' }));
const KUNCI_AKTIF = 'dms.active-conversation.v1:7:TST_01';
const DAFTAR = [ringkasanPercakapan(11, 'Penjualan unit 2025'), ringkasanPercakapan(12, 'Stok suku cadang')];
const PESAN = {
  11: riwayat(11, { pertanyaan: 'Berapa unit terjual?', jawaban: jawabanTabel({ conversation_id: 11, ringkasan: 'Unit terjual pada 2025 sebanyak 120.' }) }),
  12: riwayat(12, { pertanyaan: 'Stok apa yang menipis?', jawaban: jawabanTabel({ conversation_id: 12, ringkasan: 'Ada tiga suku cadang menipis.' }) }),
};
const tombolBaru = () => sidebar().getByRole('button', { name: /^Percakapan Baru/ });

describe('UserWorkspace: memuat riwayat', () => {
  it('membuka percakapan terbaru: daftar di sidebar, pertanyaan lama, dan kartu jawabannya', async () => {
    const { catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN });
    await tungguCabangSiap(catatan);
    expect(await main().findByText('Berapa unit terjual?')).toBeInTheDocument();
    expect(await main().findByText('Unit terjual pada 2025 sebanyak 120.')).toBeInTheDocument();
    expect(main().getByText('Dealer Utara', { selector: 'td' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Eksplorasi Data & Kinerja Dealer' })).not.toBeInTheDocument();
    expect(catatan.pesan).toEqual([{ id: '11', before: null }]);
    expect(sidebar().getByRole('button', { name: 'Penjualan unit 2025' })).toHaveAttribute('aria-current', 'true');
    expect(sidebar().getByRole('button', { name: 'Stok suku cadang' })).not.toHaveAttribute('aria-current');
    expect(sidebar().getByText('2 percakapan tersimpan')).toBeInTheDocument();
    expect(sessionStorage.getItem(KUNCI_AKTIF)).toBe('{"kind":"saved","id":11}');
  });

  it('memakai percakapan yang terakhir dipilih di sesi ini, bukan yang teratas', async () => {
    sessionStorage.setItem(KUNCI_AKTIF, '{"kind":"saved","id":12}');
    const { catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN });
    await tungguCabangSiap(catatan);
    expect(await main().findByText('Ada tiga suku cadang menipis.')).toBeInTheDocument();
    expect(catatan.pesan.map((p) => p.id)).toEqual(['12']);
  });

  it('percakapan baru yang dipilih di sesi ini tidak memuat riwayat apa pun', async () => {
    sessionStorage.setItem(KUNCI_AKTIF, '{"kind":"new"}');
    const { catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN });
    await tungguCabangSiap(catatan);
    expect(await screen.findByRole('heading', { name: 'Eksplorasi Data & Kinerja Dealer' })).toBeInTheDocument();
    expect(catatan.pesan).toHaveLength(0);
    expect(sidebar().getByRole('button', { name: 'Penjualan unit 2025' })).not.toHaveAttribute('aria-current');
  });

  it('tanpa riwayat sama sekali: layar awal dan arsip kosong', async () => {
    const { catatan } = renderWorkspace();
    await tungguCabangSiap(catatan);
    expect(screen.getByRole('heading', { name: 'Eksplorasi Data & Kinerja Dealer' })).toBeInTheDocument();
    expect(sidebar().getByText('Arsip Masih Kosong')).toBeInTheDocument();
  });

  it('pesan asisten bukan JSON ditampilkan apa adanya sebagai galat; kegagalan tersimpan bisa dicoba lagi', async () => {
    const { pengguna, catatan } = renderWorkspace({
      percakapan: [ringkasanPercakapan(11, 'Percakapan rusak')],
      pesan: { 11: { messages: [
        { id: 1, role: 'user', content: 'tanya satu', created_at: new Date().toISOString() },
        { id: 2, role: 'assistant', content: 'teks mentah dari server', created_at: new Date().toISOString() },
        { id: 3, role: 'user', content: 'tanya dua', created_at: new Date().toISOString() },
        { id: 4, role: 'assistant', content: JSON.stringify({ source: 'vanna_error', ringkasan: 'Waktu habis.', question: 'tanya dua', failure: { code: 'query_timeout' } }), created_at: new Date().toISOString() },
      ], next_before_id: null } },
      stream: streamLangsung(jawabanTabel({ conversation_id: 11, ringkasan: 'Berhasil sekarang.' })),
    });
    await tungguCabangSiap(catatan);
    expect(await main().findByText('teks mentah dari server')).toBeInTheDocument();
    expect(main().getByText('Waktu Eksekusi Query Habis')).toBeInTheDocument();
    expect(main().getByText('Waktu habis.')).toBeInTheDocument();
    await pengguna.click(main().getByRole('button', { name: 'Coba Lagi' }));
    expect(await main().findByText('Berhasil sekarang.')).toBeInTheDocument();
    expect(catatan.stream[0].badan).toEqual({ branch_code: 'TST_01', question: 'tanya dua', conversation_id: 11 });
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });
});

describe('UserWorkspace: konteks sesi pada pertanyaan', () => {
  it('pertanyaan lanjutan pada percakapan yang dimuat membawa id percakapan itu', async () => {
    const { pengguna, catatan } = renderWorkspace({
      percakapan: DAFTAR, pesan: PESAN, stream: streamLangsung(jawabanTabel({ conversation_id: 11, ringkasan: 'Jawaban lanjutan.' })),
    });
    await tungguCabangSiap(catatan);
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
    await tanya(pengguna, 'rinci per bulan');
    await main().findByText('Jawaban lanjutan.');
    expect(catatan.stream[0].badan).toEqual({ branch_code: 'TST_01', question: 'rinci per bulan', conversation_id: 11 });
    // riwayat lama tetap di atas pertanyaan baru
    const teks = screen.getByRole('main').textContent;
    expect(teks.indexOf('Berapa unit terjual?')).toBeLessThan(teks.indexOf('rinci per bulan'));
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('memilih percakapan lain mengganti isi layar dan pertanyaan berikutnya memakai id percakapan itu', async () => {
    const { pengguna, catatan } = renderWorkspace({
      percakapan: DAFTAR, pesan: PESAN, stream: streamLangsung(jawabanTabel({ conversation_id: 12, ringkasan: 'Jawaban untuk stok.' })),
    });
    await tungguCabangSiap(catatan);
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
    await pengguna.click(sidebar().getByRole('button', { name: 'Stok suku cadang' }));
    expect(await main().findByText('Ada tiga suku cadang menipis.')).toBeInTheDocument();
    expect(main().queryByText('Unit terjual pada 2025 sebanyak 120.')).not.toBeInTheDocument();
    expect(sidebar().getByRole('button', { name: 'Stok suku cadang' })).toHaveAttribute('aria-current', 'true');
    expect(sessionStorage.getItem(KUNCI_AKTIF)).toBe('{"kind":"saved","id":12}');
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tanya(pengguna, 'stok oli');
    await main().findByText('Jawaban untuk stok.');
    expect(catatan.stream[0].badan).toEqual({ branch_code: 'TST_01', question: 'stok oli', conversation_id: 12 });
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('Percakapan Baru mengosongkan layar dan pertanyaan berikutnya tidak membawa id lama', async () => {
    const { pengguna, catatan } = renderWorkspace({
      percakapan: DAFTAR, pesan: PESAN, stream: streamLangsung(jawabanTabel({ conversation_id: 99, ringkasan: 'Percakapan segar.' })),
    });
    await tungguCabangSiap(catatan);
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
    await pengguna.click(tombolBaru());
    expect(await screen.findByRole('heading', { name: 'Eksplorasi Data & Kinerja Dealer' })).toBeInTheDocument();
    expect(main().queryByText('Berapa unit terjual?')).not.toBeInTheDocument();
    expect(sessionStorage.getItem(KUNCI_AKTIF)).toBe('{"kind":"new"}');
    await tanya(pengguna, 'pertanyaan segar');
    await main().findByText('Percakapan segar.');
    expect(catatan.stream[0].badan).toEqual({ branch_code: 'TST_01', question: 'pertanyaan segar' });
    expect(sessionStorage.getItem(KUNCI_AKTIF)).toBe('{"kind":"saved","id":99}');
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('beberapa giliran berturut-turut tanpa riwayat: id dari jawaban pertama dibawa ke giliran berikutnya dan daftar sidebar diperbarui', async () => {
    let daftar = [];
    const { pengguna, catatan } = renderWorkspace({
      percakapan: () => daftar,
      stream: [
        () => { daftar = [ringkasanPercakapan(55, 'Giliran pertama')]; return streamLangsung(jawabanTabel({ conversation_id: 55, ringkasan: 'Jawaban 1.' }))(); },
        streamLangsung(jawabanTabel({ conversation_id: 55, ringkasan: 'Jawaban 2.' })),
        streamLangsung(jawabanTabel({ conversation_id: 55, ringkasan: 'Jawaban 3.' })),
      ],
    });
    await tungguCabangSiap(catatan);
    await tanya(pengguna, 'giliran pertama');
    await main().findByText('Jawaban 1.');
    expect(await sidebar().findByRole('button', { name: 'Giliran pertama' })).toHaveAttribute('aria-current', 'true');
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tanya(pengguna, 'giliran kedua');
    await main().findByText('Jawaban 2.');
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tanya(pengguna, 'giliran ketiga');
    await main().findByText('Jawaban 3.');
    expect(catatan.stream.map((s) => s.badan)).toEqual([
      { branch_code: 'TST_01', question: 'giliran pertama' },
      { branch_code: 'TST_01', question: 'giliran kedua', conversation_id: 55 },
      { branch_code: 'TST_01', question: 'giliran ketiga', conversation_id: 55 },
    ]);
    // ketiga giliran tampil berurutan pada satu layar
    const teks = screen.getByRole('main').textContent;
    const posisi = ['giliran pertama', 'Jawaban 1.', 'giliran kedua', 'Jawaban 2.', 'giliran ketiga', 'Jawaban 3.'].map((t) => teks.indexOf(t));
    expect(posisi.every((p) => p >= 0)).toBe(true);
    expect(posisi).toEqual([...posisi].sort((x, y) => x - y));
    await tungguSusulan(catatan, { percakapan: 4, layanan: 4 });
  });

  it('selama jawaban berjalan, memilih percakapan lain atau Percakapan Baru diabaikan', async () => {
    const a1 = aliranSse();
    const { pengguna, catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN, stream: () => balasanSse(a1) });
    await tungguCabangSiap(catatan);
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
    await tanyaDenganAliran(pengguna, catatan, a1, 'sedang berjalan');
    await pengguna.click(sidebar().getByRole('button', { name: 'Stok suku cadang' }));
    await pengguna.click(tombolBaru());
    expect(catatan.pesan.map((p) => p.id)).toEqual(['11']);
    expect(main().getByText('Unit terjual pada 2025 sebanyak 120.')).toBeInTheDocument();
    expect(main().getByText('sedang berjalan')).toBeInTheDocument();
    a1.selesai(jawabanTabel({ conversation_id: 11 }));
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });
});

describe('UserWorkspace: riwayat gagal atau panjang', () => {
  it('riwayat percakapan gagal dimuat: peringatan, kolom terkunci, dan Muat ulang riwayat memulihkannya', async () => {
    let gagal = true;
    const { pengguna, catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN });
    server.use(http.get(`${API}/chat/conversations/:id`, ({ params }) => (gagal
      ? HttpResponse.json({ detail: 'rusak' }, { status: 500 }) : HttpResponse.json(PESAN[params.id]))));
    await tungguCabangSiap(catatan).catch(() => {});
    expect(await screen.findByText(/Riwayat belum berhasil dimuat/)).toBeInTheDocument();
    expect(kolomPertanyaan()).toBeDisabled();
    gagal = false;
    await pengguna.click(screen.getByRole('button', { name: 'Muat ulang riwayat' }));
    expect(await main().findByText('Unit terjual pada 2025 sebanyak 120.')).toBeInTheDocument();
    expect(screen.queryByText(/Riwayat belum berhasil dimuat/)).not.toBeInTheDocument();
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
  });

  it('daftar percakapan gagal dimuat: sidebar menawarkan muat ulang dan pulih saat berhasil', async () => {
    let gagal = true;
    const { pengguna } = renderWorkspace({ pesan: PESAN });
    server.use(http.get(`${API}/chat/conversations`, () => (gagal
      ? HttpResponse.json({ detail: 'rusak' }, { status: 500 }) : HttpResponse.json(DAFTAR))));
    expect(await sidebar().findByText('Daftar percakapan belum berhasil dimuat.')).toBeInTheDocument();
    expect(await screen.findByText(/Riwayat belum berhasil dimuat/)).toBeInTheDocument();
    gagal = false;
    await pengguna.click(sidebar().getByRole('button', { name: 'Muat ulang daftar' }));
    expect(await sidebar().findByRole('button', { name: 'Penjualan unit 2025' })).toBeInTheDocument();
    expect(sidebar().queryByText('Daftar percakapan belum berhasil dimuat.')).not.toBeInTheDocument();
  });

  it('Muat pesan sebelumnya mengambil halaman lama dengan kursor dan menaruhnya di atas', async () => {
    const lama = riwayat(11, { pertanyaan: 'Pertanyaan lama sekali', jawaban: jawabanTabel({ ringkasan: 'Jawaban lama sekali.' }), idAwal: 1 });
    const { pengguna, catatan } = renderWorkspace({
      percakapan: [ringkasanPercakapan(11, 'Panjang')],
      pesan: { 11: riwayat(11, { nextBeforeId: 7 }) },
    });
    server.use(http.get(`${API}/chat/conversations/:id`, ({ request }) => {
      const sebelum = new URL(request.url).searchParams.get('before_id');
      catatan.pesan.push({ id: '11', before: sebelum, bertingkat: true });
      return HttpResponse.json(sebelum ? lama : riwayat(11, { nextBeforeId: 7 }));
    }));
    await tungguCabangSiap(catatan);
    await pengguna.click(await screen.findByRole('button', { name: 'Muat pesan sebelumnya' }));
    expect(await main().findByText('Pertanyaan lama sekali')).toBeInTheDocument();
    expect(catatan.pesan.some((p) => p.before === '7')).toBe(true);
    const teks = screen.getByRole('main').textContent;
    expect(teks.indexOf('Pertanyaan lama sekali')).toBeLessThan(teks.indexOf('Berapa unit terjual?'));
    expect(screen.queryByRole('button', { name: 'Muat pesan sebelumnya' })).not.toBeInTheDocument(); // kursor habis
  });
});

describe('UserWorkspace: menghapus percakapan', () => {
  it('menghapus percakapan aktif: konfirmasi di baris, permintaan DELETE, dan layar kembali ke awal', async () => {
    const { pengguna, catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN });
    await tungguCabangSiap(catatan);
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
    await pengguna.click(sidebar().getByRole('button', { name: 'Hapus percakapan Penjualan unit 2025' }));
    await pengguna.click(sidebar().getByRole('button', { name: 'Hapus' }));
    await waitFor(() => expect(catatan.hapus).toEqual(['11']));
    await waitFor(() => expect(sidebar().queryByRole('button', { name: 'Penjualan unit 2025' })).not.toBeInTheDocument());
    expect(await screen.findByRole('heading', { name: 'Eksplorasi Data & Kinerja Dealer' })).toBeInTheDocument();
    expect(sidebar().getByRole('button', { name: 'Stok suku cadang' })).toBeInTheDocument();
    expect(sessionStorage.getItem(KUNCI_AKTIF)).toBe('{"kind":"new"}');
  });

  it('Batal pada konfirmasi baris tidak menghapus apa pun', async () => {
    const { pengguna, catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN });
    await tungguCabangSiap(catatan);
    await pengguna.click(sidebar().getByRole('button', { name: 'Hapus percakapan Stok suku cadang' }));
    await pengguna.click(sidebar().getByRole('button', { name: 'Batal' }));
    expect(catatan.hapus).toHaveLength(0);
    expect(sidebar().getByRole('button', { name: 'Stok suku cadang' })).toBeInTheDocument();
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
  });

  it('Bersihkan menghapus seluruh riwayat cabang setelah konfirmasi', async () => {
    const { pengguna, catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN });
    await tungguCabangSiap(catatan);
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
    await pengguna.click(sidebar().getByRole('button', { name: /Bersihkan/ }));
    await pengguna.click(await screen.findByRole('button', { name: 'Hapus semua' }));
    await waitFor(() => expect(catatan.hapusSemua).toEqual(['TST_01']));
    expect(await screen.findByRole('heading', { name: 'Eksplorasi Data & Kinerja Dealer' })).toBeInTheDocument();
    expect(await sidebar().findByText('Arsip Masih Kosong')).toBeInTheDocument();
  });
});

describe('UserWorkspace: header dan sidebar', () => {
  beforeAll(pasangDialogJsdom);

  it('Ctrl+B menutup dan membuka sidebar riwayat', async () => {
    const { pengguna, catatan } = renderWorkspace({ percakapan: DAFTAR, pesan: PESAN });
    await tungguCabangSiap(catatan);
    await main().findByText('Unit terjual pada 2025 sebanyak 120.');
    expect(screen.getByRole('complementary', { name: 'Riwayat Percakapan' })).toBeInTheDocument();
    await pengguna.keyboard('{Control>}b{/Control}');
    await waitFor(() => expect(screen.queryByRole('complementary', { name: 'Riwayat Percakapan' })).not.toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Buka Riwayat Percakapan' })).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: 'Buka Riwayat Percakapan' }));
    expect(await screen.findByRole('complementary', { name: 'Riwayat Percakapan' })).toBeInTheDocument();
  });

  it('Template membuka jendela daftar template milik cabang dan bisa ditutup', async () => {
    const { pengguna, catatan } = renderWorkspace({
      templates: [{ id: 1, name: 'Laporan bulanan dealer', questions: ['Total penjualan bulan ini'], settings: { period: { kind: 'last_month' } }, updated_at: new Date().toISOString() }],
    });
    await tungguCabangSiap(catatan);
    await pengguna.click(within(screen.getByRole('navigation', { name: 'Alat laporan' })).getByRole('button', { name: 'Template' }));
    const dialog = await screen.findByRole('dialog', { name: 'Template pertanyaan' });
    expect(await within(dialog).findByRole('article', { name: 'Template Laporan bulanan dealer' })).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup Template pertanyaan' }));
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Template pertanyaan' })).not.toBeInTheDocument());
  });

  it('daftar template gagal dimuat: galat tampil (bukan daftar kosong) dengan tombol Muat ulang yang memuat lagi', async () => {
    const templates = [{ id: 1, name: 'Laporan bulanan dealer', questions: ['Total penjualan bulan ini'], settings: { period: { kind: 'last_month' } }, updated_at: new Date().toISOString() }];
    const { pengguna, catatan } = renderWorkspace({ templates });
    let gagal = true;
    server.use(http.get(`${API}/chat/templates`, () => (gagal
      ? HttpResponse.json({ detail: 'gagal' }, { status: 500 })
      : HttpResponse.json({ data: templates, total: 1, page: 1, per_page: 10, total_pages: 1 }))));
    await tungguCabangSiap(catatan);
    await pengguna.click(within(screen.getByRole('navigation', { name: 'Alat laporan' })).getByRole('button', { name: 'Template' }));
    const dialog = await screen.findByRole('dialog', { name: 'Template pertanyaan' });
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Daftar template belum berhasil dimuat. Coba muat ulang.');
    expect(within(dialog).queryByText('Belum ada template')).not.toBeInTheDocument();
    gagal = false;
    await pengguna.click(within(dialog).getByRole('button', { name: 'Muat ulang' }));
    expect(await within(dialog).findByRole('article', { name: 'Template Laporan bulanan dealer' })).toBeInTheDocument();
    expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument();
  });

  it('Pemakaian membuka jendela yang meminta pemakaian untuk cabang aktif', async () => {
    const { pengguna, catatan } = renderWorkspace();
    await tungguCabangSiap(catatan);
    await pengguna.click(within(screen.getByRole('navigation', { name: 'Alat laporan' })).getByRole('button', { name: 'Pemakaian' }));
    await waitFor(() => expect(catatan.usage).toEqual(['TST_01']));
    expect(await screen.findByText('Pemakaian belum berhasil dimuat')).toBeInTheDocument();
  });

  it('Keluar memanggil onLogout', async () => {
    const { pengguna, catatan, onLogout } = renderWorkspace();
    await tungguCabangSiap(catatan);
    await pengguna.click(screen.getByRole('button', { name: 'Keluar dari sesi' }));
    expect(onLogout).toHaveBeenCalledTimes(1);
  });
});
