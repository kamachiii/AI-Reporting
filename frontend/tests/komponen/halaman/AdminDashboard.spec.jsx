// Tes halaman Dashboard admin (AdminDashboard + dashboard/*). Halaman ini hanya membaca data, jadi "alur utama"
// di sini adalah mengubah cakupan (periode, rentang tanggal, perusahaan/cabang): tiap perubahan harus memuat ulang
// dengan parameter query yang tepat. Pemeriksaan permintaan memakai pencatat GET di bawah.
// recharts distub: ResponsiveContainer jsdom berukuran 0 sehingga grafik tidak menggambar apa pun.
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import AdminDashboard from '../../../src/components/Admin/AdminDashboard';
import { server, http, HttpResponse, API } from '../server.js';
import { renderAdmin, galat500 } from './bantuAdmin.jsx';

vi.setConfig({ testTimeout: 20000 });

vi.mock('recharts', () => {
  const Kosong = () => null;
  const Pembungkus = ({ children }) => <div data-testid="grafik">{children}</div>;
  return {
    ResponsiveContainer: Pembungkus, BarChart: Pembungkus, LineChart: Pembungkus,
    Bar: Kosong, Line: Kosong, XAxis: Kosong, YAxis: Kosong, CartesianGrid: Kosong, Tooltip: Kosong,
  };
});

const SISTEM = { role: 'admin', is_platform_admin: true, username: 'root' };
const ADMIN_PERUSAHAAN = { role: 'user', is_company_admin: true, companies: ['CO_01'], admin_branches: [], username: 'adm-co' };

const PILIHAN_CABANG = [
  { branch_code: 'BR_01', branch_name: 'Branch 01', company_code: 'CO_01', company_name: 'Company One', is_active: true },
  { branch_code: 'BR_02', branch_name: 'Branch 02', company_code: 'CO_01', company_name: 'Company One', is_active: true },
  { branch_code: 'BR_09', branch_name: 'Branch 09', company_code: 'CO_02', company_name: 'Company Dua', is_active: true },
];

// Isi dashboard realistis; `ubah` menimpa bagian tertentu.
function dataDasbor(ubah = {}) {
  const dasar = {
    activity: {
      total: 200, success: 180, partial: 6, error: 10, rejected: 4, other: 0, success_rate: 90,
      chat_total: 150, admin_actions: 50, chat_avg_latency_ms: 4200, chat_p95_latency_ms: 9100,
    },
    usage: {
      summary: {
        calls: 120, reported_tokens: 1500000, estimated_tokens: 0, input_tokens: 1000000, cached_input_tokens: 400000,
        fresh_input_tokens: 600000, output_tokens: 500000, cache_unknown_calls: 0, unknown_calls: 0,
        cache_fallback_calls: 0, legacy_calls: 0,
        costs: [{ currency: 'USD', estimated_cost: '12.5', unpriced_calls: 0, cache_priced_calls: 120, saved_cost: '1.2', extra_cache_cost: '0' }],
      },
      daily: [{ date: '2026-12-02', reported_tokens: 800000, estimated_tokens: 0 }, { date: '2026-12-01', reported_tokens: 700000, estimated_tokens: 0 }],
      daily_costs: [{ date: '2026-12-02', currency: 'USD', estimated_cost: '7', unpriced_calls: 0 }],
      history: { total_days: 45, offset: 0, has_more: true },
    },
    timeline: [
      { date: '2026-12-01T00:00:00+07:00', total: 90, success: 80, partial: 3, error: 5, rejected: 2, other: 0, reported_tokens: 700000, estimated_tokens: 0 },
      { date: '2026-12-02T00:00:00+07:00', total: 110, success: 100, partial: 3, error: 5, rejected: 2, other: 0, reported_tokens: 800000, estimated_tokens: 0 },
    ],
    cost_timeline: [
      { date: '2026-12-01T00:00:00+07:00', currency: 'USD', estimated_cost: '5.5', unpriced_calls: 0 },
      { date: '2026-12-02T00:00:00+07:00', currency: 'USD', estimated_cost: '7', unpriced_calls: 0 },
    ],
    scope: {
      grain: 'day', year_stride: 1, generated_at: '2026-12-02T10:00:00+07:00',
      start: '2026-11-30T17:00:00+00:00', end_exclusive: '2026-12-02T17:00:00+00:00',
    },
    reasons: [{ code: 'provider_failure', count: 8 }, { code: 'access_denied', count: 6 }, { code: 'partial_result', count: 6 }],
    quotas: [
      { branch_code: 'BR_01', branch_name: 'Branch 01', quota: 100000, used: 85000, percentage: 85, usd_quota: 0, usd_cost: 0 },
      { branch_code: 'BR_02', branch_name: 'Branch 02', quota: 100000, used: 20000, percentage: 20, usd_quota: 0, usd_cost: 0 },
    ],
    branch_breakdown: [
      { branch_code: 'BR_01', branch_name: 'Branch 01', company_name: 'Company One', total: 120, success_rate: 85, failed: 12, chat_avg_latency_ms: 5000, reported_tokens: 900000, usd_cost: '8', usd_unknown_calls: 0 },
      { branch_code: 'BR_02', branch_name: 'Branch 02', company_name: 'Company One', total: 80, success_rate: 97.5, failed: 2, chat_avg_latency_ms: 3000, reported_tokens: 600000, usd_cost: '4.5', usd_unknown_calls: 0 },
    ],
    branch_options: PILIHAN_CABANG,
    company_options: [{ code: 'CO_01', name: 'Company One' }, { code: 'CO_02', name: 'Company Dua' }],
  };
  return { ...dasar, ...ubah };
}

// Pencatat GET dashboard: tiap permintaan disimpan sebagai URLSearchParams.
function pasangDasbor(isi = () => dataDasbor()) {
  const permintaan = [];
  server.use(http.get(`${API}/admin/ai-metrics/dashboard`, ({ request }) => {
    const url = new URL(request.url);
    permintaan.push(url.searchParams);
    return HttpResponse.json(typeof isi === 'function' ? isi(url.searchParams) : isi);
  }));
  return permintaan;
}

const render = (props = {}, rute = '/admin/dashboard') => renderAdmin(<AdminDashboard user={SISTEM} {...props} />, { rute });
const tungguDialogTutup = async () => { await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument()); };
const tombolPeriode = (nama) => screen.getByRole('button', { name: nama });

describe('AdminDashboard: memuat dan keadaan halaman', () => {
  it('menampilkan ringkasan kesehatan, penyebab kegagalan, metrik pendukung, dan rincian cabang', async () => {
    pasangDasbor();
    render({ insidenTerbuka: 3, halamanTersedia: ['error-alert', 'kuota-ai', 'ai-config'] });

    expect(await screen.findByText('Operasi berhasil')).toBeInTheDocument();
    const kesehatan = screen.getByRole('region', { name: 'Operasi berhasil' });
    expect(within(kesehatan).getByText('90')).toBeInTheDocument();
    expect(within(kesehatan).getByText(/200 aktivitas tercatat: 150 chat dan 50 aksi admin/)).toBeInTheDocument();
    expect(within(kesehatan).getByText('Gangguan provider')).toBeInTheDocument();
    expect(within(kesehatan).getByText('Akses ditolak')).toBeInTheDocument();
    expect(within(kesehatan).getByText(/Laporan parsial, bukan kegagalan/)).toBeInTheDocument();

    const metrik = screen.getByRole('region', { name: 'Angka pendukung' });
    expect(within(metrik).getByText('Rata-rata chat sukses')).toBeInTheDocument();
    expect(within(metrik).getByText('Token provider')).toBeInTheDocument();
    expect(within(metrik).getByText('Estimasi biaya')).toBeInTheDocument();

    const rincian = screen.getByRole('region', { name: 'Rincian per cabang' });
    expect(within(rincian).getByText('Branch 01')).toBeInTheDocument();
    expect(within(rincian).getByText('2 dari 2 cabang')).toBeInTheDocument();
  });

  it('kondisi hari ini menampilkan jumlah insiden terbuka dan kuota harian cabang di atas ambang', async () => {
    pasangDasbor();
    render({ insidenTerbuka: 3, halamanTersedia: ['error-alert', 'kuota-ai'] });

    const hariIni = await screen.findByRole('region', { name: 'Hari ini' });
    expect(within(hariIni).getByText('3')).toBeInTheDocument();
    expect(within(hariIni).getByText('insiden belum ditangani')).toBeInTheDocument();
    expect(within(hariIni).getByRole('link', { name: 'Tangani insiden' })).toHaveAttribute('href', '/admin/error-alert');
    expect(within(hariIni).getByText(/1 cabang di atas 80%/)).toBeInTheDocument();
    expect(within(hariIni).getByText('85%')).toBeInTheDocument();
    expect(within(hariIni).getByRole('link', { name: 'Kelola kuota' })).toHaveAttribute('href', '/admin/kuota-ai');
  });

  it('tanpa insiden terbuka menyatakannya, dan tautan ke halaman yang tidak tersedia disembunyikan', async () => {
    pasangDasbor();
    render({ insidenTerbuka: 0, halamanTersedia: [] });

    expect(await screen.findByText('Tidak ada insiden terbuka')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Kelola kuota' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Lihat insiden' })).not.toBeInTheDocument();
  });

  it('menampilkan kerangka dan keadaan memuat pada filter sampai data tiba', async () => {
    let lepas;
    const gerbang = new Promise((selesai) => { lepas = selesai; });
    server.use(http.get(`${API}/admin/ai-metrics/dashboard`, async () => { await gerbang; return HttpResponse.json(dataDasbor()); }));
    render();

    expect(screen.getByText('Memuat dashboard…')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pilih perusahaan dan cabang' })).toBeDisabled();
    expect(screen.queryByText('Operasi berhasil')).not.toBeInTheDocument();

    lepas();
    expect(await screen.findByText('Operasi berhasil')).toBeInTheDocument();
    expect(screen.queryByText('Memuat dashboard…')).not.toBeInTheDocument();
  });

  it('galat server menampilkan pesan galat dan "Coba lagi" memuat ulang hingga berhasil', async () => {
    galat500('get', '/admin/ai-metrics/dashboard');
    const { pengguna } = render();

    const peringatan = await screen.findByRole('alert');
    expect(peringatan).toHaveTextContent('Dashboard belum berhasil dimuat');
    expect(screen.queryByText('Operasi berhasil')).not.toBeInTheDocument();

    pasangDasbor();
    await pengguna.click(within(peringatan).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('Operasi berhasil')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('balasan yang strukturnya tidak lengkap diperlakukan sebagai galat, bukan dirender setengah jalan', async () => {
    pasangDasbor(() => ({ activity: { total: 1 } }));
    render();
    expect(await screen.findByRole('alert')).toHaveTextContent('Dashboard belum berhasil dimuat');
  });

  it('keadaan kosong: tanpa aktivitas grafik diganti penjelasan dan penyebab kegagalan dinyatakan kosong', async () => {
    pasangDasbor(() => dataDasbor({
      activity: { total: 0, success: 0, partial: 0, error: 0, rejected: 0, other: 0, success_rate: null, chat_total: 0, admin_actions: 0, chat_avg_latency_ms: null, chat_p95_latency_ms: null },
      usage: { summary: { calls: 0, reported_tokens: 0, estimated_tokens: 0, input_tokens: 0, cached_input_tokens: 0, fresh_input_tokens: 0, output_tokens: 0, costs: [] }, daily: [], daily_costs: [], history: { total_days: 0, offset: 0, has_more: false } },
      timeline: [], cost_timeline: [], reasons: [], quotas: [], branch_breakdown: [],
    }));
    render();

    expect(await screen.findByText('Belum ada aktivitas dalam cakupan ini')).toBeInTheDocument();
    expect(screen.getByText('Tidak ada kegagalan tercatat dalam cakupan ini.')).toBeInTheDocument();
    expect(screen.getByText('Belum ada cabang dengan batas kuota harian.')).toBeInTheDocument();
    expect(screen.queryByTestId('grafik')).not.toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Rincian per cabang' })).not.toBeInTheDocument();
  });

  it('periode lalu yang terlalu sedikit tidak dibandingkan, dan periode yang cukup menampilkan perubahan', async () => {
    pasangDasbor(() => dataDasbor({
      comparison: {
        activity: { total: 5, success_rate: 50, chat_avg_latency_ms: 1000 },
        usage: { calls: 3, reported_tokens: 1000, usd_cost: 1 },
      },
    }));
    const { unmount } = render();
    expect((await screen.findAllByText(/Periode lalu hanya 5 aktivitas, terlalu sedikit untuk dibandingkan/)).length).toBeGreaterThan(0);
    unmount();

    pasangDasbor(() => dataDasbor({
      comparison: {
        activity: { total: 180, success_rate: 80, chat_avg_latency_ms: 6000 },
        usage: { calls: 100, reported_tokens: 1000000, usd_cost: 10 },
      },
    }));
    render();
    expect(await screen.findByText(/\+10 poin/)).toBeInTheDocument();
    expect(screen.queryByText(/terlalu sedikit untuk dibandingkan/)).not.toBeInTheDocument();
  });
});

describe('AdminDashboard: mengubah cakupan memuat ulang dengan parameter yang tepat', () => {
  it('permintaan awal memakai periode bulan ini; memilih periode lain mengirim period baru', async () => {
    const permintaan = pasangDasbor();
    const { pengguna } = render();
    await screen.findByText('Operasi berhasil');

    expect(permintaan).toHaveLength(1);
    expect(permintaan[0].get('period')).toBe('month');
    expect(permintaan[0].get('offset')).toBe('0');
    expect(tombolPeriode('Bulan ini')).toHaveAttribute('aria-pressed', 'true');

    await pengguna.click(tombolPeriode('Tahun ini'));
    await waitFor(() => expect(permintaan).toHaveLength(2));
    expect(permintaan[1].get('period')).toBe('year');
    expect(await screen.findByRole('button', { name: 'Tahun ini', pressed: true })).toBeInTheDocument();

    await pengguna.click(tombolPeriode('Semua'));
    await waitFor(() => expect(permintaan).toHaveLength(3));
    expect(permintaan[2].get('period')).toBe('all');
  });

  it('memilih periode yang sudah aktif tidak mengirim permintaan baru', async () => {
    const permintaan = pasangDasbor();
    const { pengguna } = render();
    await screen.findByText('Operasi berhasil');

    await pengguna.click(tombolPeriode('Bulan ini'));
    await new Promise((selesai) => setTimeout(selesai, 100));
    expect(permintaan).toHaveLength(1);
  });

  it('periode awal dibaca dari URL, dan tombol muat ulang mengulang permintaan yang sama', async () => {
    const permintaan = pasangDasbor();
    const { pengguna } = render({}, '/admin/dashboard?period=today');
    await screen.findByText('Operasi berhasil');
    expect(permintaan[0].get('period')).toBe('today');
    expect(tombolPeriode('Hari ini')).toHaveAttribute('aria-pressed', 'true');

    await pengguna.click(screen.getByRole('button', { name: 'Muat ulang dashboard' }));
    await waitFor(() => expect(permintaan).toHaveLength(2));
    expect(permintaan[1].get('period')).toBe('today');
    await screen.findByRole('button', { name: 'Muat ulang dashboard' });
  });

  it('rentang lain: tanggal diisi, diterapkan sebagai period=custom dengan date_from dan date_to', async () => {
    const permintaan = pasangDasbor();
    const { pengguna } = render();
    await screen.findByText('Operasi berhasil');

    await pengguna.click(screen.getByRole('button', { name: 'Rentang lain' }));
    const dialog = await screen.findByRole('dialog', { name: 'Rentang waktu' });
    fireEvent.input(within(dialog).getByLabelText('Tanggal mulai dashboard'), { target: { value: '2026-11-01' } });
    fireEvent.input(within(dialog).getByLabelText('Tanggal akhir dashboard'), { target: { value: '2026-11-30' } });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan rentang' }));

    await waitFor(() => expect(permintaan).toHaveLength(2));
    expect(permintaan[1].get('period')).toBe('custom');
    expect(permintaan[1].get('date_from')).toBe('2026-11-01');
    expect(permintaan[1].get('date_to')).toBe('2026-11-30');
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Rentang waktu' })).not.toBeInTheDocument());
  });

  it('rentang lain: tanggal akhir sebelum tanggal mulai ditolak dan tombol terapkan dimatikan', async () => {
    const permintaan = pasangDasbor();
    const { pengguna } = render();
    await screen.findByText('Operasi berhasil');

    await pengguna.click(screen.getByRole('button', { name: 'Rentang lain' }));
    const dialog = await screen.findByRole('dialog', { name: 'Rentang waktu' });
    fireEvent.input(within(dialog).getByLabelText('Tanggal mulai dashboard'), { target: { value: '2026-11-30' } });
    fireEvent.input(within(dialog).getByLabelText('Tanggal akhir dashboard'), { target: { value: '2026-11-01' } });

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Tanggal akhir harus sama atau setelah tanggal mulai.');
    expect(within(dialog).getByRole('button', { name: 'Terapkan rentang' })).toBeDisabled();
    expect(permintaan).toHaveLength(1);
  });

  it('rentang lain: X dan Batal menutup jendela tanpa permintaan baru', async () => {
    const permintaan = pasangDasbor();
    const { pengguna } = render();
    await screen.findByText('Operasi berhasil');

    await pengguna.click(screen.getByRole('button', { name: 'Rentang lain' }));
    let dialog = await screen.findByRole('dialog', { name: 'Rentang waktu' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup Rentang waktu' }));
    await tungguDialogTutup();

    await pengguna.click(screen.getByRole('button', { name: 'Rentang lain' }));
    dialog = await screen.findByRole('dialog', { name: 'Rentang waktu' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();
    expect(permintaan).toHaveLength(1);
  });

  it('memilih cabang: kartu dicentang lalu diterapkan sebagai branch_codes; pilihan perusahaan menyaring daftar', async () => {
    const permintaan = pasangDasbor();
    const { pengguna } = render();
    await screen.findByText('Operasi berhasil');

    await pengguna.click(screen.getByRole('button', { name: 'Pilih perusahaan dan cabang' }));
    const dialog = await screen.findByRole('dialog', { name: 'Pilih perusahaan & cabang' });
    expect(within(dialog).getByRole('button', { name: 'Terapkan pilihan' })).toBeEnabled();
    expect(within(dialog).getAllByRole('checkbox')).toHaveLength(3);

    await pengguna.click(within(dialog).getByRole('button', { name: 'Company One (2 cabang)' }));
    expect(within(dialog).getAllByRole('checkbox')).toHaveLength(2);
    expect(within(dialog).queryByRole('checkbox', { name: /Branch 09/ })).not.toBeInTheDocument();

    await pengguna.click(within(dialog).getByRole('checkbox', { name: 'Branch 02 (BR_02)' }));
    expect(within(dialog).getByRole('checkbox', { name: 'Branch 02 (BR_02)' })).toBeChecked();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan pilihan' }));

    await waitFor(() => expect(permintaan).toHaveLength(2));
    expect(permintaan[1].get('company_code')).toBe('CO_01');
    expect(permintaan[1].getAll('branch_codes')).toEqual(['BR_02']);
    expect(permintaan[1].get('period')).toBe('month');
  });

  it('memilih cabang secara khusus tidak bisa diterapkan tanpa satu pun cabang, dan Batal tidak mengirim permintaan', async () => {
    const permintaan = pasangDasbor();
    const { pengguna } = render();
    await screen.findByText('Operasi berhasil');

    await pengguna.click(screen.getByRole('button', { name: 'Pilih perusahaan dan cabang' }));
    const dialog = await screen.findByRole('dialog', { name: 'Pilih perusahaan & cabang' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Pilih sendiri' }));
    expect(within(dialog).getByRole('button', { name: 'Terapkan pilihan' })).toBeDisabled();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();
    expect(permintaan).toHaveLength(1);
  });

  it('tombol Buka Log membawa cakupan periode ke halaman Log dengan sumber=semua', async () => {
    pasangDasbor();
    render();
    const tautan = await screen.findByRole('link', { name: /Buka Log/ });
    const url = new URL(tautan.getAttribute('href'), 'http://x.test');
    expect(url.pathname).toBe('/admin/audit-log');
    expect(url.searchParams.get('sumber')).toBe('semua');
    expect(url.searchParams.get('date_from')).toBe('2026-12-01');
    expect(url.searchParams.get('date_to')).toBe('2026-12-02');
  });
});

describe('AdminDashboard: cakupan admin perusahaan', () => {
  it('admin dengan satu perusahaan langsung dibatasi ke perusahaannya dan tidak melihat biaya maupun tautan Log', async () => {
    const permintaan = pasangDasbor();
    render({ user: ADMIN_PERUSAHAAN });

    expect(await screen.findByText('Operasi berhasil')).toBeInTheDocument();
    await waitFor(() => expect(permintaan.at(-1).get('company_code')).toBe('CO_01'));
    expect(screen.queryByRole('link', { name: /Buka Log/ })).not.toBeInTheDocument();
    const metrik = screen.getByRole('region', { name: 'Angka pendukung' });
    expect(within(metrik).queryByText('Estimasi biaya')).not.toBeInTheDocument();
    expect(within(metrik).getByText('Token provider')).toBeInTheDocument();
    expect(screen.queryByText(/Batas USD memakai estimasi tarif manual/)).not.toBeInTheDocument();
  });

  it('admin sistem melihat estimasi biaya, kolom biaya per cabang, dan catatan batas USD', async () => {
    pasangDasbor();
    render();
    const metrik = await screen.findByRole('region', { name: 'Angka pendukung' });
    expect(within(metrik).getByText('Estimasi biaya')).toBeInTheDocument();
    expect(within(metrik).getByText('USD 12,50')).toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'Rincian per cabang' })).getByRole('columnheader', { name: 'Biaya (USD)' })).toBeInTheDocument();
    expect(screen.getByText(/Batas USD memakai estimasi tarif manual/)).toBeInTheDocument();
  });
});

describe('AdminDashboard: rincian cabang dan tabel per waktu', () => {
  it('rincian cabang bisa diurutkan dan hanya memuat 10 cabang sebelum "Tampilkan semua"', async () => {
    const banyak = Array.from({ length: 12 }, (_, i) => ({
      branch_code: `BR_${String(i + 1).padStart(2, '0')}`, branch_name: `Cabang ${i + 1}`, company_name: 'Company One',
      total: 100 - i, success_rate: 90, failed: i, chat_avg_latency_ms: 1000, reported_tokens: i === 5 ? 999999 : 1000 * (i + 1), usd_cost: '1', usd_unknown_calls: 0,
    }));
    pasangDasbor(() => dataDasbor({ branch_breakdown: banyak }));
    const { pengguna } = render();
    const rincian = await screen.findByRole('region', { name: 'Rincian per cabang' });

    expect(within(rincian).getByText('10 dari 12 cabang')).toBeInTheDocument();
    // Urutan awal: kegagalan terbanyak lebih dulu.
    expect(within(rincian).getAllByRole('rowheader')[0]).toHaveTextContent(/^Cabang 12BR_12/);
    await pengguna.selectOptions(within(rincian).getByRole('combobox', { name: /Urutkan/ }), 'total');
    expect(within(rincian).getAllByRole('rowheader')[0]).toHaveTextContent(/^Cabang 1BR_01/);
    await pengguna.selectOptions(within(rincian).getByRole('combobox', { name: /Urutkan/ }), 'reported_tokens');
    expect(within(rincian).getAllByRole('rowheader')[0]).toHaveTextContent(/^Cabang 6BR_06/);

    await pengguna.click(within(rincian).getByRole('button', { name: 'Tampilkan semua (12)' }));
    expect(within(rincian).getByText('12 dari 12 cabang')).toBeInTheDocument();
    expect(within(rincian).getAllByRole('rowheader')).toHaveLength(12);
    await pengguna.click(within(rincian).getByRole('button', { name: 'Tampilkan 10 teratas' }));
    expect(within(rincian).getAllByRole('rowheader')).toHaveLength(10);
  });

  it('tabel per waktu: per tanggal berhalaman memuat ulang dengan offset 30 dan kembali dengan tombol sebelumnya', async () => {
    const permintaan = pasangDasbor(() => dataDasbor({ scope: { ...dataDasbor().scope, grain: 'month' } }));
    const { pengguna } = render();
    await screen.findByText('Operasi berhasil');

    const tabel = screen.getByText(/Angka per bulan/).closest('details');
    await pengguna.click(within(tabel).getByText(/Angka per bulan/));
    await pengguna.click(within(tabel).getByRole('button', { name: 'Per tanggal' }));
    expect(within(tabel).getByText('1–2 dari 45 tanggal')).toBeInTheDocument();
    expect(within(tabel).getByRole('button', { name: 'Tanggal sebelumnya' })).toBeDisabled();

    await pengguna.click(within(tabel).getByRole('button', { name: 'Tanggal berikutnya' }));
    await waitFor(() => expect(permintaan.at(-1).get('offset')).toBe('30'));
  });
});
