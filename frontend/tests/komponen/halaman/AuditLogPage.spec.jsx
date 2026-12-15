import { beforeAll, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { Route, Routes } from 'react-router-dom';
import { HttpResponse } from '../server.js';
import { renderDenganRouter } from '../bantu.jsx';
import { HalamanLog, Lokasi, baris, logAktivitas, pasangDialog, peladenAudit } from './bantuAudit.jsx';

vi.setConfig({ testTimeout: 20000 });
beforeAll(pasangDialog);

const tampilkan = (rute) => renderDenganRouter(
  <Routes>
    <Route path="/admin/audit-log" element={<HalamanLog />} />
    <Route path="/admin/audit-log/:jenis" element={<HalamanLog />} />
    <Route path="*" element={<><p>halaman lain</p><Lokasi /></>} />
  </Routes>,
  { rute },
);

const barisLlm = (i, ubah = {}) => ({
  id: `101:${i - 1}`, log_id: 101, indeks: i - 1, created_at: '2026-12-14T03:00:00Z', user_name: 'budi', branch_code: 'BR_01',
  provider_model: 'deepseek-v3', fase: 'initial', hasil: 'response', durasi_ms: 850, token: { prompt: 100, completion: 50, cached: 10 },
  trace: { index: i, phase: 'initial', outcome: 'response', provider_model: 'deepseek-v3', finish_reason: 'stop', tool_call_count: 1, output_tokens: 50 }, ...ubah,
});
const barisSql = (i, ubah = {}) => ({
  id: `101:${i - 1}`, log_id: 101, indeks: i - 1, created_at: '2026-12-14T03:00:00Z', user_name: 'budi', branch_code: 'BR_01',
  sql: `SELECT * FROM faktur WHERE n = ${i}`, hasil: 'lolos', gate: '', alasan: null, attempt: {}, ...ubah,
});
const barisAdmin = (i, ubah = {}) => ({
  id: 70 + i, created_at: '2026-12-14T03:00:00Z', user_name: 'admin', aksi: 'company-create', objek: 'QAE2E',
  branch_code: null, status: 'success', result_status: 'success', error_message: null, ...ubah,
});

// Tiga tab log turunan berbagi pola; konfigurasinya yang berbeda.
const TAB = [
  {
    nama: 'Panggilan LLM', slug: 'llm', kunci: 'llm', daftar: 'Daftar panggilan llm', satuan: 'panggilan', kosong: 'Tidak ada panggilan yang cocok',
    buat: barisLlm, awal: { period: '7_days' }, ketik: 'Cari log aktivitas', tombolFilter: 'Filter panggilan LLM',
    facet: { pilih: 'Pilih fase log', centang: 'Setelah penggunaan tool', param: 'fase', nilai: 'after_tool' },
    tampil: 'deepseek-v3', judulDetail: 'Log #101 · Panggilan ke-1', tutup: 'Tutup detail panggilan', galat: 'Log belum berhasil dimuat. Coba muat ulang.',
  },
  {
    nama: 'Query SQL', slug: 'sql', kunci: 'sql', daftar: 'Daftar query sql', satuan: 'query', kosong: 'Tidak ada query yang cocok',
    buat: barisSql, awal: { period: '7_days' }, tombolFilter: 'Filter query SQL',
    facet: { pilih: 'Pilih gerbang log', centang: 'Whitelist tabel/kolom', param: 'gerbang', nilai: 'whitelist' },
    tampil: 'SELECT * FROM faktur WHERE n = 1', judulDetail: 'Log #101 · Percobaan ke-1', tutup: 'Tutup detail query SQL',
  },
  {
    nama: 'Tindakan Admin', slug: 'admin', kunci: 'admin', daftar: 'Daftar tindakan admin', satuan: 'tindakan', kosong: 'Tidak ada tindakan yang cocok',
    buat: barisAdmin, awal: { period: 'all' }, tombolFilter: 'Filter tindakan admin',
    facet: { pilih: 'Pilih aksi log', centang: 'Buat perusahaan', param: 'aksi', nilai: 'company-create' },
    tampil: 'Buat perusahaan', judulDetail: 'Buat perusahaan', tutup: 'Tutup detail tindakan admin',
  },
];
const muatTab = (t, handler) => peladenAudit({ [t.kunci]: handler });
const halaman = (t, n, total = n) => () => HttpResponse.json({ data: baris(n, t.buat), total, page: 1 });
const pembuka = (t, i = 1) => screen.getAllByRole('button', { name: new RegExp(`^Buka ${t.satuan} `) })[i - 1];

describe('AuditLogPage: cangkang dan subnavigasi', () => {
  it('Aktivitas tampil secara bawaan, dan slug tak dikenal jatuh ke Aktivitas', async () => {
    peladenAudit({ aktivitas: () => HttpResponse.json({ data: [logAktivitas(1)], total: 1, page: 1 }) });
    tampilkan('/admin/audit-log/tidak-dikenal');
    expect(await screen.findByRole('region', { name: 'Daftar log' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Aktivitas' })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: 'Panggilan LLM' })).not.toHaveAttribute('aria-current');
  });

  it('empat tautan jenis log tampil dan memilih satu membuka tab-nya', async () => {
    peladenAudit({ aktivitas: () => HttpResponse.json({ data: [], total: 0, page: 1 }) });
    const { pengguna } = tampilkan('/admin/audit-log');
    const nav = await screen.findByRole('navigation', { name: 'Jenis log' });
    expect(within(nav).getAllByRole('link').map((a) => a.textContent)).toEqual(['Aktivitas', 'Panggilan LLM', 'Query SQL', 'Tindakan Admin']);
    await pengguna.click(within(nav).getByRole('link', { name: 'Query SQL' }));
    expect(await screen.findByRole('region', { name: 'Daftar query sql' })).toBeInTheDocument();
    expect(screen.getByTestId('lokasi')).toHaveTextContent('/admin/audit-log/sql');
    expect(within(nav).getByRole('link', { name: 'Query SQL' })).toHaveAttribute('aria-current', 'page');
  });

  it('pindah jenis hanya membawa cakupan bersama (periode, perusahaan, cabang), bukan filter lain', async () => {
    peladenAudit({ aktivitas: () => HttpResponse.json({ data: [], total: 0, page: 1 }) });
    tampilkan('/admin/audit-log?period=month&company_code=C1&branch_codes=BR_01&q=rahasia&category=data_query&sort_dir=asc');
    const nav = await screen.findByRole('navigation', { name: 'Jenis log' });
    expect(within(nav).getByRole('link', { name: 'Panggilan LLM' }))
      .toHaveAttribute('href', '/admin/audit-log/llm?period=month&branch_codes=BR_01&company_code=C1');
  });
});

describe.each(TAB)('Tab $nama', (t) => {
  const rute = `/admin/audit-log/${t.slug}`;

  it('menampilkan baris setelah data dimuat dengan parameter awal yang benar', async () => {
    const catat = muatTab(t, halaman(t, 3, 3));
    tampilkan(rute);
    expect((await screen.findAllByText(t.tampil, { exact: false })).length).toBeGreaterThan(0);
    expect(screen.getByRole('region', { name: t.daftar })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: t.nama })).toHaveAttribute('aria-current', 'page');
    expect(catat[t.kunci][0].get('period')).toBe(t.awal.period);
    expect(catat[t.kunci][0].get('per_page')).toBe('20');
    expect(screen.getByText('1–3 dari 3')).toBeInTheDocument();
  });

  it('menampilkan kerangka memuat selagi daftar diminta', async () => {
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    muatTab(t, async () => { await tahan; return halaman(t, 1)(); });
    tampilkan(rute);
    expect(await screen.findByText(`Memuat ${t.daftar.toLowerCase().replace('daftar ', 'daftar ')}…`)).toBeInTheDocument();
    lepas();
    expect((await screen.findAllByText(t.tampil, { exact: false })).length).toBeGreaterThan(0);
  });

  it('galat server (500) menampilkan pesan dan Coba lagi memuat ulang dengan berhasil', async () => {
    let gagal = true;
    const catat = muatTab(t, () => (gagal ? new HttpResponse(null, { status: 500 }) : halaman(t, 1)()));
    const { pengguna } = tampilkan(rute);
    const alarm = await screen.findByRole('alert');
    expect(alarm).toHaveTextContent('Log belum berhasil dimuat. Coba muat ulang.');
    const dimuat = catat[t.kunci].length;
    gagal = false;
    await pengguna.click(within(alarm).getByRole('button', { name: 'Coba lagi' }));
    expect((await screen.findAllByText(t.tampil, { exact: false })).length).toBeGreaterThan(0);
    expect(catat[t.kunci].length).toBeGreaterThan(dimuat);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('keadaan kosong', async () => {
    muatTab(t, () => HttpResponse.json({ data: [], total: 0, page: 1 }));
    tampilkan(rute);
    expect(await screen.findByRole('heading', { name: t.kosong })).toBeInTheDocument();
  });

  it('pencarian mengirim q; filter facet mengirim parameter facet; paginasi mengirim page', async () => {
    const catat = muatTab(t, (p) => HttpResponse.json({ data: baris(20, t.buat), total: 45, page: Number(p.get('page') || 1) }));
    const { pengguna } = tampilkan(rute);
    await screen.findAllByText(t.tampil, { exact: false });
    await pengguna.type(screen.getByLabelText('Cari log aktivitas'), 'abc');
    await pengguna.click(screen.getByRole('button', { name: 'Cari' }));
    await waitFor(() => expect(catat[t.kunci].at(-1).get('q')).toBe('abc'));

    await pengguna.click(screen.getByRole('button', { name: /^Filter$/ }));
    const dialog = await screen.findByRole('dialog', { name: t.tombolFilter });
    await pengguna.click(within(dialog).getByRole('button', { name: t.facet.pilih }));
    await pengguna.click(await within(dialog).findByRole('checkbox', { name: t.facet.centang }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan filter' }));
    await waitFor(() => expect(catat[t.kunci].at(-1).getAll(t.facet.param)).toEqual([t.facet.nilai]));
    expect(catat[t.kunci].at(-1).get('q')).toBe('abc');

    await pengguna.click(screen.getByRole('button', { name: 'Berikutnya' }));
    await waitFor(() => expect(catat[t.kunci].at(-1).get('page')).toBe('2'));
    expect(await screen.findByText('21–40 dari 45')).toBeInTheDocument();
  });

  it('periode memengaruhi parameter query', async () => {
    const catat = muatTab(t, halaman(t, 1));
    const { pengguna } = tampilkan(rute);
    await screen.findAllByText(t.tampil, { exact: false });
    await pengguna.click(screen.getByRole('button', { name: 'Bulan ini' }));
    await waitFor(() => expect(catat[t.kunci].at(-1).get('period')).toBe('month'));
  });

  it('klik baris membuka panel detail dari data baris (tanpa permintaan detail), dan tombol Tutup menutupnya', async () => {
    const catat = muatTab(t, halaman(t, 2));
    const { pengguna } = tampilkan(rute);
    await screen.findAllByText(t.tampil, { exact: false });
    await pengguna.click(pembuka(t, 1));
    const dialog = await screen.findByRole('dialog', { name: t.judulDetail });
    expect(dialog).toBeInTheDocument();
    expect(catat.detail).toHaveLength(0);
    await pengguna.click(within(dialog).getByRole('button', { name: t.tutup }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
  });

  it('peristiwa cancel (Escape) menutup panel detail', async () => {
    muatTab(t, halaman(t, 1));
    const { pengguna } = tampilkan(rute);
    await screen.findAllByText(t.tampil, { exact: false });
    await pengguna.click(pembuka(t, 1));
    const dialog = await screen.findByRole('dialog', { name: t.judulDetail });
    fireEvent(dialog, new Event('cancel', { cancelable: true }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
  });
});

describe('Tab Panggilan LLM dan Query SQL: filter log induk', () => {
  it('?log=101 menampilkan banner, mengirim log ke server, dan semua baris milik log induk', async () => {
    const catat = peladenAudit({ llm: () => HttpResponse.json({ data: baris(2, barisLlm), total: 2, page: 1 }) });
    tampilkan('/admin/audit-log/llm?log=101&sumber=semua&period=all');
    expect(await screen.findByText('Menampilkan panggilan untuk log #101. Sumber dan filter kategori diabaikan.')).toBeInTheDocument();
    await waitFor(() => expect(catat.llm.length).toBeGreaterThan(0));
    expect(catat.llm[0].get('log')).toBe('101');
    expect(catat.llm[0].get('sumber')).toBe('semua');
    expect(catat.llm[0].get('period')).toBe('all');
    const label = (await screen.findAllByRole('button', { name: /^Buka panggilan / })).map((b) => b.getAttribute('aria-label'));
    expect(label.length).toBeGreaterThan(0);
    for (const nama of label) expect(nama.startsWith('Buka panggilan 101:')).toBe(true);
  });

  it('Tampilkan semua panggilan menghapus filter log induk', async () => {
    const catat = peladenAudit({ llm: () => HttpResponse.json({ data: baris(1, barisLlm), total: 1, page: 1 }) });
    const { pengguna } = tampilkan('/admin/audit-log/llm?log=101&sumber=semua&period=all');
    await pengguna.click(await screen.findByRole('button', { name: 'Tampilkan semua panggilan' }));
    await waitFor(() => expect(catat.llm.at(-1).has('log')).toBe(false));
    expect(screen.queryByText(/Menampilkan panggilan untuk log/)).not.toBeInTheDocument();
  });

  it('banner log induk pada tab SQL menawarkan tautan ke Aktivitas dan ke panggilan LLM log itu', async () => {
    peladenAudit({ sql: () => HttpResponse.json({ data: baris(1, barisSql), total: 1, page: 1 }) });
    tampilkan('/admin/audit-log/sql?log=101&sumber=semua&period=all');
    expect(await screen.findByText('Menampilkan query SQL untuk log #101. Sumber dan filter kategori diabaikan.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Buka log di Aktivitas' })).toHaveAttribute('href', '/admin/audit-log?log_id=101&sumber=semua&period=all');
    expect(screen.getByRole('link', { name: 'Panggilan LLM log ini' })).toHaveAttribute('href', '/admin/audit-log/llm?log=101&sumber=semua&period=all');
  });
});

describe('Tautan antar-log', () => {
  it('Aktivitas -> Panggilan LLM membawa log induk, sumber=semua, dan period=all', async () => {
    const catat = peladenAudit({
      aktivitas: () => HttpResponse.json({ data: [logAktivitas(101)], total: 1, page: 1 }),
      llm: () => HttpResponse.json({ data: baris(2, barisLlm), total: 2, page: 1 }),
    });
    const { pengguna } = tampilkan('/admin/audit-log');
    await pengguna.click((await screen.findAllByRole('button', { name: 'Buka log 101' }))[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Log #101' });
    await pengguna.click(within(dialog).getByRole('link', { name: '2 panggilan LLM' }));
    expect(await screen.findByText('Menampilkan panggilan untuk log #101. Sumber dan filter kategori diabaikan.')).toBeInTheDocument();
    const url = new URL(screen.getByTestId('lokasi').textContent, 'http://x');
    expect(url.pathname).toBe('/admin/audit-log/llm');
    expect(url.searchParams.get('log')).toBe('101');
    expect(url.searchParams.get('period')).toBe('all');
    expect(url.searchParams.get('sumber')).toBe('semua');
    expect(catat.llm[0].get('log')).toBe('101');
    expect(screen.getByRole('link', { name: 'Panggilan LLM' })).toHaveAttribute('aria-current', 'page');
  });

  it('Aktivitas -> Query SQL membawa log induk', async () => {
    const catat = peladenAudit({
      aktivitas: () => HttpResponse.json({ data: [logAktivitas(101)], total: 1, page: 1 }),
      sql: () => HttpResponse.json({ data: baris(1, barisSql), total: 1, page: 1 }),
    });
    const { pengguna } = tampilkan('/admin/audit-log');
    await pengguna.click((await screen.findAllByRole('button', { name: 'Buka log 101' }))[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Log #101' });
    await pengguna.click(within(dialog).getByRole('link', { name: '1 percobaan SQL' }));
    expect(await screen.findByText('Menampilkan query SQL untuk log #101. Sumber dan filter kategori diabaikan.')).toBeInTheDocument();
    expect(catat.sql[0].get('log')).toBe('101');
  });

  it('Aktivitas -> Insiden menuju ?insiden=<id> di Error & Alert', async () => {
    peladenAudit({
      aktivitas: () => HttpResponse.json({ data: [logAktivitas(101)], total: 1, page: 1 }),
      detail: () => HttpResponse.json(logAktivitas(101, { insiden: { id: 8, status: 'open' } })),
    });
    const { pengguna } = tampilkan('/admin/audit-log');
    await pengguna.click((await screen.findAllByRole('button', { name: 'Buka log 101' }))[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Log #101' });
    await pengguna.click(await within(dialog).findByRole('link', { name: /Insiden #8/ }));
    expect(await screen.findByText('halaman lain')).toBeInTheDocument();
    expect(screen.getByTestId('lokasi')).toHaveTextContent('/admin/error-alert?insiden=8');
  });

  it('detail panggilan LLM -> Aktivitas membuka log induk lewat log_id', async () => {
    peladenAudit({
      llm: () => HttpResponse.json({ data: baris(1, barisLlm), total: 1, page: 1 }),
      aktivitas: () => HttpResponse.json({ data: [logAktivitas(101)], total: 1, page: 1 }),
    });
    const { pengguna } = tampilkan('/admin/audit-log/llm');
    await screen.findAllByText('deepseek-v3');
    await pengguna.click(screen.getAllByRole('button', { name: /^Buka panggilan / })[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Log #101 · Panggilan ke-1' });
    await pengguna.click(within(dialog).getByRole('link', { name: 'Buka log #101 di Aktivitas' }));
    expect(await screen.findByRole('dialog', { name: 'Log #101' })).toBeInTheDocument();
    expect(screen.getByTestId('lokasi')).toHaveTextContent('/admin/audit-log?log_id=101&sumber=semua&period=all');
  });
});

describe('Detail per jenis', () => {
  it('detail Query SQL yang ditolak gerbang memperlihatkan gerbang, alasan, dan SQL final yang berbeda', async () => {
    peladenAudit({ sql: () => HttpResponse.json({ data: [barisSql(1, { hasil: 'ditolak_gerbang', gate: 'whitelist', alasan: 'Tabel di luar whitelist.', final_sql: 'SELECT 2' })], total: 1, page: 1 }) });
    const { pengguna } = tampilkan('/admin/audit-log/sql');
    await screen.findAllByText('Ditolak gerbang');
    await pengguna.click(screen.getAllByRole('button', { name: /^Buka query / })[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Log #101 · Percobaan ke-1' });
    expect(within(dialog).getByText('Whitelist tabel/kolom (whitelist)')).toBeInTheDocument();
    expect(within(dialog).getByText('Tabel di luar whitelist.')).toBeInTheDocument();
    expect(within(dialog).getByText('SQL akhir (final_sql)')).toBeInTheDocument();
  });

  it('detail Tindakan Admin menampilkan aktor, objek, dan tautan ke tab asal serta ke Aktivitas', async () => {
    peladenAudit({ admin: () => HttpResponse.json({ data: [barisAdmin(1, { status: 'error', result_status: 'error', error_message: 'Kode sudah dipakai.' })], total: 1, page: 1 }) });
    const { pengguna } = tampilkan('/admin/audit-log/admin');
    await screen.findAllByText('Buat perusahaan');
    await pengguna.click(screen.getAllByRole('button', { name: /^Buka tindakan / })[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Buat perusahaan' });
    expect(within(dialog).getByText('company-create')).toBeInTheDocument();
    expect(within(dialog).getByText('QAE2E')).toBeInTheDocument();
    expect(within(dialog).getByText('Kode sudah dipakai.')).toBeInTheDocument();
    expect(within(dialog).getByRole('link', { name: 'Buka Perusahaan & Cabang' })).toHaveAttribute('href', '/admin/perusahaan-cabang');
    expect(within(dialog).getByRole('link', { name: 'Buka log #71 di Aktivitas' })).toHaveAttribute('href', '/admin/audit-log?log_id=71&sumber=semua&period=all');
  });

  it('detail Panggilan LLM menampilkan model, token, dan jejak asli', async () => {
    peladenAudit({ llm: () => HttpResponse.json({ data: [barisLlm(1)], total: 1, page: 1 }) });
    const { pengguna } = tampilkan('/admin/audit-log/llm');
    await screen.findAllByText('deepseek-v3');
    await pengguna.click(screen.getAllByRole('button', { name: /^Buka panggilan / })[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Log #101 · Panggilan ke-1' });
    expect(within(dialog).getByText('Token panggilan ini')).toBeInTheDocument();
    expect(within(dialog).getByText('stop')).toBeInTheDocument();
    expect(within(dialog).getByText('Jejak asli')).toBeInTheDocument();
  });
});
