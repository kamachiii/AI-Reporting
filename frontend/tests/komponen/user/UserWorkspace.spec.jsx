// Workspace chat pengguna: render awal, kirim pertanyaan, aliran SSE bertahap, galat, dan penghentian.
// Hanya jaringan yang dipalsukan (MSW). Tes mengamati perilaku lewat teks, role, dan badan permintaan, bukan
// struktur internal komponen, supaya tetap berlaku bila UserWorkspace dipecah menjadi hook/komponen.
import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { HttpResponse } from '../server.js';
import {
  PENGGUNA, aliranSse, balasanSse, streamLangsung, renderWorkspace, kolomPertanyaan, tanya,
  tanyaDenganAliran, tungguCabangSiap, tungguSusulan,
  jawabanTabel, jawabanDuaBlok, jawabanKlarifikasi, jawabanPercakapan,
} from './bantuChat.jsx';

vi.mock('../../../src/components/User/AnalyticsChart', () => ({ default: () => null }));
vi.mock('../../../src/components/User/blok/GrafikBlok', () => ({ default: () => null }));

const tombolKirim = () => screen.getByRole('button', { name: 'Kirim Pertanyaan' });
const main = () => within(screen.getByRole('main'));
const INDIKATOR_AWAL = 'Menganalisis pertanyaan dan menyiapkan jawaban…';

// Siapkan workspace dengan satu aliran SSE terkendali dan tunggu sampai siap menerima pertanyaan.
async function siapkan(opsi = {}) {
  const aliran = aliranSse();
  const w = renderWorkspace({ stream: () => balasanSse(aliran), ...opsi });
  await tungguCabangSiap(w.catatan);
  return { ...w, aliran };
}

describe('UserWorkspace: render awal', () => {
  it('menampilkan sumber data aktif, kolom pertanyaan kosong, saran pertanyaan, dan alat laporan', async () => {
    const { catatan } = renderWorkspace();
    await tungguCabangSiap(catatan);
    expect(await screen.findByText('Terhubung ke Cabang Satu (TST_01) · PT Alfa · postgresql')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Eksplorasi Data & Kinerja Dealer' })).toBeInTheDocument();
    expect(kolomPertanyaan()).toHaveValue('');
    expect(kolomPertanyaan()).toHaveAttribute('placeholder', 'Ajukan pertanyaan…');
    expect(tombolKirim()).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Hentikan jawaban' })).not.toBeInTheDocument();
    for (const kategori of ['Penjualan Unit', 'Layanan Bengkel', 'Suku Cadang & Stok', 'Komparasi Kinerja Tahunan']) {
      expect(main().getByRole('button', { name: new RegExp(kategori) })).toBeEnabled();
    }
    const alat = screen.getByRole('navigation', { name: 'Alat laporan' });
    expect(within(alat).getByRole('button', { name: 'Template' })).toBeInTheDocument();
    expect(within(alat).getByRole('button', { name: 'Pemakaian' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Keluar dari sesi' })).toBeInTheDocument();
    expect(screen.getByText('Akses data baca-saja · kueri diperiksa sebelum dijalankan')).toBeInTheDocument();
    expect(document.title).toBe('Chat Analitik · DMS AI Platform');
  });

  it('satu cabang: tidak ada tombol ganti sumber data; pengguna biasa tidak punya tombol Panel Admin', async () => {
    const { catatan } = renderWorkspace();
    await tungguCabangSiap(catatan);
    expect(screen.queryByRole('button', { name: /Ganti sumber data/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Panel Admin' })).not.toBeInTheDocument();
  });

  it('admin platform melihat tombol Panel Admin', async () => {
    const { catatan } = renderWorkspace({ user: { ...PENGGUNA, role: 'admin' } });
    await tungguCabangSiap(catatan);
    expect(screen.getByRole('button', { name: 'Panel Admin' })).toBeInTheDocument();
  });

  it('daftar cabang server gagal dimuat: kode cabang dari login dipakai', async () => {
    const { catatan } = renderWorkspace({ cabang: null });
    await tungguCabangSiap(catatan);
    expect(await screen.findByText('Terhubung ke Basis Data Dealer (TST_01)')).toBeInTheDocument();
    expect(catatan.percakapan).toEqual(['TST_01']);
  });

  it('akun tanpa cabang: pesan penjelasan dan kolom pertanyaan terkunci', async () => {
    renderWorkspace({ user: { ...PENGGUNA, allowed_branches: [] }, cabang: [] });
    expect(await screen.findByText('Akun ini belum ditugaskan ke cabang untuk chat. Hubungi admin perusahaan.')).toBeInTheDocument();
    expect(kolomPertanyaan()).toBeDisabled();
    expect(kolomPertanyaan()).toHaveAttribute('placeholder', 'Pilih cabang aktif terlebih dahulu…');
    expect(main().getByRole('button', { name: /Penjualan Unit/ })).toBeDisabled();
  });

  it('layanan AI yang dilaporkan bermasalah memunculkan peringatan', async () => {
    const { catatan } = renderWorkspace({ layanan: { bermasalah: true } });
    await tungguCabangSiap(catatan);
    expect(await screen.findByText(/Layanan AI sedang bermasalah/)).toBeInTheDocument();
  });

  it('layanan AI sehat: tidak ada peringatan', async () => {
    const { catatan } = renderWorkspace();
    await tungguCabangSiap(catatan);
    await waitFor(() => expect(catatan.layanan).toEqual(['TST_01']));
    expect(screen.queryByText(/Layanan AI sedang bermasalah/)).not.toBeInTheDocument();
  });
});

describe('UserWorkspace: kirim pertanyaan dan jawaban utuh', () => {
  it('Enter mengirim: pertanyaan tampil, indikator tahap muncul, lalu jawaban utuh menggantikan indikator', async () => {
    const { pengguna, catatan, aliran } = await siapkan();
    await tanya(pengguna, 'Berapa total penjualan unit per dealer?');
    await waitFor(() => expect(catatan.stream).toHaveLength(1));

    // saat diproses: pertanyaan tampil, indikator bawaan, kolom terkunci, tombol berhenti menggantikan kirim
    expect(main().getByText('Berapa total penjualan unit per dealer?')).toBeInTheDocument();
    expect(main().getByText(INDIKATOR_AWAL)).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Eksplorasi Data & Kinerja Dealer' })).not.toBeInTheDocument();
    expect(kolomPertanyaan()).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Hentikan jawaban' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Kirim Pertanyaan' })).not.toBeInTheDocument();

    aliran.selesai(jawabanTabel());
    expect(await main().findByText(/Total penjualan unit tahun 2025 adalah/)).toBeInTheDocument();
    expect(main().getByText('Dealer Utara', { selector: 'td' })).toBeInTheDocument();
    expect(main().queryByText(INDIKATOR_AWAL)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Hentikan jawaban' })).not.toBeInTheDocument();
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    expect(kolomPertanyaan()).toHaveValue('');
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('badan permintaan hanya memuat cabang dan pertanyaan (tanpa percakapan) beserta token CSRF', async () => {
    const { pengguna, catatan, aliran } = await siapkan();
    await tanya(pengguna, '  total penjualan 2025  ');
    await waitFor(() => expect(catatan.stream).toHaveLength(1));
    expect(catatan.stream[0].badan).toEqual({ branch_code: 'TST_01', question: 'total penjualan 2025' });
    expect(catatan.stream[0].csrf).toBe('csrf-uji');
    aliran.selesai(jawabanTabel());
    await main().findByText('Dealer Utara', { selector: 'td' });
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('tombol Kirim bekerja seperti Enter, dan teks kosong atau hanya spasi tidak terkirim', async () => {
    const { pengguna, catatan, aliran } = await siapkan();
    await pengguna.type(kolomPertanyaan(), '   ');
    expect(tombolKirim()).toBeDisabled();
    await pengguna.type(kolomPertanyaan(), '{Enter}');
    expect(catatan.stream).toHaveLength(0);
    await pengguna.clear(kolomPertanyaan());
    await pengguna.type(kolomPertanyaan(), 'stok menipis');
    expect(tombolKirim()).toBeEnabled();
    await pengguna.click(tombolKirim());
    await waitFor(() => expect(catatan.stream).toHaveLength(1));
    expect(catatan.stream[0].badan.question).toBe('stok menipis');
    aliran.selesai(jawabanTabel());
    await main().findByText('Dealer Utara', { selector: 'td' });
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('Shift+Enter membuat baris baru, tidak mengirim', async () => {
    const { pengguna, catatan } = await siapkan();
    await pengguna.type(kolomPertanyaan(), 'baris satu{Shift>}{Enter}{/Shift}baris dua');
    expect(kolomPertanyaan()).toHaveValue('baris satu\nbaris dua');
    expect(catatan.stream).toHaveLength(0);
  });

  it('kartu saran di layar awal langsung mengirim pertanyaan contohnya', async () => {
    const { pengguna, catatan, aliran } = await siapkan();
    await pengguna.click(main().getByRole('button', { name: /Layanan Bengkel/ }));
    await waitFor(() => expect(catatan.stream).toHaveLength(1));
    expect(catatan.stream[0].badan.question).toBe('Berapa unit entry WO servis dan mekanik aktif bulan ini?');
    aliran.selesai(jawabanTabel());
    await main().findByText('Dealer Utara', { selector: 'td' });
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('jawaban membawa id percakapan: disimpan di sesi dan dipakai pertanyaan berikutnya', async () => {
    const { pengguna, catatan } = await siapkan({
      stream: [() => { const a = aliranSse(); a.selesai(jawabanTabel({ conversation_id: 55 })); return balasanSse(a); },
        () => { const a = aliranSse(); a.selesai(jawabanTabel({ conversation_id: 55, ringkasan: 'Jawaban kedua.' })); return balasanSse(a); }],
    });
    await tanya(pengguna, 'pertanyaan pertama');
    await main().findByText(/Total penjualan unit tahun 2025/);
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    expect(sessionStorage.getItem('dms.active-conversation.v1:7:TST_01')).toBe('{"kind":"saved","id":55}');
    await tanya(pengguna, 'pertanyaan kedua');
    await main().findByText('Jawaban kedua.');
    expect(catatan.stream[0].badan).toEqual({ branch_code: 'TST_01', question: 'pertanyaan pertama' });
    expect(catatan.stream[1].badan).toEqual({ branch_code: 'TST_01', question: 'pertanyaan kedua', conversation_id: 55 });
    expect(main().getByText('pertanyaan pertama')).toBeInTheDocument();
    expect(main().getByText('pertanyaan kedua')).toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 3, layanan: 3 });
  });

  it('Salin menyalin narasi jawaban ke clipboard', async () => {
    const { pengguna, catatan, aliran } = await siapkan();
    await tanya(pengguna, 'tanya');
    await waitFor(() => expect(catatan.stream).toHaveLength(1));
    aliran.selesai(jawabanTabel({ ringkasan: 'Penjualan terbesar ada di Dealer Utara.' }));
    await pengguna.click(await screen.findByRole('button', { name: 'Salin teks jawaban' }));
    expect(await navigator.clipboard.readText()).toBe('Penjualan terbesar ada di Dealer Utara.');
    expect(screen.getByRole('button', { name: 'Jawaban tersalin' })).toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('jawaban beberapa blok dirender sebagai blok berurutan', async () => {
    const { pengguna, catatan, aliran } = await siapkan();
    await tanya(pengguna, 'laporan gabungan');
    await waitFor(() => expect(catatan.stream).toHaveLength(1));
    aliran.selesai(jawabanDuaBlok());
    expect(await main().findByRole('region', { name: 'Penjualan Mobil' })).toBeInTheDocument();
    expect(main().getByRole('region', { name: 'Jasa Servis Bengkel' })).toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('jawaban percakapan (tanpa data) tampil sebagai teks dengan SQL audit yang bisa dibuka', async () => {
    const { pengguna, catatan, aliran } = await siapkan();
    await tanya(pengguna, 'apakah datanya benar?');
    await waitFor(() => expect(catatan.stream).toHaveLength(1));
    aliran.selesai(jawabanPercakapan());
    expect(await main().findByText('Hasil sebelumnya dihitung dari faktur penjualan yang valid.')).toBeInTheDocument();
    expect(main().queryByRole('table')).not.toBeInTheDocument();
    await pengguna.click(main().getByRole('button', { name: 'Periksa Logika Kueri SQL Audit' }));
    expect(main().getByText('SELECT COUNT(*) FROM faktur WHERE valid')).toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('klarifikasi: pertanyaan balik tampil dan memilih opsi mengirim jawabannya ke percakapan yang sama', async () => {
    const { pengguna, catatan } = await siapkan({
      stream: [streamLangsung(jawabanKlarifikasi()), streamLangsung(jawabanTabel({ conversation_id: 57 }))],
    });
    await tanya(pengguna, 'laporan');
    expect(await main().findByText('Periode mana yang Anda maksud?')).toBeInTheDocument();
    expect(main().getByText('Klarifikasi Parameter Diperlukan')).toBeInTheDocument();
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await pengguna.click(main().getByRole('button', { name: 'Servis bengkel' }));
    await main().findByText('Dealer Utara', { selector: 'td' });
    expect(catatan.stream[1].badan).toEqual({ branch_code: 'TST_01', question: 'Servis bengkel', conversation_id: 57 });
    await tungguSusulan(catatan, { percakapan: 3, layanan: 3 });
  });

  it('saran lanjutan muncul di bawah jawaban data berpertanyaan satu tahun dan mengirim dengan konteks sesi', async () => {
    const { pengguna, catatan } = await siapkan({
      stream: [streamLangsung(jawabanTabel({ conversation_id: 55 })),
        streamLangsung(jawabanTabel({ conversation_id: 55, ringkasan: 'Rincian per bulan.' }))],
    });
    await tanya(pengguna, 'total penjualan unit 2025');
    await main().findByText(/Total penjualan unit tahun 2025/);
    const saran = await main().findByLabelText('Pertanyaan lanjutan');
    expect(within(saran).getAllByRole('button').map((b) => b.textContent)).toEqual(['Bandingkan dengan tahun 2024', 'Rinci per bulan']);
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await pengguna.click(within(saran).getByRole('button', { name: 'Rinci per bulan' }));
    await main().findByText('Rincian per bulan.');
    expect(catatan.stream[1].badan).toEqual({ branch_code: 'TST_01', question: 'Rinci per bulan', conversation_id: 55 });
    // saran milik jawaban lama hilang: jawaban terakhir berpertanyaan tanpa tahun
    expect(main().queryByLabelText('Pertanyaan lanjutan')).not.toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 3, layanan: 3 });
  });

  it('tanpa saran bila jawaban kosong, parsial, atau pertanyaannya tanpa satu tahun tunggal', async () => {
    const { pengguna, catatan } = await siapkan({
      stream: [streamLangsung(jawabanTabel({ rows: [], row_count: 0 })), streamLangsung(jawabanTabel({ is_partial: true })),
        streamLangsung(jawabanTabel())],
    });
    await tanya(pengguna, 'total penjualan unit 2025');
    await main().findByText('Tidak ada data');
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    expect(main().queryByLabelText('Pertanyaan lanjutan')).not.toBeInTheDocument();
    await tanya(pengguna, 'total penjualan unit 2025 lagi');
    await main().findByText('Hasil Parsial');
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    expect(main().queryByLabelText('Pertanyaan lanjutan')).not.toBeInTheDocument();
    await tanya(pengguna, 'bandingkan penjualan 2024 dan 2025');
    await waitFor(() => expect(catatan.stream).toHaveLength(3));
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    expect(main().queryByLabelText('Pertanyaan lanjutan')).not.toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 4, layanan: 4 });
  });
});

describe('UserWorkspace: aliran bertahap (SSE)', () => {
  it('tahap muncul berurutan, tahap baru menggantikan yang lama, dan semuanya hilang saat jawaban final tiba', async () => {
    const { pengguna, catatan, aliran } = await siapkan();
    await tanyaDenganAliran(pengguna, catatan, aliran, 'berapa omzet?');

    aliran.kirim({ jenis: 'status', pesan: 'Memahami pertanyaan' });
    expect(await main().findByText('Memahami pertanyaan')).toBeInTheDocument();
    expect(main().queryByText(INDIKATOR_AWAL)).not.toBeInTheDocument();

    aliran.kirim({ jenis: 'status', pesan: 'Menjalankan query' });
    expect(await main().findByText('Menjalankan query')).toBeInTheDocument();
    expect(main().queryByText('Memahami pertanyaan')).not.toBeInTheDocument();

    aliran.kirim({ jenis: 'status', pesan: 'Menyiapkan jawaban' });
    expect(await main().findByText('Menyiapkan jawaban')).toBeInTheDocument();
    expect(main().queryByText('Menjalankan query')).not.toBeInTheDocument();
    expect(main().queryByRole('table')).not.toBeInTheDocument(); // belum ada jawaban sebelum event selesai

    aliran.selesai(jawabanTabel());
    await main().findByText('Dealer Utara', { selector: 'td' });
    expect(main().queryByText('Menyiapkan jawaban')).not.toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('nama mesin internal "Vanna" ditampilkan sebagai "AI"', async () => {
    const { pengguna, catatan, aliran } = await siapkan();
    await tanyaDenganAliran(pengguna, catatan, aliran, 'tanya');
    aliran.kirim({ jenis: 'status', pesan: 'Vanna sedang menyusun query' });
    expect(await main().findByText('AI sedang menyusun query')).toBeInTheDocument();
    aliran.selesai(jawabanTabel());
    await main().findByText('Dealer Utara', { selector: 'td' });
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('event yang terpotong di tengah antar-paket jaringan tetap terbaca utuh; komentar dan event tak dikenal diabaikan', async () => {
    const { pengguna, catatan, aliran } = await siapkan();
    await tanyaDenganAliran(pengguna, catatan, aliran, 'tanya');
    const mentah = `data: ${JSON.stringify({ jenis: 'status', pesan: 'Tahap terbelah' })}\n\n`;
    aliran.kirimMentah(': ping\n\n');
    aliran.kirimMentah(mentah.slice(0, 20));
    aliran.kirimMentah(mentah.slice(20));
    expect(await main().findByText('Tahap terbelah')).toBeInTheDocument();
    aliran.kirim({ jenis: 'tidak-dikenal', pesan: 'harus diabaikan' });
    aliran.kirim({ jenis: 'status' }); // tanpa pesan: tahap tidak berubah
    aliran.kirim({ jenis: 'status', pesan: 'Tahap berikut' });
    expect(await main().findByText('Tahap berikut')).toBeInTheDocument();
    expect(main().queryByText('harus diabaikan')).not.toBeInTheDocument();
    aliran.selesai(jawabanTabel());
    await main().findByText('Dealer Utara', { selector: 'td' });
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('jawaban final yang dikirim bersama tahap dalam satu paket tetap menampilkan jawaban', async () => {
    const { pengguna, catatan } = await siapkan({ stream: streamLangsung(jawabanTabel(), ['Memahami pertanyaan', 'Menjalankan query']) });
    await tanya(pengguna, 'tanya');
    expect(await main().findByText('Dealer Utara', { selector: 'td' })).toBeInTheDocument();
    expect(main().queryByText('Menjalankan query')).not.toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });
});

describe('UserWorkspace: galat', () => {
  it('galat di tengah stream: pesan tampil, tahap hilang, kolom aktif lagi; Coba Lagi mengirim ulang badan yang sama', async () => {
    const a1 = aliranSse();
    const { pengguna, catatan } = renderWorkspace({
      stream: [() => balasanSse(a1), streamLangsung(jawabanTabel({ ringkasan: 'Jawaban setelah galat.' }))],
    });
    await tungguCabangSiap(catatan);
    await tanyaDenganAliran(pengguna, catatan, a1, 'berapa omzet?');
    a1.kirim({ jenis: 'status', pesan: 'Menjalankan query' });
    await main().findByText('Menjalankan query');

    a1.galat({ status: 502, detail: 'bad gateway' });
    expect(await main().findByText('AI belum berhasil menyelesaikan permintaan. Silakan coba lagi.')).toBeInTheDocument();
    expect(main().getByText('Permintaan Belum Selesai')).toBeInTheDocument();
    expect(main().queryByText('Menjalankan query')).not.toBeInTheDocument();
    expect(main().getByText('berapa omzet?')).toBeInTheDocument();
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tungguSusulan(catatan, { percakapan: 1, layanan: 2 });

    await pengguna.click(main().getByRole('button', { name: 'Coba Lagi' }));
    expect(await main().findByText('Jawaban setelah galat.')).toBeInTheDocument();
    expect(catatan.stream).toHaveLength(2);
    expect(catatan.stream[1].badan).toEqual(catatan.stream[0].badan);
    await tungguSusulan(catatan, { percakapan: 2, layanan: 3 });
  });

  it.each([
    [500, 'kesalahan internal', 'Maaf, terjadi kesalahan saat memproses pertanyaan. Silakan coba lagi.'],
    [502, 'bad gateway', 'AI belum berhasil menyelesaikan permintaan. Silakan coba lagi.'],
    [503, 'Database tenant tidak tersedia', 'Database cabang sedang tidak tersedia. Coba lagi nanti.'],
    [503, 'Akses provider AI ditolak', 'Layanan AI menolak akses. Minta admin memeriksa izin akun API.'],
    [503, 'apa pun', 'AI belum dikonfigurasi. Hubungi admin.'],
    [504, 'lama', 'Pemrosesan melewati batas waktu; tahap yang mencapai batas belum tercatat.'],
    [429, 'Terlalu sering, coba lagi 1 menit.', 'Terlalu sering, coba lagi 1 menit.'],
    [403, 'Anda tidak punya akses ke cabang TST_01.', 'Anda tidak punya akses ke cabang TST_01.'],
  ])('event galat status %i (%s) menampilkan pesan yang ramah', async (status, detail, pesan) => {
    const { pengguna, catatan } = await siapkan({ stream: () => { const a = aliranSse(); a.kirim({ jenis: 'status', pesan: 'Memahami' }); a.galat({ status, detail }); return balasanSse(a); } });
    await tanya(pengguna, 'tanya');
    expect(await main().findByText(pesan)).toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 1, layanan: 2 });
  });

  it('galat dengan rincian kegagalan: judul sesuai kode, alasan aman, referensi audit, dan detail teknis yang bisa dibuka', async () => {
    const { pengguna, catatan } = await siapkan({
      stream: () => { const a = aliranSse(); a.galat({ status: 429, detail: 'kuota', failure: { code: 'token_quota_exhausted', safe_reason: 'Kuota token cabang ini sudah habis.', audit_id: 321, admin_detail: { gate: 'kuota_bulanan' } } }); return balasanSse(a); },
    });
    await tanya(pengguna, 'tanya');
    expect(await main().findByText('Kuota Token Cabang Habis')).toBeInTheDocument();
    expect(main().getByText('Kuota token cabang ini sudah habis.')).toBeInTheDocument();
    expect(main().getByText('Referensi pemeriksaan: #321')).toBeInTheDocument();
    expect(main().queryByText(/kuota_bulanan/)).not.toBeInTheDocument();
    await pengguna.click(main().getByRole('button', { name: 'Detail Teknis' }));
    expect(main().getByText(/"gate": "kuota_bulanan"/)).toBeInTheDocument();
    await pengguna.click(main().getByRole('button', { name: 'Sembunyikan Detail Teknis' }));
    expect(main().queryByText(/kuota_bulanan/)).not.toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 1, layanan: 2 });
  });

  it('galat verifier 422 menampilkan pesan awam; gate dan alasan mentah hanya di Detail Teknis', async () => {
    const { pengguna, catatan } = await siapkan({
      stream: () => { const a = aliranSse(); a.galat({ status: 422, detail: { message: 'Pertanyaan ini belum bisa dijawab dengan aman.', debug_detail: { gate: 'tabel_dilarang', reason: 'akses ditolak ke tabel gaji' } } }); return balasanSse(a); },
    });
    await tanya(pengguna, 'tanya');
    expect(await main().findByText('Pertanyaan ini belum bisa dijawab dengan aman.')).toBeInTheDocument();
    expect(main().queryByText(/tabel_dilarang/)).not.toBeInTheDocument();
    await pengguna.click(main().getByRole('button', { name: 'Detail Teknis' }));
    expect(main().getByText(/tabel_dilarang/)).toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 1, layanan: 2 });
  });

  it('kegagalan penyedia AI memberi judul khusus, memunculkan peringatan layanan seketika, dan peringatan bertahan sampai ada pemeriksaan sehat sesudah kirim berikutnya', async () => {
    const { pengguna, catatan } = await siapkan({
      // Pemeriksaan sesudah galat bisa saja belum melihat insiden yang baru dicatat (balasan sehat): itu bukan bukti pulih.
      layanan: { bermasalah: false },
      stream: [() => { const a = aliranSse(); a.galat({ status: 503, detail: 'x', failure: { code: 'provider_failure', safe_reason: 'Penyedia AI tidak merespons.' } }); return balasanSse(a); },
        streamLangsung(jawabanTabel({ conversation_id: 91, ringkasan: 'Jawaban sesudah penyedia pulih.' }))],
    });
    await tanya(pengguna, 'tanya');
    expect(await main().findByText('Layanan AI Bermasalah')).toBeInTheDocument();
    expect(await screen.findByText(/Layanan AI sedang bermasalah/)).toBeInTheDocument();
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    // Peringatan tetap ada: kegagalan nyata tidak dihapus oleh pemeriksaan yang menyusul kegagalan itu sendiri.
    await new Promise((r) => setTimeout(r, 300));
    expect(screen.getByText(/Layanan AI sedang bermasalah/)).toBeInTheDocument();
    // Pertanyaan berikutnya berhasil; pemeriksaan sesudahnya menyatakan sehat dan baru menghapus peringatan.
    await tanya(pengguna, 'tanya lagi');
    await main().findByText('Jawaban sesudah penyedia pulih.');
    await waitFor(() => expect(screen.queryByText(/Layanan AI sedang bermasalah/)).not.toBeInTheDocument());
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('galat yang membawa id percakapan: pertanyaan berikutnya melanjutkan percakapan itu', async () => {
    const { pengguna, catatan } = await siapkan({
      stream: [() => { const a = aliranSse(); a.galat({ status: 500, detail: 'x', conversation_id: 88 }); return balasanSse(a); },
        streamLangsung(jawabanTabel({ conversation_id: 88 }))],
    });
    await tanya(pengguna, 'pertanyaan gagal');
    await main().findByText('Permintaan Belum Selesai');
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
    expect(sessionStorage.getItem('dms.active-conversation.v1:7:TST_01')).toBe('{"kind":"saved","id":88}');
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tanya(pengguna, 'pertanyaan baru');
    await main().findByText('Dealer Utara', { selector: 'td' });
    expect(catatan.stream[1].badan).toEqual({ branch_code: 'TST_01', question: 'pertanyaan baru', conversation_id: 88 });
    await tungguSusulan(catatan, { percakapan: 3, layanan: 3 });
  });

  it('kegagalan HTTP pada permintaan stream (bukan 404/405/501) menjadi galat tanpa jalur cadangan', async () => {
    const { pengguna, catatan } = await siapkan({ stream: () => HttpResponse.json({ detail: 'Cabang belum siap.' }, { status: 409 }) });
    await tanya(pengguna, 'tanya');
    expect(await main().findByText('Cabang belum siap.')).toBeInTheDocument();
    expect(catatan.query).toHaveLength(0);
    await tungguSusulan(catatan, { percakapan: 1, layanan: 2 });
  });

  it('badan galat bukan JSON tetap menghasilkan pesan umum', async () => {
    const { pengguna, catatan } = await siapkan({ stream: () => new HttpResponse('boom', { status: 500 }) });
    await tanya(pengguna, 'tanya');
    expect(await main().findByText('Maaf, terjadi kesalahan saat memproses pertanyaan. Silakan coba lagi.')).toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 1, layanan: 2 });
  });

  it.each([404, 405, 501])('server tanpa endpoint stream (HTTP %i): jatuh ke jalur non-stream dengan badan yang sama', async (status) => {
    const { pengguna, catatan } = await siapkan({
      stream: () => HttpResponse.json({ detail: 'tidak ada' }, { status }),
      query: jawabanTabel({ ringkasan: 'Jawaban dari jalur cadangan.' }),
    });
    await tanya(pengguna, 'tanya cadangan');
    expect(await main().findByText('Jawaban dari jalur cadangan.')).toBeInTheDocument();
    expect(catatan.query).toHaveLength(1);
    expect(catatan.query[0].badan).toEqual({ branch_code: 'TST_01', question: 'tanya cadangan' });
    expect(catatan.query[0].csrf).toBe('csrf-uji');
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });

  it('jalur cadangan yang juga gagal menjadi galat yang tampil', async () => {
    const { pengguna, catatan } = await siapkan({
      stream: () => HttpResponse.json({ detail: 'tidak ada' }, { status: 404 }),
      query: () => HttpResponse.json({ detail: 'Cabang belum siap.' }, { status: 409 }),
    });
    await tanya(pengguna, 'tanya');
    expect(await main().findByText('Cabang belum siap.')).toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 1, layanan: 2 });
  });

  // Koneksi yang sempat tersambung lalu putus (atau datanya rusak) bukan "tidak dapat terhubung": jawabannya belum
  // selesai dan pengguna diajak mengirim ulang. Jalur cadangan tidak dipakai karena server mungkin sudah bekerja.
  const PESAN_PUTUS = 'Jawaban terputus sebelum selesai. Periksa koneksi, lalu kirim ulang pertanyaan Anda.';
  it.each([
    ['stream ditutup sebelum ada jawaban akhir', (a) => { a.kirim({ jenis: 'status', pesan: 'Memahami' }); a.tutup(); }],
    ['stream ditutup tanpa satu pun event', (a) => { a.tutup(); }],
    ['event berisi JSON rusak', (a) => { a.kirimMentah('data: {rusak\n\n'); a.tutup(); }],
  ])('%s: pesan terputus (bukan "tidak dapat terhubung") tampil dan jalur cadangan tidak dipakai', async (_nama, aksi) => {
    const { pengguna, catatan } = await siapkan({ stream: () => { const a = aliranSse(); aksi(a); return balasanSse(a); } });
    await tanya(pengguna, 'tanya');
    expect(await main().findByText(PESAN_PUTUS)).toBeInTheDocument();
    expect(main().queryByText(/Tidak dapat terhubung/)).not.toBeInTheDocument();
    expect(main().getByRole('button', { name: 'Coba Lagi' })).toBeInTheDocument();
    expect(catatan.query).toHaveLength(0);
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tungguSusulan(catatan, { percakapan: 1, layanan: 2 });
  });

  it('koneksi putus di tengah aliran setelah event pertama diterima: pesan terputus, bukan "tidak dapat terhubung"', async () => {
    const { pengguna, catatan, aliran } = await siapkan();
    await tanya(pengguna, 'tanya');
    await waitFor(() => expect(catatan.stream).toHaveLength(1));
    aliran.kirim({ jenis: 'status', pesan: 'Memahami pertanyaan' });
    await main().findByText('Memahami pertanyaan'); // galat di pembaca membuang event yang belum terbaca: tunggu event sampai
    aliran.putus();
    expect(await main().findByText(PESAN_PUTUS)).toBeInTheDocument();
    expect(main().queryByText(/Tidak dapat terhubung/)).not.toBeInTheDocument();
    expect(catatan.query).toHaveLength(0);
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tungguSusulan(catatan, { percakapan: 1, layanan: 2 });
  });

  it('jaringan terputus saat meminta stream: pesan koneksi tampil dan bisa mencoba lagi', async () => {
    const { pengguna, catatan } = await siapkan({ stream: [() => HttpResponse.error(), streamLangsung(jawabanTabel({ ringkasan: 'Berhasil sesudah jaringan pulih.' }))] });
    await tanya(pengguna, 'tanya');
    expect(await main().findByText('Tidak dapat terhubung ke server. Periksa koneksi lalu coba lagi.')).toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 1, layanan: 2 });
    await pengguna.click(main().getByRole('button', { name: 'Coba Lagi' }));
    expect(await main().findByText('Berhasil sesudah jaringan pulih.')).toBeInTheDocument();
    await tungguSusulan(catatan, { percakapan: 2, layanan: 3 });
  });
});

describe('UserWorkspace: menghentikan permintaan', () => {
  it('Berhenti menutup aliran, menandai jawaban dihentikan, dan "Tanya lagi" melanjutkan percakapan yang sudah dibuat server', async () => {
    const a1 = aliranSse();
    const { pengguna, catatan } = renderWorkspace({
      stream: [() => balasanSse(a1), streamLangsung(jawabanTabel({ conversation_id: 77, ringkasan: 'Jawaban sesudah dihentikan.' }))],
    });
    await tungguCabangSiap(catatan);
    await tanyaDenganAliran(pengguna, catatan, a1, 'berapa omzet?');
    a1.kirim({ jenis: 'percakapan', conversation_id: 77 });
    a1.kirim({ jenis: 'status', pesan: 'Menjalankan query' });
    await main().findByText('Menjalankan query');

    await pengguna.click(screen.getByRole('button', { name: 'Hentikan jawaban' }));
    expect(await main().findByText('Jawaban dihentikan sebelum selesai.')).toBeInTheDocument();
    expect(main().queryByText('Menjalankan query')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Hentikan jawaban' })).not.toBeInTheDocument();
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    expect(tombolKirim()).toBeDisabled(); // kolom kosong
    // daftar percakapan dimuat ulang dan percakapan berjalan menjadi percakapan aktif
    await waitFor(() => expect(catatan.percakapan.length).toBeGreaterThanOrEqual(2));
    expect(sessionStorage.getItem('dms.active-conversation.v1:7:TST_01')).toBe('{"kind":"saved","id":77}');
    await waitFor(() => expect(a1.keadaan.dibatalkan).toBe(true));

    // jawaban yang datang terlambat dari aliran lama tidak menggantikan penanda dihentikan
    a1.selesai(jawabanTabel());
    expect(main().queryByRole('table')).not.toBeInTheDocument();

    await pengguna.click(main().getByRole('button', { name: 'Tanya lagi' }));
    expect(await main().findByText('Jawaban sesudah dihentikan.')).toBeInTheDocument();
    expect(catatan.stream[1].badan).toEqual({ branch_code: 'TST_01', question: 'berapa omzet?', conversation_id: 77 });
    await tungguSusulan(catatan, { percakapan: 3, layanan: 2 });
  });

  it('Berhenti sebelum server mengirim id percakapan: "Tanya lagi" memulai percakapan baru', async () => {
    const a1 = aliranSse();
    const { pengguna, catatan } = renderWorkspace({ stream: [() => balasanSse(a1), streamLangsung(jawabanTabel({ ringkasan: 'Ulang dari awal.' }))] });
    await tungguCabangSiap(catatan);
    await tanyaDenganAliran(pengguna, catatan, a1, 'berapa omzet?');
    await pengguna.click(screen.getByRole('button', { name: 'Hentikan jawaban' }));
    await main().findByText('Jawaban dihentikan sebelum selesai.');
    await waitFor(() => expect(catatan.percakapan.length).toBeGreaterThanOrEqual(2));
    await pengguna.click(main().getByRole('button', { name: 'Tanya lagi' }));
    await main().findByText('Ulang dari awal.');
    expect(catatan.stream[1].badan).toEqual({ branch_code: 'TST_01', question: 'berapa omzet?' });
    await tungguSusulan(catatan, { percakapan: 3, layanan: 2 });
  });

  it('tombol Berhenti tidak ada ketika tidak ada permintaan berjalan, dan pemilih cabang terkunci selama berjalan', async () => {
    const a1 = aliranSse();
    const { pengguna, catatan } = renderWorkspace({ cabang: [{ code: 'TST_01', name: 'Cabang Satu' }, { code: 'TST_02', name: 'Cabang Dua' }], stream: () => balasanSse(a1) });
    await tungguCabangSiap(catatan);
    expect(screen.queryByRole('button', { name: 'Hentikan jawaban' })).not.toBeInTheDocument();
    const ganti = screen.getByRole('button', { name: /Ganti sumber data/ });
    expect(ganti).toBeEnabled();
    await tanyaDenganAliran(pengguna, catatan, a1, 'tanya');
    expect(screen.getByRole('button', { name: /Ganti sumber data/ })).toBeDisabled();
    a1.selesai(jawabanTabel());
    await main().findByText('Dealer Utara', { selector: 'td' });
    expect(screen.getByRole('button', { name: /Ganti sumber data/ })).toBeEnabled();
    await tungguSusulan(catatan, { percakapan: 2, layanan: 2 });
  });
});
