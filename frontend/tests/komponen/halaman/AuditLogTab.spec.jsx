import { beforeAll, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { Route, Routes } from 'react-router-dom';
import AuditLogTab from '../../../src/components/Admin/AuditLogTab';
import { HttpResponse } from '../server.js';
import { renderDenganRouter } from '../bantu.jsx';
import { Lokasi, baris, logAktivitas, pasangDialog, peladenAudit } from './bantuAudit.jsx';

vi.setConfig({ testTimeout: 20000 });
beforeAll(pasangDialog);

const tampilkan = (rute = '/admin/audit-log') => renderDenganRouter(
  <Routes><Route path="/admin/audit-log" element={<><AuditLogTab /><Lokasi /></>} /></Routes>,
  { rute },
);
const halamanDua = (n) => HttpResponse.json({ data: baris(n, (i) => logAktivitas(i)), total: 42, page: 1 });
// Tabel (layar lebar) dan daftar kartu (layar sempit) sama-sama dirender di jsdom tanpa CSS.
const muncul = () => screen.findAllByText('Berapa penjualan bulan ini? (1)');
const pembuka = (id) => screen.getAllByRole('button', { name: `Buka log ${id}` })[0];

describe('AuditLogTab (Aktivitas)', () => {
  it('menampilkan baris log, status, dan ringkasan jumlah setelah data dimuat', async () => {
    peladenAudit({ aktivitas: () => halamanDua(20) });
    tampilkan();
    expect(await muncul()).not.toHaveLength(0);
    expect(screen.getAllByText('Sukses').length).toBeGreaterThan(0);
    expect(screen.getByText('1–20 dari 42')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Daftar log' })).toBeInTheDocument();
  });

  it('menampilkan kerangka memuat selagi daftar diminta', async () => {
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    peladenAudit({ aktivitas: async () => { await tahan; return halamanDua(2); } });
    tampilkan();
    expect(await screen.findByText('Memuat daftar log…')).toBeInTheDocument();
    lepas();
    expect(await muncul()).not.toHaveLength(0);
    expect(screen.queryByText('Memuat daftar log…')).not.toBeInTheDocument();
  });

  it('galat server (500) menampilkan pesan dan Coba lagi memuat ulang dengan berhasil', async () => {
    let gagal = true;
    const catat = peladenAudit({ aktivitas: () => (gagal ? new HttpResponse(null, { status: 500 }) : halamanDua(2)) });
    const { pengguna } = tampilkan();
    const alarm = await screen.findByRole('alert');
    expect(alarm).toHaveTextContent('Log belum berhasil dimuat. Coba muat ulang.');
    expect(screen.queryByText('Memuat daftar log…')).not.toBeInTheDocument();
    const dimuat = catat.aktivitas.length;
    gagal = false;
    await pengguna.click(within(alarm).getByRole('button', { name: 'Coba lagi' }));
    expect(await muncul()).not.toHaveLength(0);
    expect(catat.aktivitas.length).toBeGreaterThan(dimuat);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('keadaan kosong: tidak ada aktivitas yang cocok', async () => {
    peladenAudit({ aktivitas: () => HttpResponse.json({ data: [], total: 0, page: 1 }) });
    tampilkan();
    expect(await screen.findByRole('heading', { name: 'Tidak ada aktivitas yang cocok' })).toBeInTheDocument();
  });

  it('respons yang bentuknya tidak valid dianggap galat', async () => {
    peladenAudit({ aktivitas: () => HttpResponse.json({ data: 'salah' }) });
    tampilkan();
    expect(await screen.findByRole('alert')).toHaveTextContent('Log belum berhasil dimuat');
  });

  it('permintaan awal memakai periode bawaan "all", 20 per halaman, dan sumber pengguna', async () => {
    const catat = peladenAudit({ aktivitas: () => halamanDua(2) });
    tampilkan();
    await muncul();
    const awal = catat.aktivitas[0];
    expect(awal.get('period')).toBe('all');
    expect(awal.get('per_page')).toBe('20');
    expect(awal.has('sumber')).toBe(false);
  });

  it('pencarian mengirim q dan menaruhnya di URL; halaman kembali ke 1', async () => {
    const catat = peladenAudit({ aktivitas: () => halamanDua(2) });
    const { pengguna } = tampilkan('/admin/audit-log?page=3');
    await muncul();
    await pengguna.type(screen.getByLabelText('Cari log aktivitas'), 'penjualan');
    await pengguna.click(screen.getByRole('button', { name: 'Cari' }));
    await waitFor(() => expect(catat.aktivitas.at(-1).get('q')).toBe('penjualan'));
    expect(catat.aktivitas.at(-1).has('page')).toBe(false);
    expect(screen.getByTestId('lokasi')).toHaveTextContent('q=penjualan');
  });

  it('periode dan sumber memengaruhi parameter query', async () => {
    const catat = peladenAudit({ aktivitas: () => halamanDua(2) });
    const { pengguna } = tampilkan();
    await muncul();
    await pengguna.click(screen.getByRole('button', { name: '7 hari' }));
    await waitFor(() => expect(catat.aktivitas.at(-1).get('period')).toBe('7_days'));
    expect(screen.getByRole('button', { name: '7 hari' })).toHaveAttribute('aria-pressed', 'true');
    await pengguna.click(within(screen.getByRole('group', { name: 'Sumber log' })).getByRole('button', { name: 'Semua' }));
    await waitFor(() => expect(catat.aktivitas.at(-1).get('sumber')).toBe('semua'));
    expect(catat.aktivitas.at(-1).get('period')).toBe('7_days');
  });

  it('modal Filter: beberapa kategori dan status terkirim sebagai parameter berulang', async () => {
    const catat = peladenAudit({ aktivitas: () => halamanDua(2) });
    const { pengguna } = tampilkan();
    await muncul();
    await pengguna.click(screen.getByRole('button', { name: /^Filter$/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Filter aktivitas' });
    await pengguna.click(within(dialog).getByRole('checkbox', { name: 'Gagal' }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Pilih kategori log' }));
    await pengguna.click(await within(dialog).findByRole('checkbox', { name: 'Kueri data' }));
    await pengguna.click(within(dialog).getByRole('checkbox', { name: 'Gangguan provider' }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan filter' }));
    await waitFor(() => expect(catat.aktivitas.at(-1).getAll('category')).toEqual(['data_query', 'provider_error']));
    expect(catat.aktivitas.at(-1).getAll('result_status')).toEqual(['error']);
    // Penghitung filter pada tombol dan chip terpasang.
    expect(screen.getByRole('button', { name: /^Filter\s*3$/ })).toBeInTheDocument();
    expect(screen.getByText('Kategori: Kueri data')).toBeInTheDocument();
  });

  it('Batal pada modal Filter menutup tanpa mengubah parameter', async () => {
    const catat = peladenAudit({ aktivitas: () => halamanDua(2) });
    const { pengguna } = tampilkan();
    await muncul();
    const jumlah = catat.aktivitas.length;
    await pengguna.click(screen.getByRole('button', { name: /^Filter$/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Filter aktivitas' });
    await pengguna.click(within(dialog).getByRole('checkbox', { name: 'Gagal' }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    expect(catat.aktivitas.length).toBe(jumlah);
  });

  it('paginasi: Berikutnya meminta page=2 dan Sebelumnya kembali', async () => {
    const catat = peladenAudit({ aktivitas: (p) => HttpResponse.json({ data: baris(20, (i) => logAktivitas(i + (Number(p.get('page') || 1) - 1) * 20)), total: 42, page: Number(p.get('page') || 1) }) });
    const { pengguna } = tampilkan();
    await screen.findByText('1–20 dari 42');
    expect(screen.getByRole('button', { name: 'Sebelumnya' })).toBeDisabled();
    await pengguna.click(screen.getByRole('button', { name: 'Berikutnya' }));
    expect(await screen.findByText('21–40 dari 42')).toBeInTheDocument();
    expect(catat.aktivitas.at(-1).get('page')).toBe('2');
    await pengguna.click(screen.getByRole('button', { name: 'Sebelumnya' }));
    expect(await screen.findByText('1–20 dari 42')).toBeInTheDocument();
    expect(catat.aktivitas.at(-1).has('page')).toBe(false);
  });

  it('urutan: klik kolom Durasi dan pilihan Urutan log mengirim sort_by dan sort_dir', async () => {
    const catat = peladenAudit({ aktivitas: () => halamanDua(2) });
    const { pengguna } = tampilkan();
    await muncul();
    await pengguna.click(screen.getByRole('button', { name: /^Durasi/ }));
    await waitFor(() => expect(catat.aktivitas.at(-1).get('sort_by')).toBe('execution_time_ms'));
    expect(catat.aktivitas.at(-1).get('sort_dir')).toBe('asc');
    await pengguna.selectOptions(screen.getByRole('combobox', { name: 'Urutan log' }), 'created_at:asc');
    await waitFor(() => expect(catat.aktivitas.at(-1).has('sort_by')).toBe(false));
    expect(catat.aktivitas.at(-1).get('sort_dir')).toBe('asc');
  });

  it('tombol muat ulang meminta daftar dan pilihan filter sekali lagi', async () => {
    const catat = peladenAudit({ aktivitas: () => halamanDua(2) });
    const { pengguna } = tampilkan();
    await muncul();
    const [daftar, opsi] = [catat.aktivitas.length, catat.opsi.length];
    await pengguna.click(screen.getByRole('button', { name: 'Muat ulang log' }));
    await waitFor(() => expect(catat.aktivitas.length).toBeGreaterThan(daftar));
    expect(catat.opsi.length).toBeGreaterThan(opsi);
  });

  it('pilihan filter gagal dimuat: pesan terpisah dan daftar tetap tampil', async () => {
    peladenAudit({ aktivitas: () => halamanDua(2), opsi: () => new HttpResponse(null, { status: 500 }) });
    tampilkan();
    expect(await muncul()).not.toHaveLength(0);
    expect(await screen.findByText(/Pilihan filter belum berhasil dimuat/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pilih perusahaan dan cabang log' })).toBeDisabled();
  });

  describe('panel detail', () => {
    it('membuka detail log, memuat dari endpoint detail, menaruh log_id di URL, dan menutup lewat tombol Tutup', async () => {
      const catat = peladenAudit({ aktivitas: () => halamanDua(3) });
      const { pengguna } = tampilkan();
      await muncul();
      await pengguna.click(pembuka(2));
      const dialog = await screen.findByRole('dialog', { name: 'Log #2' });
      expect(screen.getByTestId('lokasi')).toHaveTextContent('log_id=2');
      expect(await within(dialog).findByText('Berapa penjualan bulan ini? (2)', { selector: 'p' })).toBeInTheDocument();
      expect(within(dialog).getByText('deepseek-v3')).toBeInTheDocument();
      await waitFor(() => expect(catat.detail).toContain('2'));
      await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup detail log' }));
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
      expect(screen.getByTestId('lokasi')).not.toHaveTextContent('log_id');
    });

    it('tab SQL menampilkan SQL yang dihasilkan dan tab Pemakaian bukti token', async () => {
      peladenAudit({ aktivitas: () => halamanDua(1) });
      const { pengguna } = tampilkan();
      await muncul();
      await pengguna.click(pembuka(1));
      const dialog = await screen.findByRole('dialog', { name: 'Log #1' });
      await pengguna.click(within(dialog).getByRole('tab', { name: 'SQL' }));
      expect(await within(dialog).findByText('SQL yang dihasilkan')).toBeInTheDocument();
      expect(within(dialog).getByText('SELECT 1')).toBeInTheDocument();
      await pengguna.click(within(dialog).getByRole('tab', { name: 'Pemakaian' }));
      expect(await within(dialog).findByText('Pemakaian permintaan')).toBeInTheDocument();
    });

    it('tombol log berikutnya/sebelumnya berpindah antar baris pada halaman', async () => {
      peladenAudit({ aktivitas: () => halamanDua(3) });
      const { pengguna } = tampilkan();
      await muncul();
      await pengguna.click(pembuka(1));
      const dialog = await screen.findByRole('dialog', { name: 'Log #1' });
      expect(within(dialog).getByRole('button', { name: 'Log sebelumnya' })).toBeDisabled();
      await pengguna.click(within(dialog).getByRole('button', { name: 'Log berikutnya' }));
      expect(await screen.findByRole('dialog', { name: 'Log #2' })).toBeInTheDocument();
      expect(screen.getByTestId('lokasi')).toHaveTextContent('log_id=2');
    });

    it('detail yang tidak ada (404) menampilkan pesan dan Coba lagi', async () => {
      peladenAudit({ aktivitas: () => halamanDua(2), detail: () => new HttpResponse(null, { status: 404 }) });
      tampilkan('/admin/audit-log?log_id=999');
      const dialog = await screen.findByRole('dialog', { name: 'Log #999' });
      expect(await within(dialog).findByText('Log tidak ditemukan.')).toBeInTheDocument();
      expect(within(dialog).getByRole('button', { name: 'Coba lagi' })).toBeInTheDocument();
    });

    it('galat 500 pada detail menampilkan pesan umum', async () => {
      peladenAudit({ aktivitas: () => halamanDua(2), detail: () => new HttpResponse(null, { status: 500 }) });
      tampilkan('/admin/audit-log?log_id=999');
      const dialog = await screen.findByRole('dialog', { name: 'Log #999' });
      expect(await within(dialog).findByText('Detail belum berhasil dimuat. Coba lagi.')).toBeInTheDocument();
    });

    it('tautan log terkait: jumlah panggilan LLM dan percobaan SQL dari metadata, tautan insiden dari endpoint detail', async () => {
      peladenAudit({
        aktivitas: () => halamanDua(1),
        detail: (id) => HttpResponse.json(logAktivitas(Number(id), { insiden: { id: 8, status: 'open' } })),
      });
      const { pengguna } = tampilkan();
      await muncul();
      await pengguna.click(pembuka(1));
      const dialog = await screen.findByRole('dialog', { name: 'Log #1' });
      const llm = within(dialog).getByRole('link', { name: '2 panggilan LLM' });
      expect(llm).toHaveAttribute('href', '/admin/audit-log/llm?log=1&sumber=semua&period=all');
      expect(within(dialog).getByRole('link', { name: '1 percobaan SQL' })).toHaveAttribute('href', '/admin/audit-log/sql?log=1&sumber=semua&period=all');
      expect(await within(dialog).findByRole('link', { name: 'Insiden #8 · Belum ditangani' })).toHaveAttribute('href', '/admin/error-alert?insiden=8');
    });

    it('Escape (peristiwa cancel pada dialog) menutup panel', async () => {
      peladenAudit({ aktivitas: () => halamanDua(1) });
      const { pengguna } = tampilkan();
      await muncul();
      await pengguna.click(pembuka(1));
      const dialog = await screen.findByRole('dialog', { name: 'Log #1' });
      fireEvent(dialog, new Event('cancel', { cancelable: true }));
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    });
  });
});
