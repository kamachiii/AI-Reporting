import { beforeAll, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import AIQuotasPage from '../../../src/components/Admin/AIQuotasPage';
import { API, HttpResponse, http, rekam, server } from '../server.js';
import { renderDenganRouter } from '../bantu.jsx';

// Grafik recharts tidak berguna di jsdom (tanpa ukuran layout); cukup wadah kosong.
vi.mock('recharts', () => {
  const Wadah = ({ children }) => <div data-testid="grafik">{children}</div>;
  const Kosong = () => null;
  return {
    ResponsiveContainer: Wadah, BarChart: Wadah, LineChart: Wadah,
    Bar: Kosong, Line: Kosong, CartesianGrid: Kosong, Tooltip: Kosong, XAxis: Kosong, YAxis: Kosong,
  };
});

// jsdom belum punya showModal/close pada <dialog>; dialog konfirmasi reset memakainya.
beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function showModal() { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close ??= function close() { this.removeAttribute('open'); this.dispatchEvent(new Event('close')); };
  // Di jsdom dua metode di atas tidak ada, jadi selalu pasang versi yang konsisten.
  HTMLDialogElement.prototype.showModal = function showModal() { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function close() { this.removeAttribute('open'); this.dispatchEvent(new Event('close')); };
});

const cabang = (kode, nama, perusahaan, ubah = {}) => ({
  branch_code: kode, branch_name: nama, company_name: perusahaan, is_active: true, subscription_state: 'active',
  daily_token_quota: 100000, tokens_used: 50000, tokens_remaining: 50000,
  daily_cost_quota_usd: '10.00000000', cycle_cost_usd: '2.50000000', cycle_cost_remaining_usd: '7.50000000',
  monthly_cost_quota_usd: '100.00000000', monthly_cost_usd: '20.00000000', monthly_cost_remaining_usd: '80.00000000',
  quota_period: 'daily', quota_reset_time: '00:00', quota_timezone: 'Asia/Jakarta',
  quota_window_start: '2026-12-15T00:00:00+07:00', quota_window_end: '2026-12-16T00:00:00+07:00',
  quota_manual_reset_at: null, subscription_starts_at: null, subscription_ends_at: null,
  subscription_grace_days: 3, subscription_suspended: false,
  cycle_unknown_cost_calls: 0, monthly_unknown_cost_calls: 0, ...ubah,
});
const DUA_CABANG = [cabang('BR_01', 'Cabang Jakarta', 'PT Maju'), cabang('BR_02', 'Cabang Bandung', 'PT Sentosa')];

function muatKuota(tenants = DUA_CABANG) {
  server.use(http.get(`${API}/admin/ai-quotas`, () => HttpResponse.json({ tenants })));
}

// Label berisi teks bantuan di dalamnya, jadi cocokkan dari awal teks saja.
const isian = nama => screen.getByLabelText(new RegExp(`^${nama.replace(/[()]/g, '\\$&')}`));

async function kelola(pengguna, nama = 'Cabang Jakarta') {
  await pengguna.click(await screen.findByRole('button', { name: `Kelola kuota ${nama}` }));
  await screen.findByRole('heading', { name: nama });
}

vi.setConfig({ testTimeout: 20000 });

describe('AIQuotasPage', () => {
  it('menampilkan ringkasan kuota semua cabang setelah data dimuat', async () => {
    muatKuota();
    renderDenganRouter(<AIQuotasPage />);
    expect(await screen.findByRole('tab', { name: 'Kuota saat ini' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('button', { name: 'Kelola kuota Cabang Jakarta' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Kelola kuota Cabang Bandung' })).toBeInTheDocument();
  });

  it('menampilkan kerangka memuat selagi daftar kuota diminta', async () => {
    let lepas;
    const tahan = new Promise(r => { lepas = r; });
    server.use(http.get(`${API}/admin/ai-quotas`, async () => { await tahan; return HttpResponse.json({ tenants: DUA_CABANG }); }));
    renderDenganRouter(<AIQuotasPage />);
    expect(await screen.findByText('Memuat data kuota…')).toBeInTheDocument();
    lepas();
    expect(await screen.findByRole('tab', { name: 'Kuota saat ini' })).toBeInTheDocument();
    expect(screen.queryByText('Memuat data kuota…')).not.toBeInTheDocument();
  });

  it('galat server (500) menampilkan pesan dan Coba lagi memuat ulang dengan berhasil', async () => {
    let gagal = true;
    let jumlah = 0;
    server.use(http.get(`${API}/admin/ai-quotas`, () => {
      jumlah += 1;
      return gagal ? new HttpResponse(null, { status: 500 }) : HttpResponse.json({ tenants: DUA_CABANG });
    }));
    const { pengguna } = renderDenganRouter(<AIQuotasPage />);
    const alarm = await screen.findByRole('alert');
    expect(alarm).toHaveTextContent('Data kuota belum dapat dimuat');
    expect(alarm).toHaveTextContent('Daftar cabang gagal dimuat. Periksa koneksi, lalu coba lagi.');
    gagal = false;
    await pengguna.click(within(alarm).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByRole('button', { name: 'Kelola kuota Cabang Jakarta' })).toBeInTheDocument();
    expect(jumlah).toBe(2);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('memakai pesan detail dari server bila ada', async () => {
    server.use(http.get(`${API}/admin/ai-quotas`, () => HttpResponse.json({ detail: 'Akses ditolak untuk akun ini.' }, { status: 403 })));
    renderDenganRouter(<AIQuotasPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Akses ditolak untuk akun ini.');
  });

  it('respons tanpa daftar cabang dianggap galat kontrak, bukan kosong', async () => {
    server.use(http.get(`${API}/admin/ai-quotas`, () => HttpResponse.json({ salah: true })));
    renderDenganRouter(<AIQuotasPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Data kuota belum dapat dimuat');
    expect(screen.queryByText('Belum ada cabang')).not.toBeInTheDocument();
  });

  it('keadaan kosong: belum ada cabang', async () => {
    muatKuota([]);
    renderDenganRouter(<AIQuotasPage />);
    expect(await screen.findByRole('heading', { name: 'Belum ada cabang' })).toBeInTheDocument();
    expect(screen.getByText('Cabang yang dapat diatur akan muncul di sini.')).toBeInTheDocument();
  });

  it('Kelola membuka detail cabang dan Semua cabang kembali ke ringkasan', async () => {
    muatKuota([cabang('BR_01', 'Cabang Jakarta', 'PT Maju', { tokens_used: 96000, tokens_remaining: 4000 })]);
    const { pengguna } = renderDenganRouter(<AIQuotasPage />);
    await kelola(pengguna);
    expect(screen.getByText('PT Maju · BR_01')).toBeInTheDocument();
    expect(screen.getByText('AI: Aktif')).toBeInTheDocument();
    expect(screen.getByText('Pemetaan: Aktif')).toBeInTheDocument();
    const token = screen.getByRole('progressbar', { name: 'Token pada periode ini terpakai' });
    expect(token).toHaveAttribute('aria-valuenow', '96');
    expect(screen.getByText(/Hampir habis \(96%\)/)).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: 'Semua cabang' }));
    expect(await screen.findByRole('tab', { name: 'Kuota saat ini' })).toBeInTheDocument();
  });

  it('status langganan berakhir memperlihatkan peringatan blokir', async () => {
    muatKuota([cabang('BR_01', 'Cabang Jakarta', 'PT Maju', { subscription_state: 'expired' })]);
    const { pengguna } = renderDenganRouter(<AIQuotasPage />);
    await kelola(pengguna);
    expect(screen.getByText('AI: Berakhir')).toBeInTheDocument();
    expect(screen.getByText(/Permintaan AI baru diblokir/)).toBeInTheDocument();
  });

  it('alur simpan kuota: mengirim PATCH berisi enam kolom kuota persis, lalu memuat ulang', async () => {
    let muat = 0;
    server.use(http.get(`${API}/admin/ai-quotas`, () => { muat += 1; return HttpResponse.json({ tenants: DUA_CABANG }); }));
    const patch = rekam('patch', '/admin/ai-quotas/BR_01', { ok: true });
    const { pengguna } = renderDenganRouter(<AIQuotasPage />);
    await kelola(pengguna);
    await pengguna.click(screen.getByRole('tab', { name: 'Kuota & reset' }));
    const token = isian('Batas token per periode');
    expect(token).toHaveValue(100000);
    expect(isian('Batas biaya per periode (USD)')).toHaveValue(10); // "10.00000000" tampil sebagai 10
    await pengguna.clear(token);
    await pengguna.type(token, '250000');
    await pengguna.clear(isian('Batas biaya bulanan (USD)'));
    await pengguna.click(screen.getByRole('button', { name: 'Simpan kuota' }));
    expect(await screen.findByText('Kuota dan jadwal reset untuk Cabang Jakarta berhasil disimpan.')).toBeInTheDocument();
    expect(patch).toHaveLength(1);
    expect(patch[0].csrf).toBe('csrf-uji');
    expect(patch[0].badan).toEqual({
      daily_token_quota: 250000,
      daily_cost_quota_usd: '10',
      monthly_cost_quota_usd: null,
      quota_period: 'daily',
      quota_reset_time: '00:00',
      quota_timezone: 'Asia/Jakarta',
    });
    await waitFor(() => expect(muat).toBeGreaterThan(1));
  });

  it('periode kuota dipilih lewat pemilih data dan ikut terkirim', async () => {
    muatKuota();
    const patch = rekam('patch', '/admin/ai-quotas/BR_01', {});
    const { pengguna } = renderDenganRouter(<AIQuotasPage />);
    await kelola(pengguna);
    await pengguna.click(screen.getByRole('tab', { name: 'Kuota & reset' }));
    await pengguna.click(screen.getByRole('button', { name: /^Periode kuota:/ }));
    await pengguna.click(await screen.findByRole('option', { name: /Mingguan/ }));
    await pengguna.click(screen.getByRole('button', { name: 'Simpan kuota' }));
    await waitFor(() => expect(patch).toHaveLength(1));
    expect(patch[0].badan.quota_period).toBe('weekly');
  });

  it('zona waktu tidak valid ditolak di sisi klien tanpa permintaan ke server', async () => {
    muatKuota();
    const patch = rekam('patch', '/admin/ai-quotas/BR_01', {});
    const { pengguna } = renderDenganRouter(<AIQuotasPage />);
    await kelola(pengguna);
    await pengguna.click(screen.getByRole('tab', { name: 'Kuota & reset' }));
    const zona = isian('Zona waktu reset');
    await pengguna.clear(zona);
    await pengguna.type(zona, 'Bukan/Zona');
    await pengguna.click(screen.getByRole('button', { name: 'Simpan kuota' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Masukkan zona waktu IANA yang valid, misalnya Asia/Jakarta.');
    expect(patch).toHaveLength(0);
  });

  it('galat server saat menyimpan menampilkan detail dan tidak mengklaim berhasil', async () => {
    muatKuota();
    server.use(http.patch(`${API}/admin/ai-quotas/BR_01`, () => HttpResponse.json({ detail: 'Kuota melebihi batas paket.' }, { status: 422 })));
    const { pengguna } = renderDenganRouter(<AIQuotasPage />);
    await kelola(pengguna);
    await pengguna.click(screen.getByRole('tab', { name: 'Kuota & reset' }));
    await pengguna.click(screen.getByRole('button', { name: 'Simpan kuota' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Kuota melebihi batas paket.');
    expect(screen.queryByText(/berhasil disimpan/)).not.toBeInTheDocument();
  });

  it('alur simpan langganan: tanggal berakhir, masa tenggang, dan penangguhan terkirim persis', async () => {
    muatKuota();
    const patch = rekam('patch', '/admin/ai-quotas/BR_01', {});
    const { pengguna } = renderDenganRouter(<AIQuotasPage />);
    await kelola(pengguna);
    await pengguna.click(screen.getByRole('tab', { name: 'Langganan AI' }));
    await pengguna.type(isian('Berakhir pada'), '15/01/2027 10:30');
    const tenggang = isian('Masa tenggang (hari)');
    await pengguna.clear(tenggang);
    await pengguna.type(tenggang, '5');
    await pengguna.click(screen.getByRole('checkbox', { name: /Tangguhkan langganan AI/ }));
    await pengguna.click(screen.getByRole('button', { name: 'Simpan langganan' }));
    expect(await screen.findByText('Masa langganan AI untuk Cabang Jakarta berhasil disimpan.')).toBeInTheDocument();
    expect(patch).toHaveLength(1);
    expect(patch[0].badan).toEqual({
      subscription_starts_at: null,
      subscription_ends_at: new Date(2027, 0, 15, 10, 30).toISOString(),
      subscription_grace_days: 5,
      subscription_suspended: true,
    });
  });

  it('format tanggal salah ditolak dengan pesan dan tanpa permintaan', async () => {
    muatKuota();
    const patch = rekam('patch', '/admin/ai-quotas/BR_01', {});
    const { pengguna } = renderDenganRouter(<AIQuotasPage />);
    await kelola(pengguna);
    await pengguna.click(screen.getByRole('tab', { name: 'Langganan AI' }));
    await pengguna.type(isian('Mulai pada'), '2027-01-15');
    await pengguna.click(screen.getByRole('button', { name: 'Simpan langganan' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Tanggal mulai harus menggunakan format DD/MM/YYYY HH:mm.');
    expect(patch).toHaveLength(0);
  });

  describe('reset jendela kuota', () => {
    it('Batal menutup dialog tanpa mengirim permintaan', async () => {
      muatKuota();
      const reset = rekam('post', '/admin/ai-quotas/BR_01/reset', {});
      const { pengguna } = renderDenganRouter(<AIQuotasPage />);
      await kelola(pengguna);
      await pengguna.click(screen.getByRole('button', { name: 'Mulai jendela baru' }));
      const dialog = await screen.findByRole('dialog', { name: 'Mulai jendela kuota baru?' });
      await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 2000 });
      expect(reset).toHaveLength(0);
    });

    it('konfirmasi mengirim POST reset dan menampilkan pesan sukses', async () => {
      muatKuota();
      const reset = rekam('post', '/admin/ai-quotas/BR_01/reset', {});
      const { pengguna } = renderDenganRouter(<AIQuotasPage />);
      await kelola(pengguna);
      await pengguna.click(screen.getByRole('button', { name: 'Mulai jendela baru' }));
      const dialog = await screen.findByRole('dialog', { name: 'Mulai jendela kuota baru?' });
      await pengguna.click(within(dialog).getByRole('button', { name: 'Mulai jendela baru' }));
      expect(await screen.findByText('Jendela pemakaian baru dimulai. Riwayat pemakaian tetap tersimpan.')).toBeInTheDocument();
      expect(reset).toHaveLength(1);
      expect(reset[0].csrf).toBe('csrf-uji');
    });

    it('galat server menampilkan pesan di dalam dialog dan dialog tetap terbuka', async () => {
      muatKuota();
      server.use(http.post(`${API}/admin/ai-quotas/BR_01/reset`, () => new HttpResponse(null, { status: 500 })));
      const { pengguna } = renderDenganRouter(<AIQuotasPage />);
      await kelola(pengguna);
      await pengguna.click(screen.getByRole('button', { name: 'Mulai jendela baru' }));
      const dialog = await screen.findByRole('dialog', { name: 'Mulai jendela kuota baru?' });
      await pengguna.click(within(dialog).getByRole('button', { name: 'Mulai jendela baru' }));
      expect(await within(dialog).findByRole('alert')).toHaveTextContent('Jendela kuota tidak berhasil direset. Riwayat tidak diubah.');
    });
  });

  it('filter perusahaan mempersempit cabang dan Atur ulang filter mengembalikannya', async () => {
    muatKuota();
    const { pengguna } = renderDenganRouter(<AIQuotasPage />);
    await screen.findByRole('button', { name: 'Kelola kuota Cabang Bandung' });
    await pengguna.click(screen.getByRole('button', { name: /^Perusahaan:/ }));
    const dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('checkbox', { name: /PT Sentosa/ }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Kelola kuota Cabang Jakarta' })).not.toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Kelola kuota Cabang Bandung' })).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: 'Atur ulang filter' }));
    expect(await screen.findByRole('button', { name: 'Kelola kuota Cabang Jakarta' })).toBeInTheDocument();
  });

  it('tab Riwayat pemakaian meminta dashboard dengan cabang dalam cakupan', async () => {
    muatKuota();
    const permintaan = [];
    server.use(http.get(`${API}/admin/ai-metrics/dashboard`, ({ request }) => {
      permintaan.push(new URL(request.url).searchParams);
      return HttpResponse.json({ usage: { summary: { costs: [] } }, timeline: [], cost_timeline: [], scope: {} });
    }));
    const { pengguna } = renderDenganRouter(<AIQuotasPage />);
    await pengguna.click(await screen.findByRole('tab', { name: 'Riwayat pemakaian' }));
    expect(await screen.findByRole('region', { name: 'Riwayat pemakaian' })).toBeInTheDocument();
    await waitFor(() => expect(permintaan.length).toBeGreaterThan(0));
    expect(permintaan[0].get('period')).toBe('month');
  });
});
