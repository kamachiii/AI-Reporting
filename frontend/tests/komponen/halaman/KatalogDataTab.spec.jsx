// Tes halaman Katalog Data (KatalogDataTab + DatasetPanel + FormDataset + FormMetrik): pemilih sumber, bagian
// halaman di URL, dan alur dataset & metrik buatan admin. Permintaan tulis diperiksa isinya lewat `rekam`.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within, configure } from '@testing-library/react';
import toast, { Toaster } from 'react-hot-toast';
import { Route, Routes, useLocation } from 'react-router-dom';
import KatalogDataTab from '../../../src/components/Admin/katalog/KatalogDataTab';
import { API, HttpResponse, http, rekam, server } from '../server.js';
import { renderDenganRouter } from '../bantu.jsx';

// Berkas ini mengisi banyak formulir lewat userEvent; di mesin yang sedang sibuk 5 detik bawaan tidak cukup.
vi.setConfig({ testTimeout: 30_000 });
configure({ asyncUtilTimeout: 4000 });

afterEach(() => { toast.remove(); });

const SUMBER = { items: [
  { id: 1, name: 'DB Utama', db_engine: 'postgresql', db_name: 'dms' },
  { id: 2, name: 'DB Cadangan', db_engine: 'mysql', db_name: 'dms_b' },
] };

const DAFTAR = { items: [
  { id: 10, kode: 'penjualan_unit_valid', nama: 'Penjualan unit valid', jumlah_metrik: 2, metrik_disahkan: 1 },
  { id: 11, kode: 'servis_selesai', nama: 'Servis selesai', jumlah_metrik: 0, metrik_disahkan: 0 },
] };

const METRIK_DRAF = {
  id: 100, kode: 'omzet_unit', nama: 'Omzet unit', status: 'draf', ekspresi: 'SUM(hjakhir)',
  satuan: 'rupiah', aditif: true, versi: 1, aktif: true,
};
const METRIK_SAH = {
  id: 101, kode: 'jumlah_unit', nama: 'Jumlah unit', status: 'disahkan', ekspresi: 'COUNT(*)',
  satuan: 'unit', aditif: true, versi: 2, aktif: true,
};

const DETAIL_10 = {
  id: 10, kode: 'penjualan_unit_valid', nama: 'Penjualan unit valid', versi: 3, aktif: true,
  grain: 'satu unit kendaraan terjual', deskripsi: 'Unit yang lolos filter batal dan retur.',
  sumber_sql_from: 'untt_penjualan p LEFT JOIN untm_salesman s ON s.kode = p.kode_salesman',
  filter_wajib: [{ kolom: 'batal', operator: 'bukan_benar', nilai: null }],
  kolom_tanggal: 'tanggal', dimensi: [{ kolom: 'kode_salesman', label: 'Salesman' }],
  sql: 'SELECT 1', kolom: [{ nama: 'hjakhir', tabel: 'untt_penjualan', kolom: 'hjakhir' }],
  domain: 'penjualan_unit', metrik: [METRIK_DRAF, METRIK_SAH], galat: null,
};

function Lokasi() {
  const l = useLocation();
  return <p data-testid="lokasi">{l.pathname}{l.search}</p>;
}

function pasangSumber(balasan = SUMBER) {
  server.use(http.get(`${API}/admin/kategori/sumber`, () => HttpResponse.json(balasan)));
}

function pasangDataset({ daftar = DAFTAR, detail = { 10: DETAIL_10 } } = {}) {
  const cacah = { daftar: 0, detail: 0 };
  server.use(
    http.get(`${API}/admin/katalog/sumber/:id/dataset`, () => { cacah.daftar += 1; return HttpResponse.json(daftar); }),
    http.get(`${API}/admin/katalog/dataset/:id`, ({ params }) => {
      cacah.detail += 1;
      const isi = detail[params.id];
      return isi ? HttpResponse.json(isi) : HttpResponse.json({ detail: 'Dataset tidak ada.' }, { status: 404 });
    }),
  );
  return cacah;
}

function tampilkan(rute = '/admin/katalog-data') {
  return renderDenganRouter(
    <Routes>
      <Route path="/admin/katalog-data" element={<><Toaster /><KatalogDataTab /><Lokasi /></>} />
    </Routes>,
    { rute },
  );
}

async function tutupSelesai(nama) {
  await waitFor(() => expect(screen.queryByRole('dialog', { name: nama })).not.toBeInTheDocument());
}

const lokasi = () => screen.getByTestId('lokasi').textContent;

describe('KatalogDataTab: tampil, memuat, galat, kosong', () => {
  it('membuka sumber pertama di URL dan menampilkan dataset beserta detailnya', async () => {
    pasangSumber();
    pasangDataset();
    tampilkan();
    expect(await screen.findByText('Penjualan unit valid', { selector: 'span' })).toBeInTheDocument();
    await waitFor(() => expect(lokasi()).toContain('sumber=1'));
    // Pemilih sumber menampilkan sumber aktif.
    expect(screen.getByRole('button', { name: 'Sumber data: DB Utama' })).toBeInTheDocument();
    // Detail dataset terpilih (yang pertama) dimuat otomatis.
    expect(await screen.findByText('Satu baris = satu unit kendaraan terjual')).toBeInTheDocument();
    expect(screen.getByText('v3')).toBeInTheDocument();
    expect(screen.getByText('1/2 disahkan')).toBeInTheDocument();
    expect(screen.getByText('Omzet unit')).toBeInTheDocument();
    expect(screen.getByText('Jumlah unit')).toBeInTheDocument();
    expect(screen.getByRole('tablist', { name: 'Bagian katalog' })).toBeInTheDocument();
  });

  it('memuat: pemilih sumber menunjukkan Memuat… dan nonaktif sampai daftar tiba', async () => {
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    server.use(http.get(`${API}/admin/kategori/sumber`, async () => { await tahan; return HttpResponse.json(SUMBER); }));
    pasangDataset();
    tampilkan();
    const pemilih = await screen.findByRole('button', { name: 'Sumber data: Memuat…' });
    expect(pemilih).toBeDisabled();
    expect(screen.queryByRole('tablist', { name: 'Bagian katalog' })).not.toBeInTheDocument();
    lepas();
    expect(await screen.findByRole('button', { name: 'Sumber data: DB Utama' })).toBeEnabled();
  });

  it('menampilkan galat sumber dan memulihkan lewat Coba lagi', async () => {
    server.use(http.get(`${API}/admin/kategori/sumber`, () => HttpResponse.json({ detail: 'Daftar sumber tidak tersedia.' }, { status: 500 })));
    const { pengguna } = tampilkan();
    const galat = await screen.findByRole('alert');
    expect(within(galat).getByText('Sumber data gagal dimuat')).toBeInTheDocument();
    expect(within(galat).getByText('Daftar sumber tidak tersedia.')).toBeInTheDocument();

    pasangSumber();
    pasangDataset();
    await pengguna.click(within(galat).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('Penjualan unit valid', { selector: 'span' })).toBeInTheDocument();
    expect(screen.queryByText('Sumber data gagal dimuat')).not.toBeInTheDocument();
  });

  it('menampilkan keadaan kosong bila tidak ada sumber data', async () => {
    pasangSumber({ items: [] });
    tampilkan();
    expect(await screen.findByText('Pilih sumber data untuk mengelola katalognya.')).toBeInTheDocument();
    expect(screen.queryByRole('tablist', { name: 'Bagian katalog' })).not.toBeInTheDocument();
  });

  it('sumber di URL yang tidak ada dijelaskan, bukan dibiarkan kosong', async () => {
    pasangSumber();
    tampilkan('/admin/katalog-data?sumber=999');
    expect(await screen.findByText('Sumber tidak ditemukan atau tidak aktif. Pilih sumber lain.')).toBeInTheDocument();
  });

  it('panduan AlurAkses tertutup secara bawaan dan terbuka saat diklik', async () => {
    pasangSumber();
    pasangDataset();
    const { pengguna } = tampilkan();
    const tombol = await screen.findByRole('button', { name: 'Cara memakai halaman ini' });
    expect(tombol).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText(/memuat tabel dan view dari database sumber/)).not.toBeInTheDocument();
    await pengguna.click(tombol);
    expect(screen.getByText(/memuat tabel dan view dari database sumber/)).toBeInTheDocument();
    expect(window.localStorage.getItem('alur-akses:katalog')).toBe('buka');
  });
});

describe('KatalogDataTab: sumber dan bagian di URL', () => {
  it('memilih sumber lain lewat pemilih mengubah URL dan memuat dataset sumber itu', async () => {
    pasangSumber();
    const sumberDimuat = [];
    server.use(
      http.get(`${API}/admin/katalog/sumber/:id/dataset`, ({ params }) => {
        sumberDimuat.push(params.id);
        return HttpResponse.json(params.id === '2' ? { items: [] } : DAFTAR);
      }),
      http.get(`${API}/admin/katalog/dataset/:id`, () => HttpResponse.json(DETAIL_10)),
    );
    const { pengguna } = tampilkan();
    await screen.findByText('Penjualan unit valid', { selector: 'span' });
    await pengguna.click(screen.getByRole('button', { name: 'Sumber data: DB Utama' }));
    const daftar = await screen.findByRole('listbox', { name: 'Pilih sumber data' });
    await pengguna.click(within(daftar).getByRole('option', { name: /DB Cadangan/ }));
    await waitFor(() => expect(lokasi()).toContain('sumber=2'));
    expect(await screen.findByText(/Belum ada dataset untuk sumber ini/)).toBeInTheDocument();
    expect(sumberDimuat).toContain('2');
  });

  it('klik tab bagian mengubah URL; kembali ke Dataset menghapus parameter; bagian tak dikenal jatuh ke Dataset', async () => {
    pasangSumber();
    pasangDataset();
    const { pengguna } = tampilkan();
    await screen.findByText('Penjualan unit valid', { selector: 'span' });
    await pengguna.click(screen.getByRole('tab', { name: 'Salin dari sumber lain' }));
    await waitFor(() => expect(lokasi()).toContain('bagian=salin'));
    expect(screen.getByRole('tab', { name: 'Salin dari sumber lain' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByRole('heading', { name: 'Dataset' })).not.toBeInTheDocument();

    await pengguna.click(screen.getByRole('tab', { name: 'Dataset & metrik' }));
    await waitFor(() => expect(lokasi()).not.toContain('bagian='));
    expect(await screen.findByRole('heading', { name: 'Dataset' })).toBeInTheDocument();
  });

  it('bagian tak dikenal di URL jatuh ke Dataset & metrik', async () => {
    pasangSumber();
    pasangDataset();
    tampilkan('/admin/katalog-data?sumber=1&bagian=ngawur');
    expect(await screen.findByRole('heading', { name: 'Dataset' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Dataset & metrik' })).toHaveAttribute('aria-selected', 'true');
  });
});

describe('DatasetPanel: daftar dan detail', () => {
  it('keadaan kosong menjelaskan langkah pertama', async () => {
    pasangSumber();
    pasangDataset({ daftar: { items: [] } });
    tampilkan();
    expect(await screen.findByText(/Belum ada dataset untuk sumber ini/)).toBeInTheDocument();
    expect(screen.getByText('Pilih dataset untuk melihat definisi dan metriknya.')).toBeInTheDocument();
  });

  it('memuat: kerangka daftar tampil sampai data tiba', async () => {
    pasangSumber();
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    server.use(
      http.get(`${API}/admin/katalog/sumber/:id/dataset`, async () => { await tahan; return HttpResponse.json(DAFTAR); }),
      http.get(`${API}/admin/katalog/dataset/:id`, () => HttpResponse.json(DETAIL_10)),
    );
    tampilkan();
    expect(await screen.findByText('Memuat dataset…')).toBeInTheDocument();
    lepas();
    expect(await screen.findByText('Penjualan unit valid', { selector: 'span' })).toBeInTheDocument();
    expect(screen.queryByText('Memuat dataset…')).not.toBeInTheDocument();
  });

  it('galat daftar dataset dapat diulang lewat Coba lagi', async () => {
    pasangSumber();
    server.use(http.get(`${API}/admin/katalog/sumber/:id/dataset`, () => HttpResponse.json({ detail: 'Katalog rusak.' }, { status: 500 })));
    const { pengguna } = tampilkan();
    const galat = await screen.findByRole('alert');
    expect(within(galat).getByText('Dataset gagal dimuat')).toBeInTheDocument();
    expect(within(galat).getByText('Katalog rusak.')).toBeInTheDocument();
    pasangDataset();
    await pengguna.click(within(galat).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('Penjualan unit valid', { selector: 'span' })).toBeInTheDocument();
  });

  it('galat detail dataset ditampilkan terpisah dari daftar', async () => {
    pasangSumber();
    server.use(
      http.get(`${API}/admin/katalog/sumber/:id/dataset`, () => HttpResponse.json(DAFTAR)),
      http.get(`${API}/admin/katalog/dataset/:id`, () => HttpResponse.json({ detail: 'Definisi tidak terbaca.' }, { status: 500 })),
    );
    tampilkan();
    expect(await screen.findByText('Detail dataset gagal dimuat')).toBeInTheDocument();
    expect(screen.getByText('Definisi tidak terbaca.')).toBeInTheDocument();
    // Daftar tetap utuh.
    expect(screen.getByText('Servis selesai', { selector: 'span' })).toBeInTheDocument();
  });

  it('memilih dataset lain memuat detailnya', async () => {
    pasangSumber();
    const detail11 = { ...DETAIL_10, id: 11, kode: 'servis_selesai', nama: 'Servis selesai', grain: 'satu faktur servis', metrik: [] };
    pasangDataset({ detail: { 10: DETAIL_10, 11: detail11 } });
    const { pengguna } = tampilkan();
    await screen.findByText('Satu baris = satu unit kendaraan terjual');
    await pengguna.click(screen.getByRole('button', { name: /Servis selesai/ }));
    expect(await screen.findByText('Satu baris = satu faktur servis')).toBeInTheDocument();
    expect(screen.getByText('Belum ada metrik untuk dataset ini.')).toBeInTheDocument();
  });

  it('melihat SQL metrik memuat pratinjau dari backend', async () => {
    pasangSumber();
    pasangDataset();
    server.use(http.get(`${API}/admin/katalog/metrik/100`, () => HttpResponse.json({ sql: 'SELECT SUM(hjakhir) FROM x' })));
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Lihat SQL omzet_unit' }));
    expect(await screen.findByText('SELECT SUM(hjakhir) FROM x')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Tutup SQL omzet_unit' })).toHaveAttribute('aria-expanded', 'true');
  });
});

describe('FormDataset: buat dataset', () => {
  async function bukaForm(pengguna) {
    await pengguna.click(await screen.findByRole('button', { name: 'Baru' }));
    return screen.findByRole('dialog', { name: 'Dataset baru' });
  }

  it('X dan Batal menutup formulir tanpa mengirim apa pun', async () => {
    pasangSumber();
    pasangDataset();
    const catatan = rekam('post', '/admin/katalog/sumber/1/dataset', { id: 12 });
    const { pengguna } = tampilkan();
    const modal = await bukaForm(pengguna);
    await pengguna.type(within(modal).getByLabelText('Kode'), 'draf_saja');
    await pengguna.click(within(modal).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Dataset baru');

    const lagi = await bukaForm(pengguna);
    expect(within(lagi).getByLabelText('Kode')).toHaveValue('');
    await pengguna.click(within(lagi).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Dataset baru');
    expect(catatan).toHaveLength(0);
  });

  it('mengirim formulir kosong menampilkan galat validasi dan tidak memanggil backend', async () => {
    pasangSumber();
    pasangDataset();
    const catatan = rekam('post', '/admin/katalog/sumber/1/dataset', { id: 12 });
    const { pengguna } = tampilkan();
    const modal = await bukaForm(pengguna);
    await pengguna.click(within(modal).getByRole('button', { name: 'Buat dataset' }));
    const galat = await within(modal).findByRole('alert');
    expect(within(galat).getByText(/Kode: huruf kecil\/angka\/garis bawah/)).toBeInTheDocument();
    expect(within(galat).getByText('Nama wajib diisi.')).toBeInTheDocument();
    expect(within(galat).getByText('Grain (arti satu baris) wajib diisi.')).toBeInTheDocument();
    expect(within(galat).getByText('Sumber (FROM/JOIN) wajib diisi.')).toBeInTheDocument();
    expect(catatan).toHaveLength(0);
  });

  it('mengisi formulir lalu POST ke sumber yang benar dengan badan persis (filter, dimensi, kolom tanggal)', async () => {
    pasangSumber();
    const cacah = pasangDataset();
    const catatan = rekam('post', '/admin/katalog/sumber/1/dataset', { id: 12, kode: 'stok_unit', versi: 1 });
    const { pengguna } = tampilkan();
    const modal = await bukaForm(pengguna);
    await pengguna.type(within(modal).getByLabelText('Kode'), 'stok_unit');
    await pengguna.type(within(modal).getByLabelText('Nama'), '  Stok unit  ');
    await pengguna.type(within(modal).getByLabelText(/^Grain/), 'satu unit di gudang');
    await pengguna.type(within(modal).getByLabelText(/^Sumber: FROM dan JOIN saja/), 'untt_stok s');

    await pengguna.click(within(modal).getByRole('button', { name: 'Tambah filter' }));
    await pengguna.type(within(modal).getByLabelText('Kolom filter 1'), 'status');
    await pengguna.selectOptions(within(modal).getByLabelText('Operator filter 1'), '=');
    await pengguna.type(within(modal).getByLabelText('Nilai filter 1'), "'01'");
    await pengguna.click(within(modal).getByRole('button', { name: 'Tambah filter' }));
    await pengguna.type(within(modal).getByLabelText('Kolom filter 2'), 'batal');
    // Operator bawaan "bukan TRUE" tidak butuh nilai: isiannya nonaktif.
    expect(within(modal).getByLabelText('Nilai filter 2')).toBeDisabled();

    await pengguna.click(within(modal).getByRole('button', { name: 'Tambah dimensi' }));
    await pengguna.type(within(modal).getByLabelText('Kolom dimensi 1'), 'gudang');
    await pengguna.type(within(modal).getByLabelText('Label dimensi 1'), 'Gudang');
    await pengguna.type(within(modal).getByLabelText(/^Kolom tanggal utama/), 'tgl_masuk');

    const sebelum = cacah.daftar;
    await pengguna.click(within(modal).getByRole('button', { name: 'Buat dataset' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/katalog/sumber/1/dataset');
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(catatan[0].badan).toEqual({
      kode: 'stok_unit',
      nama: 'Stok unit',
      deskripsi: '',
      grain: 'satu unit di gudang',
      sumber_sql_from: 'untt_stok s',
      filter_wajib: [
        { kolom: 'status', operator: '=', nilai: '01' },
        { kolom: 'batal', operator: 'bukan_benar', nilai: null },
      ],
      dimensi: [{ kolom: 'gudang', label: 'Gudang' }],
      kolom_tanggal: 'tgl_masuk',
    });
    expect(await screen.findByText('Dataset stok_unit dibuat.')).toBeInTheDocument();
    await tutupSelesai('Dataset baru');
    expect(cacah.daftar).toBeGreaterThan(sebelum);
  });

  it('galat dari backend ditampilkan di formulir dan formulir tetap terbuka', async () => {
    pasangSumber();
    pasangDataset();
    server.use(http.post(`${API}/admin/katalog/sumber/1/dataset`, () => HttpResponse.json({ detail: 'Kolom batal tidak ada di katalog skema.' }, { status: 422 })));
    const { pengguna } = tampilkan();
    const modal = await bukaForm(pengguna);
    await pengguna.type(within(modal).getByLabelText('Kode'), 'stok_unit');
    await pengguna.type(within(modal).getByLabelText('Nama'), 'Stok unit');
    await pengguna.type(within(modal).getByLabelText(/^Grain/), 'satu unit');
    await pengguna.type(within(modal).getByLabelText(/^Sumber: FROM dan JOIN saja/), 'untt_stok s');
    await pengguna.click(within(modal).getByRole('button', { name: 'Buat dataset' }));
    expect(await within(modal).findByText('Kolom batal tidak ada di katalog skema.')).toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Dataset baru' })).toBeInTheDocument();
  });

  it('selama menyimpan, X dan Batal nonaktif dan Escape tidak menutup formulir', async () => {
    pasangSumber();
    pasangDataset();
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    server.use(http.post(`${API}/admin/katalog/sumber/1/dataset`, async () => {
      await tahan;
      return HttpResponse.json({ id: 12, kode: 'stok_unit', versi: 1 });
    }));
    const { pengguna } = tampilkan();
    const modal = await bukaForm(pengguna);
    await pengguna.type(within(modal).getByLabelText('Kode'), 'stok_unit');
    await pengguna.type(within(modal).getByLabelText('Nama'), 'Stok unit');
    await pengguna.type(within(modal).getByLabelText(/^Grain/), 'satu unit');
    await pengguna.type(within(modal).getByLabelText(/^Sumber: FROM dan JOIN saja/), 'untt_stok s');
    await pengguna.click(within(modal).getByRole('button', { name: 'Buat dataset' }));

    await waitFor(() => expect(within(modal).getByRole('button', { name: 'Tutup' })).toBeDisabled());
    expect(within(modal).getByRole('button', { name: 'Batal' })).toBeDisabled();
    await pengguna.keyboard('{Escape}');
    expect(screen.getByRole('dialog', { name: 'Dataset baru' })).toBeInTheDocument();

    lepas();
    expect(await screen.findByText('Dataset stok_unit dibuat.')).toBeInTheDocument();
    await tutupSelesai('Dataset baru');
  });

  it('Periksa memvalidasi ke backend tanpa menyimpan dan menampilkan SQL tersusun', async () => {
    pasangSumber();
    pasangDataset();
    const periksa = rekam('post', '/admin/katalog/sumber/1/dataset/periksa', {
      sql: 'SELECT s.* FROM untt_stok s', kolom: [{ nama: 'a', tabel: 'untt_stok', kolom: 'a' }],
    });
    const simpan = rekam('post', '/admin/katalog/sumber/1/dataset', {});
    const { pengguna } = tampilkan();
    const modal = await bukaForm(pengguna);
    await pengguna.type(within(modal).getByLabelText('Kode'), 'stok_unit');
    await pengguna.type(within(modal).getByLabelText('Nama'), 'Stok unit');
    await pengguna.type(within(modal).getByLabelText(/^Grain/), 'satu unit');
    await pengguna.type(within(modal).getByLabelText(/^Sumber: FROM dan JOIN saja/), 'untt_stok s');
    await pengguna.click(within(modal).getByRole('button', { name: 'Periksa' }));
    expect(await within(modal).findByText('SELECT s.* FROM untt_stok s')).toBeInTheDocument();
    expect(within(modal).getByText('SQL tersusun (1 kolom keluaran)')).toBeInTheDocument();
    expect(periksa).toHaveLength(1);
    expect(periksa[0].badan).toMatchObject({ kode: 'stok_unit', nama: 'Stok unit', sumber_sql_from: 'untt_stok s' });
    expect(simpan).toHaveLength(0);
  });
});

describe('FormDataset: ubah dataset', () => {
  it('kode terkunci dan PUT ke id dataset tanpa kode; peringatan metrik disahkan tampil', async () => {
    pasangSumber();
    pasangDataset();
    const catatan = rekam('put', '/admin/katalog/dataset/10', { id: 10, kode: 'penjualan_unit_valid', versi: 4, metrik_kembali_draf: 1 });
    const { pengguna } = tampilkan();
    await screen.findByText('Satu baris = satu unit kendaraan terjual');
    await pengguna.click(screen.getByRole('button', { name: 'Ubah' }));
    const modal = await screen.findByRole('dialog', { name: 'Ubah dataset · penjualan_unit_valid' });
    expect(within(modal).getByLabelText('Kode')).toBeDisabled();
    expect(within(modal).getByText(/mengembalikan 1 metrik yang sudah disahkan ke draf/)).toBeInTheDocument();
    const nama = within(modal).getByLabelText('Nama');
    await pengguna.clear(nama);
    await pengguna.type(nama, 'Penjualan valid');
    // Kolom tanggal dikosongkan -> dikirim sebagai hapus_kolom_tanggal.
    await pengguna.clear(within(modal).getByLabelText(/^Kolom tanggal utama/));
    await pengguna.click(within(modal).getByRole('button', { name: 'Simpan perubahan' }));

    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/katalog/dataset/10');
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(catatan[0].badan).toEqual({
      nama: 'Penjualan valid',
      deskripsi: 'Unit yang lolos filter batal dan retur.',
      grain: 'satu unit kendaraan terjual',
      sumber_sql_from: 'untt_penjualan p LEFT JOIN untm_salesman s ON s.kode = p.kode_salesman',
      filter_wajib: [{ kolom: 'batal', operator: 'bukan_benar', nilai: null }],
      dimensi: [{ kolom: 'kode_salesman', label: 'Salesman' }],
      domain: 'penjualan_unit',
      hapus_kolom_tanggal: true,
    });
    expect(await screen.findByText('Dataset penjualan_unit_valid disimpan (v4). 1 metrik kembali ke draf.')).toBeInTheDocument();
  });

  it('X menutup formulir ubah tanpa PUT', async () => {
    pasangSumber();
    pasangDataset();
    const catatan = rekam('put', '/admin/katalog/dataset/10', {});
    const { pengguna } = tampilkan();
    await screen.findByText('Satu baris = satu unit kendaraan terjual');
    await pengguna.click(screen.getByRole('button', { name: 'Ubah' }));
    const modal = await screen.findByRole('dialog', { name: 'Ubah dataset · penjualan_unit_valid' });
    await pengguna.click(within(modal).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Ubah dataset · penjualan_unit_valid');
    expect(catatan).toHaveLength(0);
  });
});

describe('FormMetrik: buat dan ubah metrik', () => {
  async function bukaMetrikBaru(pengguna) {
    await screen.findByText('Satu baris = satu unit kendaraan terjual');
    await pengguna.click(screen.getByRole('button', { name: 'Metrik baru' }));
    return screen.findByRole('dialog', { name: 'Metrik baru · penjualan_unit_valid' });
  }

  it('X dan Batal menutup formulir tanpa mengirim apa pun', async () => {
    pasangSumber();
    pasangDataset();
    const catatan = rekam('post', '/admin/katalog/dataset/10/metrik', {});
    const { pengguna } = tampilkan();
    const modal = await bukaMetrikBaru(pengguna);
    await pengguna.click(within(modal).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Metrik baru · penjualan_unit_valid');
    const lagi = await bukaMetrikBaru(pengguna);
    await pengguna.click(within(lagi).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Metrik baru · penjualan_unit_valid');
    expect(catatan).toHaveLength(0);
  });

  it('selama menyimpan, X dan Batal nonaktif dan Escape tidak menutup formulir', async () => {
    pasangSumber();
    pasangDataset();
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    server.use(http.post(`${API}/admin/katalog/dataset/10/metrik`, async () => {
      await tahan;
      return HttpResponse.json({ id: 102, kode: 'omzet_total', versi: 1 });
    }));
    const { pengguna } = tampilkan();
    const modal = await bukaMetrikBaru(pengguna);
    await pengguna.type(within(modal).getByLabelText('Kode'), 'omzet_total');
    await pengguna.type(within(modal).getByLabelText('Nama'), 'Omzet total');
    await pengguna.type(within(modal).getByLabelText(/^Ekspresi agregat/), 'SUM(hjakhir)');
    await pengguna.click(within(modal).getByRole('radio', { name: 'Ya (aditif)' }));
    await pengguna.selectOptions(within(modal).getByLabelText(/^Satuan/), 'rupiah');
    await pengguna.click(within(modal).getByRole('button', { name: 'Buat metrik' }));

    await waitFor(() => expect(within(modal).getByRole('button', { name: 'Tutup' })).toBeDisabled());
    expect(within(modal).getByRole('button', { name: 'Batal' })).toBeDisabled();
    await pengguna.keyboard('{Escape}');
    expect(screen.getByRole('dialog', { name: 'Metrik baru · penjualan_unit_valid' })).toBeInTheDocument();

    lepas();
    expect(await screen.findByText('Metrik omzet_total dibuat sebagai draf.')).toBeInTheDocument();
    await tutupSelesai('Metrik baru · penjualan_unit_valid');
  });

  it('formulir kosong menampilkan galat validasi (aditif dan satuan wajib dipilih)', async () => {
    pasangSumber();
    pasangDataset();
    const catatan = rekam('post', '/admin/katalog/dataset/10/metrik', {});
    const { pengguna } = tampilkan();
    const modal = await bukaMetrikBaru(pengguna);
    await pengguna.click(within(modal).getByRole('button', { name: 'Buat metrik' }));
    const galat = await within(modal).findByRole('alert');
    expect(within(galat).getByText('Ekspresi agregat wajib diisi.')).toBeInTheDocument();
    expect(within(galat).getByText('Pilih apakah metrik aditif.')).toBeInTheDocument();
    expect(within(galat).getByText('Pilih satuan.')).toBeInTheDocument();
    expect(catatan).toHaveLength(0);
  });

  it('mengirim POST ke dataset yang benar dengan badan persis; sinonim dipecah, dipangkas, dan dibuat unik', async () => {
    pasangSumber();
    const cacah = pasangDataset();
    const catatan = rekam('post', '/admin/katalog/dataset/10/metrik', { id: 102, kode: 'omzet_total', versi: 1 });
    const { pengguna } = tampilkan();
    const modal = await bukaMetrikBaru(pengguna);
    await pengguna.type(within(modal).getByLabelText('Kode'), 'omzet_total');
    await pengguna.type(within(modal).getByLabelText('Nama'), 'Omzet total');
    await pengguna.type(within(modal).getByLabelText(/^Ekspresi agregat/), 'SUM(hjakhir)');
    await pengguna.click(within(modal).getByRole('radio', { name: 'Ya (aditif)' }));
    await pengguna.selectOptions(within(modal).getByLabelText(/^Satuan/), 'rupiah');
    await pengguna.type(within(modal).getByLabelText(/^Sinonim/), 'Omzet, penjualan rupiah , omzet');
    await pengguna.type(within(modal).getByLabelText(/^Deskripsi/), ' Total rupiah ');

    const sebelum = cacah.detail;
    await pengguna.click(within(modal).getByRole('button', { name: 'Buat metrik' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/katalog/dataset/10/metrik');
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(catatan[0].badan).toEqual({
      kode: 'omzet_total',
      nama: 'Omzet total',
      deskripsi: 'Total rupiah',
      ekspresi: 'SUM(hjakhir)',
      aditif: true,
      satuan: 'rupiah',
      sinonim: ['omzet', 'penjualan rupiah'],
    });
    expect(await screen.findByText('Metrik omzet_total dibuat sebagai draf.')).toBeInTheDocument();
    await tutupSelesai('Metrik baru · penjualan_unit_valid');
    await waitFor(() => expect(cacah.detail).toBeGreaterThan(sebelum));
  });

  it('galat backend ditampilkan di formulir dan formulir tetap terbuka', async () => {
    pasangSumber();
    pasangDataset();
    server.use(http.post(`${API}/admin/katalog/dataset/10/metrik`, () => HttpResponse.json({ detail: 'Ekspresi tidak aman.' }, { status: 422 })));
    const { pengguna } = tampilkan();
    const modal = await bukaMetrikBaru(pengguna);
    await pengguna.type(within(modal).getByLabelText('Kode'), 'omzet_total');
    await pengguna.type(within(modal).getByLabelText('Nama'), 'Omzet total');
    await pengguna.type(within(modal).getByLabelText(/^Ekspresi agregat/), 'DROP');
    await pengguna.click(within(modal).getByRole('radio', { name: 'Tidak' }));
    await pengguna.selectOptions(within(modal).getByLabelText(/^Satuan/), 'unit');
    await pengguna.click(within(modal).getByRole('button', { name: 'Buat metrik' }));
    expect(await within(modal).findByText('Ekspresi tidak aman.')).toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Metrik baru · penjualan_unit_valid' })).toBeInTheDocument();
  });

  it('ubah metrik: kode terkunci dan PUT ke id metrik tanpa kode', async () => {
    pasangSumber();
    pasangDataset();
    const catatan = rekam('put', '/admin/katalog/metrik/100', { id: 100, kode: 'omzet_unit', versi: 2 });
    const { pengguna } = tampilkan();
    await screen.findByText('Satu baris = satu unit kendaraan terjual');
    await pengguna.click(screen.getByRole('button', { name: 'Ubah metrik omzet_unit' }));
    const modal = await screen.findByRole('dialog', { name: 'Ubah metrik · omzet_unit' });
    expect(within(modal).getByLabelText('Kode')).toBeDisabled();
    expect(within(modal).getByLabelText(/^Ekspresi agregat/)).toHaveValue('SUM(hjakhir)');
    const nama = within(modal).getByLabelText('Nama');
    await pengguna.clear(nama);
    await pengguna.type(nama, 'Omzet penjualan');
    await pengguna.click(within(modal).getByRole('button', { name: 'Simpan perubahan' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/katalog/metrik/100');
    expect(catatan[0].badan).toEqual({
      nama: 'Omzet penjualan', deskripsi: '', ekspresi: 'SUM(hjakhir)', aditif: true, satuan: 'rupiah', sinonim: [],
    });
    expect(await screen.findByText('Metrik omzet_unit disimpan (v2).')).toBeInTheDocument();
  });
});

describe('DatasetPanel: sahkan, cabut, dan hapus', () => {
  it('Sahkan meminta konfirmasi; Batal dan X tidak mengirim, konfirmasi mengirim POST /sahkan', async () => {
    pasangSumber();
    pasangDataset();
    const catatan = rekam('post', '/admin/katalog/metrik/100/sahkan', {});
    const { pengguna } = tampilkan();
    const baris = (await screen.findByText('Omzet unit')).closest('li');
    await pengguna.click(within(baris).getByRole('button', { name: 'Sahkan' }));
    const dialog = await screen.findByRole('dialog', { name: 'Sahkan metrik' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Sahkan metrik');
    await pengguna.click(within(baris).getByRole('button', { name: 'Sahkan' }));
    const kedua = await screen.findByRole('dialog', { name: 'Sahkan metrik' });
    await pengguna.click(within(kedua).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Sahkan metrik');
    expect(catatan).toHaveLength(0);

    await pengguna.click(within(baris).getByRole('button', { name: 'Sahkan' }));
    const ketiga = await screen.findByRole('dialog', { name: 'Sahkan metrik' });
    await pengguna.click(within(ketiga).getByRole('button', { name: 'Sahkan' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/katalog/metrik/100/sahkan');
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Metrik omzet_unit disahkan.')).toBeInTheDocument();
  });

  it('Cabut pengesahan mengirim POST /cabut setelah konfirmasi', async () => {
    pasangSumber();
    pasangDataset();
    const catatan = rekam('post', '/admin/katalog/metrik/101/cabut', {});
    const { pengguna } = tampilkan();
    const baris = (await screen.findByText('Jumlah unit')).closest('li');
    await pengguna.click(within(baris).getByRole('button', { name: 'Cabut' }));
    const dialog = await screen.findByRole('dialog', { name: 'Cabut pengesahan' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Cabut' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/katalog/metrik/101/cabut');
    expect(await screen.findByText('Pengesahan jumlah_unit dicabut.')).toBeInTheDocument();
  });

  it('Hapus metrik: Batal tidak mengirim; konfirmasi mengirim DELETE ke metrik yang benar', async () => {
    pasangSumber();
    pasangDataset();
    const catatan = rekam('delete', '/admin/katalog/metrik/100', {});
    const { pengguna } = tampilkan();
    const hapus = await screen.findByRole('button', { name: 'Hapus metrik omzet_unit' });
    await pengguna.click(hapus);
    const dialog = await screen.findByRole('dialog', { name: 'Hapus metrik' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Hapus metrik');
    expect(catatan).toHaveLength(0);

    await pengguna.click(hapus);
    const kedua = await screen.findByRole('dialog', { name: 'Hapus metrik' });
    await pengguna.click(within(kedua).getByRole('button', { name: 'Hapus' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/katalog/metrik/100');
    expect(await screen.findByText('Metrik omzet_unit dihapus.')).toBeInTheDocument();
  });

  it('Hapus dataset: X tidak mengirim; konfirmasi mengirim DELETE dan melepas pilihan', async () => {
    pasangSumber();
    pasangDataset();
    const catatan = rekam('delete', '/admin/katalog/dataset/10', {});
    const { pengguna } = tampilkan();
    await screen.findByText('Satu baris = satu unit kendaraan terjual');
    await pengguna.click(screen.getByRole('button', { name: 'Hapus dataset' }));
    const dialog = await screen.findByRole('dialog', { name: 'Hapus dataset' });
    expect(within(dialog).getByText(/Hapus dataset penjualan_unit_valid\?/)).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Hapus dataset');
    expect(catatan).toHaveLength(0);

    await pengguna.click(screen.getByRole('button', { name: 'Hapus dataset' }));
    const kedua = await screen.findByRole('dialog', { name: 'Hapus dataset' });
    await pengguna.click(within(kedua).getByRole('button', { name: 'Hapus' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/katalog/dataset/10');
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Dataset penjualan_unit_valid dihapus.')).toBeInTheDocument();
  });

  it('galat backend saat menghapus dataset ditampilkan sebagai notifikasi', async () => {
    pasangSumber();
    pasangDataset();
    server.use(http.delete(`${API}/admin/katalog/dataset/10`, () => HttpResponse.json({ detail: 'Dataset masih punya metrik.' }, { status: 409 })));
    const { pengguna } = tampilkan();
    await screen.findByText('Satu baris = satu unit kendaraan terjual');
    await pengguna.click(screen.getByRole('button', { name: 'Hapus dataset' }));
    const dialog = await screen.findByRole('dialog', { name: 'Hapus dataset' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Hapus' }));
    expect(await screen.findByText('Dataset masih punya metrik.')).toBeInTheDocument();
  });
});

describe('DatasetPanel: riwayat versi', () => {
  it('membuka riwayat dataset dan menutupnya lewat tombol X', async () => {
    pasangSumber();
    pasangDataset();
    server.use(http.get(`${API}/admin/katalog/dataset/10/riwayat`, () => HttpResponse.json({
      items: [{ versi: 3, dibuat_pada: '2026-12-01T03:00:00Z', dibuat_oleh: 'admin', definisi: { kode: 'penjualan_unit_valid' } }],
    })));
    const { pengguna } = tampilkan();
    await screen.findByText('Satu baris = satu unit kendaraan terjual');
    await pengguna.click(screen.getByRole('button', { name: 'Riwayat dataset' }));
    const modal = await screen.findByRole('dialog', { name: /Riwayat versi · penjualan_unit_valid/ });
    expect(await within(modal).findByText('v3')).toBeInTheDocument();
    expect(within(modal).getByText('admin')).toBeInTheDocument();
    await pengguna.click(within(modal).getByRole('button', { name: 'Tutup riwayat' }));
    await tutupSelesai(/Riwayat versi/);
  });
});
