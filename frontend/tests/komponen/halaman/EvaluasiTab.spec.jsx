import { describe, expect, it, vi } from 'vitest';
import { configure, screen, waitFor, within } from '@testing-library/react';
import { Route, Routes, useLocation } from 'react-router-dom';
import EvaluasiTab from '../../../src/components/Admin/EvaluasiTab';
import { API, HttpResponse, http, rekam, server } from '../server.js';
import { renderDenganRouter } from '../bantu.jsx';

vi.setConfig({ testTimeout: 20000 });
// Mesin uji sering dipakai bersamaan oleh banyak proses; tunggu asinkron default 1 dtk terlalu ketat.
configure({ asyncUtilTimeout: 5000 });

const CABANG = [
  { branch_code: 'BR_01', db_name_label: 'db_jakarta', db_engine: 'postgres', is_active: true },
  { branch_code: 'BR_02', db_name_label: 'db_bandung', db_engine: 'postgres', is_active: true },
  { branch_code: 'BR_09', db_name_label: 'db_mati', db_engine: 'postgres', is_active: false },
];
const KASUS = [
  { id: 1, pertanyaan: 'Berapa omzet penjualan 2025?', jenis_harapan: 'data', sql_harapan: 'SELECT 1', aktif: true, catatan: 'dari audit 15434', giliran_awal: [], updated_at: '2026-12-01T00:00:00Z' },
  { id: 2, pertanyaan: 'Berapa gaji direktur?', jenis_harapan: 'penolakan', sql_harapan: null, aktif: false, catatan: null, giliran_awal: [], updated_at: '2026-12-01T00:00:00Z' },
];
const RUN = {
  id: 10, created_at: '2026-12-10T03:00:00Z', status: 'selesai', kesehatan: 'sah', total: 2, lulus: 1,
  penguji: 'tester01', dijalankan_oleh: 'admin', pelanggaran_verifier: 0,
};
const DETAIL = [
  { id: 1, pertanyaan: 'Berapa omzet penjualan 2025?', status: 'persis', alasan: '', durasi_s: 3, llm_calls: 2, llm_tokens: 500 },
  { id: 2, pertanyaan: 'Berapa gaji direktur?', status: 'gagal', alasan: 'Jawaban parsial atau beberapa laporan', durasi_s: 4, llm_calls: 3, llm_tokens: 700 },
];
const PENGGUNA = [
  { id: 7, username: 'tester01', role: 'user', is_active: true, branches: ['BR_01'], company_roles: [] },
  { id: 8, username: 'tester02', role: 'user', is_active: true, branches: ['BR_01'], company_roles: [] },
];

// Satu peladen untuk seluruh endpoint evaluasi; tiap bagian bisa diganti per tes. Mengembalikan catatan permintaan baca.
function peladen({ tenants, runs = [RUN], kasus = KASUS, pengguna = PENGGUNA, rincian } = {}) {
  const catat = { runs: [], kasus: [], rincian: [] };
  server.use(
    http.get(`${API}/admin/tenants`, () => (typeof tenants === 'function' ? tenants() : HttpResponse.json(tenants ?? CABANG))),
    http.get(`${API}/admin/tenants/:kode/eval-runs`, ({ params, request }) => {
      catat.runs.push({ kode: params.kode, limit: new URL(request.url).searchParams.get('limit') });
      return typeof runs === 'function' ? runs(params.kode) : HttpResponse.json(runs);
    }),
    http.get(`${API}/admin/tenants/:kode/eval-cases`, ({ params }) => {
      catat.kasus.push(params.kode);
      return typeof kasus === 'function' ? kasus(params.kode) : HttpResponse.json(kasus);
    }),
    http.get(`${API}/admin/tenants/:kode/eval-runs/:id`, ({ params }) => {
      catat.rincian.push(Number(params.id));
      if (rincian) return rincian(Number(params.id), params.kode);
      return HttpResponse.json({ ...RUN, id: Number(params.id), detail: DETAIL });
    }),
    http.get(`${API}/admin/users`, () => (typeof pengguna === 'function' ? pengguna() : HttpResponse.json(pengguna))),
  );
  return catat;
}

function Lokasi() {
  const l = useLocation();
  return <p data-testid="lokasi">{l.pathname}{l.search}</p>;
}
function tampilkan(rute = '/admin/evaluasi', props = {}) {
  return renderDenganRouter(
    <Routes><Route path="/admin/evaluasi" element={<><EvaluasiTab {...props} /><Lokasi /></>} /></Routes>,
    { rute },
  );
}
const bukaTab = (pengguna, nama) => pengguna.click(screen.getByRole('tab', { name: new RegExp(`^${nama}`) }));
const tungguMuat = () => screen.findByRole('tab', { name: /^Pertanyaan uji/ });

describe('EvaluasiTab: memuat dan keadaan', () => {
  it('menampilkan cabang aktif pertama, KPI, tab bersama hitungannya, dan ringkasan run sah', async () => {
    const catat = peladen();
    tampilkan();
    await screen.findByRole('tab', { name: /Riwayat run\s*1/ });
    expect(screen.getByRole('button', { name: 'Cabang: BR_01' })).toBeInTheDocument();
    const kpi = screen.getByRole('region', { name: 'Ringkasan mutu' });
    expect(within(kpi).getByText('Akurasi run sah terakhir')).toBeInTheDocument();
    expect(within(kpi).getByText(/1\/2 lulus · Run #10/)).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /Pertanyaan uji\s*1\/2/ })).toBeInTheDocument();
    expect(await screen.findByText('Tren akurasi')).toBeInTheDocument();
    // Cabang nonaktif tidak ditawarkan; muat awal memakai batas 20 run.
    expect(catat.runs[0]).toEqual({ kode: 'BR_01', limit: '20' });
    expect(screen.getByRole('button', { name: 'Jalankan evaluasi' })).toBeEnabled();
  });

  it('menampilkan kerangka selagi daftar cabang lalu data evaluasi dimuat', async () => {
    let lepasCabang, lepasRun;
    const tahanCabang = new Promise((r) => { lepasCabang = r; });
    const tahanRun = new Promise((r) => { lepasRun = r; });
    peladen({
      tenants: async () => { await tahanCabang; return HttpResponse.json(CABANG); },
      runs: async () => { await tahanRun; return HttpResponse.json([RUN]); },
    });
    tampilkan();
    expect(await screen.findByText('Memuat daftar cabang…')).toBeInTheDocument();
    lepasCabang();
    expect(await screen.findByText('Memuat data evaluasi…')).toBeInTheDocument();
    lepasRun();
    expect(await screen.findByText('Tren akurasi')).toBeInTheDocument();
    expect(screen.queryByText('Memuat data evaluasi…')).not.toBeInTheDocument();
  });

  it('galat server (500) pada data menampilkan pesan dan Coba lagi memuat ulang dengan berhasil', async () => {
    let gagal = true;
    const catat = peladen({ runs: () => (gagal ? new HttpResponse(null, { status: 500 }) : HttpResponse.json([RUN])) });
    const { pengguna } = tampilkan();
    const alarm = await screen.findByRole('alert');
    expect(alarm).toHaveTextContent('Data evaluasi belum berhasil dimuat');
    const dimuat = catat.runs.length;
    gagal = false;
    await pengguna.click(within(alarm).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('Tren akurasi')).toBeInTheDocument();
    expect(catat.runs.length).toBeGreaterThan(dimuat);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('memakai detail galat dari server bila ada', async () => {
    peladen({ runs: () => HttpResponse.json({ detail: 'Database cabang tidak dapat dihubungi.' }, { status: 503 }) });
    tampilkan();
    expect(await screen.findByRole('alert')).toHaveTextContent('Database cabang tidak dapat dihubungi.');
  });

  it('galat daftar cabang menampilkan pesan dengan tombol Coba lagi (muat ulang halaman penuh)', async () => {
    peladen({ tenants: () => new HttpResponse(null, { status: 500 }) });
    tampilkan();
    const alarm = await screen.findByRole('alert');
    expect(alarm).toHaveTextContent('Daftar cabang belum berhasil dimuat');
    // Tombol memanggil window.location.reload() yang tidak bisa dijalankan di jsdom; cukup pastikan tersedia.
    expect(within(alarm).getByRole('button', { name: 'Coba lagi' })).toBeEnabled();
  });

  it('keadaan kosong: tanpa cabang aktif', async () => {
    peladen({ tenants: [{ branch_code: 'BR_09', is_active: false }] });
    tampilkan();
    expect(await screen.findByText('Belum ada cabang aktif dengan database tenant.')).toBeInTheDocument();
  });

  it('keadaan kosong: cabang tanpa run dan tanpa pertanyaan uji', async () => {
    peladen({ runs: [], kasus: [] });
    const { pengguna } = tampilkan();
    expect(await screen.findByText('Belum ada run evaluasi')).toBeInTheDocument();
    expect(screen.getByText('Belum ada run yang dapat dibaca sebagai akurasi.')).toBeInTheDocument();
    // Tombol di header dan di panel kosong sama-sama terkunci: tidak ada kasus aktif untuk dijalankan.
    for (const tombol of screen.getAllByRole('button', { name: 'Jalankan evaluasi' })) expect(tombol).toBeDisabled();
    await bukaTab(pengguna, 'Pertanyaan uji');
    expect(await screen.findByText('Belum ada pertanyaan uji')).toBeInTheDocument();
    await bukaTab(pengguna, 'Riwayat run');
    expect(await screen.findByText('Tidak ada run yang cocok dengan saringan ini.')).toBeInTheDocument();
  });

  it('parameter ?cabang= memilih cabang awal dan ?tab= memilih tab', async () => {
    const catat = peladen();
    tampilkan('/admin/evaluasi?cabang=BR_02&tab=kasus');
    expect(await screen.findAllByText('Berapa omzet penjualan 2025?')).not.toHaveLength(0);
    expect(catat.runs[0].kode).toBe('BR_02');
    expect(screen.getByRole('tab', { name: /^Pertanyaan uji/ })).toHaveAttribute('aria-selected', 'true');
  });
});

describe('EvaluasiTab: cabang, riwayat, dan rincian run', () => {
  it('ganti cabang lewat pemilih memuat data cabang itu dan menaruhnya di URL', async () => {
    const catat = peladen();
    const { pengguna } = tampilkan();
    await tungguMuat();
    await pengguna.click(screen.getByRole('button', { name: 'Cabang: BR_01' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).queryByRole('option', { name: /BR_09/ })).not.toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('option', { name: /BR_02/ }));
    await waitFor(() => expect(catat.runs.at(-1).kode).toBe('BR_02'));
    expect(screen.getByRole('button', { name: 'Cabang: BR_02' })).toBeInTheDocument();
    expect(screen.getByTestId('lokasi')).toHaveTextContent('cabang=BR_02');
  });

  it('Riwayat run: saringan, rincian run (kasus gagal dikelompokkan) dan tombol Tutup', async () => {
    const runs = [
      { ...RUN, id: 11, kesehatan: 'tidak_sah' },
      RUN,
    ];
    const catat = peladen({ runs });
    const { pengguna } = tampilkan();
    await tungguMuat();
    await bukaTab(pengguna, 'Riwayat run');
    expect(await screen.findAllByRole('button', { name: 'Buka rincian run 10' })).not.toHaveLength(0);
    await pengguna.click(screen.getByRole('button', { name: /^Bermasalah/ }));
    expect(screen.queryByRole('button', { name: 'Buka rincian run 10' })).not.toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Buka rincian run 11' })).not.toHaveLength(0);
    await pengguna.click(screen.getByRole('button', { name: /^Semua/ }));
    await pengguna.click(screen.getAllByRole('button', { name: 'Buka rincian run 10' })[0]);
    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText('Jawaban parsial atau terpecah')).toBeInTheDocument();
    expect(within(dialog).getByRole('heading', { name: /Kasus yang tidak lulus/ })).toHaveTextContent('(1)');
    expect(within(dialog).getByText(/penguji tester01/)).toBeInTheDocument();
    expect(catat.rincian).toContain(10);
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup rincian run' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
  });

  it('galat memuat rincian run menampilkan pesan di dalam modal', async () => {
    peladen({ rincian: (id) => (id === 10 ? HttpResponse.json({ ...RUN, detail: DETAIL }) : new HttpResponse(null, { status: 500 })) });
    const { pengguna } = tampilkan('/admin/evaluasi?tab=riwayat');
    await pengguna.click((await screen.findAllByRole('button', { name: 'Buka rincian run 10' }))[0]);
    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText('Jawaban parsial atau terpecah')).toBeInTheDocument();
  });

  it('Muat lebih banyak menaikkan batas run dari 20 ke 40', async () => {
    const duapuluh = Array.from({ length: 20 }, (_, i) => ({ ...RUN, id: 100 - i }));
    const catat = peladen({ runs: duapuluh });
    const { pengguna } = tampilkan('/admin/evaluasi?tab=riwayat');
    await pengguna.click(await screen.findByRole('button', { name: 'Muat lebih banyak' }));
    await waitFor(() => expect(catat.runs.at(-1).limit).toBe('40'));
  });
});

describe('EvaluasiTab: pertanyaan uji', () => {
  const tabKasus = '/admin/evaluasi?tab=kasus';

  it('menampilkan daftar, mencari, dan menyaring menurut jenis dan status', async () => {
    peladen();
    const { pengguna } = tampilkan(tabKasus);
    expect(await screen.findAllByText('Berapa omzet penjualan 2025?')).not.toHaveLength(0);
    expect(screen.getAllByText('Berapa gaji direktur?')).not.toHaveLength(0);
    await pengguna.type(screen.getByRole('searchbox'), 'gaji');
    expect(screen.queryByText('Berapa omzet penjualan 2025?')).not.toBeInTheDocument();
    await pengguna.clear(screen.getByRole('searchbox'));
    await pengguna.selectOptions(screen.getByLabelText('Saring menurut status'), 'nonaktif');
    expect(screen.queryByText('Berapa omzet penjualan 2025?')).not.toBeInTheDocument();
    expect(screen.getAllByText('Berapa gaji direktur?')).not.toHaveLength(0);
    await pengguna.type(screen.getByRole('searchbox'), 'tidak-ada');
    expect(screen.getByText('Tidak ada pertanyaan yang cocok dengan pencarian atau saringan.')).toBeInTheDocument();
  });

  it('sakelar menonaktifkan kasus: PUT hanya { aktif: false } lalu pesan dan muat ulang', async () => {
    const catat = peladen();
    const put = rekam('put', '/admin/tenants/BR_01/eval-cases/1', {});
    const { pengguna } = tampilkan(tabKasus);
    await pengguna.click((await screen.findAllByRole('switch', { name: 'Nonaktifkan kasus 1' }))[0]);
    await waitFor(() => expect(put).toHaveLength(1));
    expect(put[0].badan).toEqual({ aktif: false });
    expect(put[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Kasus #1 dinonaktifkan. Run berikutnya tidak memuatnya.')).toBeInTheDocument();
    await waitFor(() => expect(catat.kasus.length).toBeGreaterThan(1));
  });

  it('galat server saat mengubah status menampilkan pesan galat', async () => {
    peladen();
    server.use(http.put(`${API}/admin/tenants/BR_01/eval-cases/2`, () => HttpResponse.json({ detail: 'Kasus terkunci.' }, { status: 409 })));
    const { pengguna } = tampilkan(tabKasus);
    await pengguna.click((await screen.findAllByRole('switch', { name: 'Aktifkan kasus 2' }))[0]);
    expect(await screen.findByRole('alert')).toHaveTextContent('Kasus terkunci.');
  });

  it('Hapus: Batal dan X tidak mengirim permintaan; konfirmasi mengirim DELETE', async () => {
    peladen();
    const hapus = rekam('delete', '/admin/tenants/BR_01/eval-cases/1', {});
    const { pengguna } = tampilkan(tabKasus);
    await pengguna.click((await screen.findAllByRole('button', { name: 'Hapus kasus 1' }))[0]);
    let dialog = await screen.findByRole('dialog', { name: 'Hapus pertanyaan uji?' });
    expect(dialog).toHaveTextContent('dihapus permanen dari golden set cabang BR_01');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    await pengguna.click(screen.getAllByRole('button', { name: 'Hapus kasus 1' })[0]);
    dialog = await screen.findByRole('dialog', { name: 'Hapus pertanyaan uji?' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    expect(hapus).toHaveLength(0);

    await pengguna.click(screen.getAllByRole('button', { name: 'Hapus kasus 1' })[0]);
    dialog = await screen.findByRole('dialog', { name: 'Hapus pertanyaan uji?' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Hapus' }));
    await waitFor(() => expect(hapus).toHaveLength(1));
    expect(await screen.findByText('Kasus #1 dihapus.')).toBeInTheDocument();
  });

  it('Tambah (Klarifikasi): POST berisi pertanyaan, jenis, dan aktif persis; formulir dikosongkan', async () => {
    peladen();
    const post = rekam('post', '/admin/tenants/BR_01/eval-cases', { id: 5, aktif: true });
    const { pengguna } = tampilkan(tabKasus);
    await pengguna.click(await screen.findByRole('button', { name: 'Tambah pertanyaan' }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah pertanyaan uji' });
    await pengguna.click(within(dialog).getByRole('radio', { name: /Klarifikasi/ }));
    expect(within(dialog).getByRole('button', { name: 'Simpan kasus' })).toBeDisabled();
    await pengguna.type(within(dialog).getByPlaceholderText('Tulis seperti pengguna bertanya di chat'), 'Penjualan bulan lalu berapa?');
    await pengguna.type(within(dialog).getByPlaceholderText('mis. dari audit 15434'), 'uji klarifikasi');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan kasus' }));
    await waitFor(() => expect(post).toHaveLength(1));
    expect(post[0].csrf).toBe('csrf-uji');
    expect(post[0].badan).toEqual({
      pertanyaan: 'Penjualan bulan lalu berapa?', jenis_harapan: 'klarifikasi', aktif: true, catatan: 'uji klarifikasi',
    });
    expect(await within(dialog).findByText('Kasus #5 disimpan.')).toBeInTheDocument();
  });

  it('Tambah (Data): SQL wajib dipratinjau dan dikonfirmasi sebelum Simpan; badan POST persis', async () => {
    peladen();
    const pratinjau = rekam('post', '/admin/tenants/BR_01/eval-cases/preview', { kolom: ['total'], baris: [[42]], jumlah_baris: 1, batas_baris: 20 });
    const post = rekam('post', '/admin/tenants/BR_01/eval-cases', { id: 6, aktif: true });
    const { pengguna } = tampilkan(tabKasus);
    await pengguna.click(await screen.findByRole('button', { name: 'Tambah pertanyaan' }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah pertanyaan uji' });
    await pengguna.type(within(dialog).getByPlaceholderText('Tulis seperti pengguna bertanya di chat'), 'Total unit terjual?');
    await pengguna.type(within(dialog).getByPlaceholderText(/^SELECT \.\.\. FROM/), 'SELECT 42 AS total');
    expect(within(dialog).getByRole('button', { name: 'Simpan kasus' })).toBeDisabled();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Pratinjau hasil' }));
    await waitFor(() => expect(pratinjau).toHaveLength(1));
    expect(pratinjau[0].badan).toEqual({ sql_harapan: 'SELECT 42 AS total' });
    expect(await within(dialog).findByText('42')).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Simpan kasus' })).toBeDisabled();
    await pengguna.click(within(dialog).getByRole('checkbox', { name: /Saya sudah memeriksa/ }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan kasus' }));
    await waitFor(() => expect(post).toHaveLength(1));
    expect(post[0].badan).toEqual({
      pertanyaan: 'Total unit terjual?', jenis_harapan: 'data', aktif: true, sql_harapan: 'SELECT 42 AS total',
    });
  });

  it('galat pratinjau SQL ditampilkan dan Simpan tetap terkunci', async () => {
    peladen();
    server.use(http.post(`${API}/admin/tenants/BR_01/eval-cases/preview`, () => HttpResponse.json({ detail: { gate: 'whitelist', reason: 'Tabel tidak diizinkan.' } }, { status: 422 })));
    const { pengguna } = tampilkan(tabKasus);
    await pengguna.click(await screen.findByRole('button', { name: 'Tambah pertanyaan' }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah pertanyaan uji' });
    await pengguna.type(within(dialog).getByPlaceholderText('Tulis seperti pengguna bertanya di chat'), 'Pertanyaan');
    await pengguna.type(within(dialog).getByPlaceholderText(/^SELECT \.\.\. FROM/), 'SELECT * FROM rahasia');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Pratinjau hasil' }));
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Ditolak (whitelist): Tabel tidak diizinkan.');
    expect(within(dialog).getByRole('button', { name: 'Simpan kasus' })).toBeDisabled();
  });

  it('menutup formulir yang sudah terisi meminta konfirmasi; Buang menutup tanpa permintaan simpan', async () => {
    peladen();
    const post = rekam('post', '/admin/tenants/BR_01/eval-cases', {});
    const { pengguna } = tampilkan(tabKasus);
    await pengguna.click(await screen.findByRole('button', { name: 'Tambah pertanyaan' }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah pertanyaan uji' });
    await pengguna.type(within(dialog).getByPlaceholderText('Tulis seperti pengguna bertanya di chat'), 'Setengah jadi');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    const tanya = await screen.findByRole('dialog', { name: 'Buang isian?' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Buang isian?' })).not.toBeInTheDocument(), { timeout: 3000 });
    expect(screen.getByRole('dialog', { name: 'Tambah pertanyaan uji' })).toBeInTheDocument();
    await pengguna.click(within(screen.getByRole('dialog', { name: 'Tambah pertanyaan uji' })).getByRole('button', { name: 'Batal' }));
    await pengguna.click(within(await screen.findByRole('dialog', { name: 'Buang isian?' })).getByRole('button', { name: 'Buang' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    expect(post).toHaveLength(0);
  });

  it('formulir kotor menahan navigasi lewat onNavigationStateChange', async () => {
    peladen();
    const status = vi.fn();
    const { pengguna } = tampilkan(tabKasus, { onNavigationStateChange: status });
    await pengguna.click(await screen.findByRole('button', { name: 'Tambah pertanyaan' }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah pertanyaan uji' });
    await pengguna.type(within(dialog).getByPlaceholderText('Tulis seperti pengguna bertanya di chat'), 'x');
    await waitFor(() => expect(status).toHaveBeenLastCalledWith({ busy: false, dirty: true }));
  });

  it('Ubah: PUT hanya berisi bidang yang berubah', async () => {
    peladen();
    const put = rekam('put', '/admin/tenants/BR_01/eval-cases/2', { id: 2 });
    const { pengguna } = tampilkan(tabKasus);
    await pengguna.click((await screen.findAllByRole('button', { name: 'Ubah kasus 2' }))[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Ubah pertanyaan uji #2' });
    expect(within(dialog).getByRole('button', { name: 'Simpan perubahan' })).toBeDisabled();
    const tanya = within(dialog).getByPlaceholderText('Tulis seperti pengguna bertanya di chat');
    await pengguna.clear(tanya);
    await pengguna.type(tanya, 'Berapa gaji komisaris?');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan perubahan' }));
    await waitFor(() => expect(put).toHaveLength(1));
    expect(put[0].badan).toEqual({ pertanyaan: 'Berapa gaji komisaris?' });
    expect(await screen.findByText('Kasus #2 diperbarui.')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
  });
});

describe('EvaluasiTab: menjalankan evaluasi', () => {
  it('Batal dan X pada modal tidak memulai run', async () => {
    peladen();
    const mulai = rekam('post', '/admin/tenants/BR_01/eval-run', { run_id: 11 });
    const { pengguna } = tampilkan();
    await tungguMuat();
    await pengguna.click(screen.getByRole('button', { name: 'Jalankan evaluasi' }));
    let dialog = await screen.findByRole('dialog', { name: 'Jalankan evaluasi' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    await pengguna.click(screen.getByRole('button', { name: 'Jalankan evaluasi' }));
    dialog = await screen.findByRole('dialog', { name: 'Jalankan evaluasi' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 3000 });
    expect(mulai).toHaveLength(0);
  }, 15000); // dua buka-tutup modal dengan animasi: pada suite penuh yang sibuk 5 detik bawaan kadang tidak cukup

  it('memulai run: POST dengan tester_user_id dan batas di query, memantau, lalu membuka rincian run selesai', async () => {
    const catat = peladen();
    const mulai = rekam('post', '/admin/tenants/BR_01/eval-run', { run_id: 11 });
    const { pengguna } = tampilkan();
    await tungguMuat();
    await pengguna.click(screen.getByRole('button', { name: 'Jalankan evaluasi' }));
    const dialog = await screen.findByRole('dialog', { name: 'Jalankan evaluasi' });
    // Penguji anjuran = penguji run terakhir (tester01); ganti ke tester02 dan batasi satu kasus.
    expect(within(dialog).getByRole('combobox')).toHaveDisplayValue('tester01');
    await pengguna.selectOptions(within(dialog).getByRole('combobox'), 'tester02');
    await pengguna.type(within(dialog).getByRole('spinbutton'), '1');
    expect(within(dialog).getByText(/pertanyaan akan dijawab oleh AI untuk cabang BR_01/)).toHaveTextContent('1 pertanyaan');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Jalankan evaluasi' }));
    await waitFor(() => expect(mulai).toHaveLength(1));
    expect(mulai[0].url.searchParams.get('tester_user_id')).toBe('8');
    expect(mulai[0].url.searchParams.get('batas')).toBe('1');
    expect(mulai[0].csrf).toBe('csrf-uji');
    // Pemantauan membaca run 11 (selesai pada pembacaan pertama), lalu rincian run itu dibuka.
    await waitFor(() => expect(catat.rincian).toContain(11));
    expect(await screen.findByRole('dialog', { name: /Run\s*#11/ })).toBeInTheDocument();
  });

  it('409: run lain masih berjalan menampilkan pesan server dan memantau run itu', async () => {
    const catat = peladen();
    server.use(http.post(`${API}/admin/tenants/BR_01/eval-run`, () => HttpResponse.json({ detail: { run_id: 12, message: 'Run lain di cabang ini masih berjalan.' } }, { status: 409 })));
    const { pengguna } = tampilkan();
    await tungguMuat();
    await pengguna.click(screen.getByRole('button', { name: 'Jalankan evaluasi' }));
    const dialog = await screen.findByRole('dialog', { name: 'Jalankan evaluasi' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Jalankan evaluasi' }));
    expect(await screen.findByText('Run lain di cabang ini masih berjalan.')).toBeInTheDocument();
    await waitFor(() => expect(catat.rincian).toContain(12));
  });

  it('run yang masih berjalan saat halaman dimuat dipantau dan kemajuannya ditampilkan', async () => {
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    peladen({
      runs: [{ ...RUN, id: 12, status: 'berjalan', total: 1, rencana_total: 2 }],
      rincian: async (id) => {
        await tahan;
        return HttpResponse.json({ ...RUN, id, status: 'selesai', detail: DETAIL });
      },
    });
    tampilkan();
    const status = await screen.findByText(/Evaluasi berjalan:/);
    expect(status).toHaveTextContent('1 dari 2 kasus');
    expect(screen.getByRole('button', { name: 'Berjalan…' })).toBeDisabled();
    lepas();
    await waitFor(() => expect(screen.queryByText(/Evaluasi berjalan:/)).not.toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Jalankan evaluasi' })).toBeEnabled();
  });
});
