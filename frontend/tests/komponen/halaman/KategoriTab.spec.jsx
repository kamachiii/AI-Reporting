// Tes halaman Kategori Akses (KategoriTab): pohon kategori, tambah/ubah/hapus, sumber data & pemetaan,
// tinjau dampak aktivasi, dan panduan AlurAkses. Jaringan dipalsukan dengan MSW; permintaan tulis diperiksa
// isinya lewat `rekam`.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within, configure } from '@testing-library/react';
import toast, { Toaster } from 'react-hot-toast';
import KategoriTab from '../../../src/components/Admin/kategori/KategoriTab';
import { delay } from 'msw';
import { API, HttpResponse, http, rekam, server } from '../server.js';
import { renderDenganRouter } from '../bantu.jsx';

// Berkas ini mengisi banyak formulir lewat userEvent; di mesin yang sedang sibuk 5 detik bawaan tidak cukup.
vi.setConfig({ testTimeout: 30_000 });
configure({ asyncUtilTimeout: 4000 });

afterEach(() => { toast.remove(); });

const POHON = {
  items: [
    {
      id: 1, nama: 'Servis & Bengkel', kode: 'servis', objek_jumlah: 2, is_active: true,
      children: [{ id: 2, nama: 'Faktur Servis', kode: 'servis/faktur', objek_jumlah: 1, children: [] }],
    },
    { id: 3, nama: 'Penjualan Unit', kode: 'unit', objek_jumlah: 0, children: [] },
  ],
};

const SUMBER = {
  items: [
    {
      id: 7, name: 'DB Utama', db_engine: 'postgresql', db_name: 'dms', mode: 'lama',
      ringkasan: { katalog_tabel: 10, belum_dipetakan: 4, tabel_dipetakan: 6, katalog_tersedia: true },
    },
    {
      id: 8, name: 'DB Siap', db_engine: 'postgresql', db_name: 'dms2', mode: 'lama',
      ringkasan: { katalog_tabel: 5, belum_dipetakan: 0, tabel_dipetakan: 5, katalog_tersedia: true },
    },
    {
      id: 9, name: 'DB Aktif', db_engine: 'postgresql', db_name: 'dms3', mode: 'kategori',
      ringkasan: { katalog_tabel: 3, belum_dipetakan: 0, tabel_dipetakan: 3, katalog_tersedia: true },
    },
  ],
};

// Pasang peladen daftar kategori + sumber; kembalikan pencacah GET supaya tes bisa melihat muat ulang.
function pasangData({ pohon = POHON, sumber = SUMBER } = {}) {
  const cacah = { kategori: 0, sumber: 0 };
  server.use(
    http.get(`${API}/admin/kategori`, () => { cacah.kategori += 1; return HttpResponse.json(pohon); }),
    http.get(`${API}/admin/kategori/sumber`, () => { cacah.sumber += 1; return HttpResponse.json(sumber); }),
  );
  return cacah;
}

function tampilkan(rute = '/admin/kategori-akses') {
  return renderDenganRouter(<><Toaster /><KategoriTab /></>, { rute });
}

async function tutupSelesai(nama) {
  await waitFor(() => expect(screen.queryByRole('dialog', { name: nama })).not.toBeInTheDocument());
}

describe('KategoriTab: tampil, memuat, galat, kosong', () => {
  it('menampilkan pohon kategori dan daftar sumber setelah dimuat', async () => {
    pasangData();
    tampilkan();
    const pohon = await screen.findByRole('tree', { name: 'Katalog kategori' });
    expect(within(pohon).getByText('Servis & Bengkel')).toBeInTheDocument();
    expect(within(pohon).getByText('Penjualan Unit')).toBeInTheDocument();
    // Angka baris sudah termasuk sub-kategori (2 langsung + 1 di anak).
    expect(within(pohon).getByText('3 objek')).toBeInTheDocument();
    // Sub-kategori tertutup sampai dibuka.
    expect(within(pohon).queryByText('Faktur Servis')).not.toBeInTheDocument();

    expect(screen.getByRole('heading', { name: 'Sumber data' })).toBeInTheDocument();
    expect(screen.getByText('DB Utama')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Petakan 4 objek' })).toBeInTheDocument();
    expect(screen.getByText('Perlu dipetakan')).toBeInTheDocument();
    expect(screen.getByText('Siap diaktifkan')).toBeInTheDocument();
    expect(screen.getByText('Aturan kategori aktif')).toBeInTheDocument();
    expect(screen.getByText('2 dari 3 sumber masih perlu tindakan.')).toBeInTheDocument();
  });

  it('menampilkan kerangka memuat selagi permintaan berjalan', async () => {
    let lepas;
    const tahan = new Promise((r) => { lepas = r; });
    server.use(
      http.get(`${API}/admin/kategori`, async () => { await tahan; return HttpResponse.json(POHON); }),
      http.get(`${API}/admin/kategori/sumber`, async () => { await tahan; return HttpResponse.json(SUMBER); }),
    );
    tampilkan();
    expect(await screen.findByText('Memuat katalog kategori…')).toBeInTheDocument();
    expect(screen.queryByRole('tree')).not.toBeInTheDocument();
    lepas();
    expect(await screen.findByRole('tree', { name: 'Katalog kategori' })).toBeInTheDocument();
    expect(screen.queryByText('Memuat katalog kategori…')).not.toBeInTheDocument();
  });

  it('menampilkan galat server dengan pesan dari backend dan memulihkan lewat Coba lagi', async () => {
    server.use(
      http.get(`${API}/admin/kategori`, () => HttpResponse.json({ detail: 'Basis data sibuk.' }, { status: 500 })),
      http.get(`${API}/admin/kategori/sumber`, () => HttpResponse.json(SUMBER)),
    );
    const { pengguna } = tampilkan();
    const galat = await screen.findByRole('alert');
    expect(within(galat).getByText('Katalog kategori belum bisa dimuat')).toBeInTheDocument();
    expect(within(galat).getByText('Basis data sibuk.')).toBeInTheDocument();
    expect(screen.queryByRole('tree')).not.toBeInTheDocument();

    pasangData();
    await pengguna.click(within(galat).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByRole('tree', { name: 'Katalog kategori' })).toBeInTheDocument();
    expect(screen.queryByText('Katalog kategori belum bisa dimuat')).not.toBeInTheDocument();
  });

  it('memakai pesan bawaan bila galat server tanpa detail', async () => {
    server.use(
      http.get(`${API}/admin/kategori`, () => new HttpResponse(null, { status: 500 })),
      http.get(`${API}/admin/kategori/sumber`, () => HttpResponse.json(SUMBER)),
    );
    tampilkan();
    expect(await screen.findByText('Katalog kategori gagal dimuat.')).toBeInTheDocument();
  });

  it('menampilkan keadaan kosong bila belum ada kategori dan sumber', async () => {
    pasangData({ pohon: { items: [] }, sumber: { items: [] } });
    tampilkan();
    expect(await screen.findByText('Belum ada kategori.')).toBeInTheDocument();
    expect(screen.getByText('Belum ada sumber data terdaftar.')).toBeInTheDocument();
  });
});

describe('KategoriTab: panduan AlurAkses', () => {
  it('tertutup secara bawaan, terbuka saat diklik, dan pilihannya diingat', async () => {
    pasangData();
    const { pengguna, unmount } = tampilkan();
    const tombol = await screen.findByRole('button', { name: 'Cara memakai halaman ini' });
    expect(tombol).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('Susun kategori')).not.toBeInTheDocument();
    // Rantai akses selalu tampil; halaman ini ditandai "Anda di sini".
    expect(screen.getByLabelText('Alur akses data')).toBeInTheDocument();
    expect(screen.getByText('Anda di sini')).toBeInTheDocument();

    await pengguna.click(tombol);
    expect(tombol).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('Susun kategori')).toBeInTheDocument();
    expect(screen.getByText('Petakan objek')).toBeInTheDocument();
    expect(window.localStorage.getItem('alur-akses:kategori')).toBe('buka');

    // Dimuat ulang: pilihan admin diingat.
    unmount();
    tampilkan();
    expect(await screen.findByRole('button', { name: 'Cara memakai halaman ini' })).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('Susun kategori')).toBeInTheDocument();
  });

  it('simpul rantai menjadi tautan ke halaman terkait', async () => {
    pasangData();
    tampilkan();
    await screen.findByRole('tree');
    expect(screen.getByRole('link', { name: /Katalog Data/ })).toHaveAttribute('href', '/admin/katalog-data');
    expect(screen.getByRole('link', { name: /Role/ })).toHaveAttribute('href', '/admin/role-perusahaan');
    expect(screen.getByRole('link', { name: /Pengguna/ })).toHaveAttribute('href', '/admin/pengguna');
  });
});

describe('KategoriTab: pohon kategori', () => {
  it('mencari kategori membuka induk dan menyaring baris', async () => {
    pasangData();
    const { pengguna } = tampilkan();
    await screen.findByRole('tree');
    await pengguna.type(screen.getByRole('textbox', { name: 'Cari kategori' }), 'faktur');
    expect(await screen.findByText('Faktur Servis')).toBeInTheDocument();
    expect(screen.getByText('Servis & Bengkel')).toBeInTheDocument();
    expect(screen.queryByText('Penjualan Unit')).not.toBeInTheDocument();

    await pengguna.clear(screen.getByRole('textbox', { name: 'Cari kategori' }));
    await pengguna.type(screen.getByRole('textbox', { name: 'Cari kategori' }), 'tidak-ada');
    expect(await screen.findByText('Tidak ada kategori yang cocok.')).toBeInTheDocument();
  });

  it('panah kanan membuka sub-kategori dan panah kiri menutupnya', async () => {
    pasangData();
    const { pengguna } = tampilkan();
    const induk = (await screen.findByText('Servis & Bengkel')).closest('[role="treeitem"]');
    induk.focus();
    await pengguna.keyboard('{ArrowRight}');
    expect(await screen.findByText('Faktur Servis')).toBeInTheDocument();
    expect(induk).toHaveAttribute('aria-expanded', 'true');
    induk.focus();
    await pengguna.keyboard('{ArrowLeft}');
    await waitFor(() => expect(screen.queryByText('Faktur Servis')).not.toBeInTheDocument());
  });
});

describe('KategoriTab: tambah kategori', () => {
  it('tombol X dan Batal menutup modal tanpa mengirim apa pun', async () => {
    pasangData();
    const catatan = rekam('post', '/admin/kategori', { id: 99 });
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Tambah kategori' }));
    const modal = await screen.findByRole('dialog', { name: 'Tambah kategori' });
    await pengguna.type(within(modal).getByLabelText('Nama tampilan'), 'Draf');
    await pengguna.click(within(modal).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Tambah kategori');

    await pengguna.click(screen.getByRole('button', { name: 'Tambah kategori' }));
    const lagi = await screen.findByRole('dialog', { name: 'Tambah kategori' });
    // Isian dari pembukaan sebelumnya sudah dibersihkan.
    expect(within(lagi).getByLabelText('Nama tampilan')).toHaveValue('');
    await pengguna.click(within(lagi).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Tambah kategori');
    expect(catatan).toHaveLength(0);
  });

  it('tombol Tambah nonaktif sampai nama diisi, lalu mengirim POST dengan badan yang benar', async () => {
    const cacah = pasangData();
    const catatan = rekam('post', '/admin/kategori', { id: 99 });
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Tambah kategori' }));
    const modal = await screen.findByRole('dialog', { name: 'Tambah kategori' });
    const kirim = within(modal).getByRole('button', { name: 'Tambah' });
    expect(kirim).toBeDisabled();

    await pengguna.type(within(modal).getByLabelText('Nama tampilan'), '  SPK & Pesanan  ');
    // Pratinjau kode usulan tampil selama kode jalur dikosongkan.
    expect(within(modal).getByText(/^Kode tersimpan:/)).toBeInTheDocument();
    await pengguna.type(within(modal).getByLabelText('Kode jalur (opsional)'), 'unit/spk');
    expect(within(modal).getByText('Kode tersimpan: unit/spk')).toBeInTheDocument();
    expect(kirim).toBeEnabled();

    // Induk dipilih lewat pemilih data (modal bertumpuk): kategori "Penjualan Unit".
    await pengguna.click(within(modal).getByRole('button', { name: 'Induk: (akar)' }));
    const daftar = await screen.findByRole('listbox', { name: 'Pilih kategori induk' });
    await pengguna.click(within(daftar).getByRole('option', { name: /Penjualan Unit/ }));
    expect(await within(modal).findByRole('button', { name: 'Induk: Penjualan Unit' })).toBeInTheDocument();

    const sebelum = cacah.kategori;
    await pengguna.click(kirim);
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/kategori');
    expect(catatan[0].badan).toEqual({ nama: 'SPK & Pesanan', kode: 'unit/spk', parent_id: 3 });
    expect(catatan[0].csrf).toBe('csrf-uji');
    await tutupSelesai('Tambah kategori');
    expect(await screen.findByText('Kategori ditambahkan.')).toBeInTheDocument();
    // Pohon dimuat ulang setelah simpan.
    expect(cacah.kategori).toBeGreaterThan(sebelum);
  });

  it('tombol "Tambah sub-kategori" mengisi induk dan mengirim kode null bila kode dikosongkan', async () => {
    pasangData();
    const catatan = rekam('post', '/admin/kategori', { id: 100 });
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Tambah sub-kategori di Servis & Bengkel' }));
    const modal = await screen.findByRole('dialog', { name: 'Tambah kategori' });
    expect(within(modal).getByRole('button', { name: 'Induk: Servis & Bengkel' })).toBeInTheDocument();
    await pengguna.type(within(modal).getByLabelText('Nama tampilan'), 'Garansi');
    await pengguna.click(within(modal).getByRole('button', { name: 'Tambah' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].badan).toEqual({ nama: 'Garansi', kode: null, parent_id: 1 });
  });

  it('galat dari server ditampilkan sebagai notifikasi dan modal tetap terbuka', async () => {
    pasangData();
    server.use(http.post(`${API}/admin/kategori`, () => HttpResponse.json({ detail: 'Kode sudah dipakai.' }, { status: 409 })));
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Tambah kategori' }));
    const modal = await screen.findByRole('dialog', { name: 'Tambah kategori' });
    await pengguna.type(within(modal).getByLabelText('Nama tampilan'), 'Servis');
    await pengguna.click(within(modal).getByRole('button', { name: 'Tambah' }));
    expect(await screen.findByText('Kode sudah dipakai.')).toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Tambah kategori' })).toBeInTheDocument();
  });
});

describe('KategoriTab: ubah nama kategori', () => {
  it('X dan Batal menutup tanpa PUT', async () => {
    pasangData();
    const catatan = rekam('put', '/admin/kategori/1', {});
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Ubah Servis & Bengkel' }));
    const modal = await screen.findByRole('dialog', { name: 'Ubah nama kategori' });
    expect(within(modal).getByLabelText('Nama tampilan')).toHaveValue('Servis & Bengkel');
    await pengguna.click(within(modal).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Ubah nama kategori');

    await pengguna.click(screen.getByRole('button', { name: 'Ubah Servis & Bengkel' }));
    const lagi = await screen.findByRole('dialog', { name: 'Ubah nama kategori' });
    await pengguna.click(within(lagi).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Ubah nama kategori');
    expect(catatan).toHaveLength(0);
  });

  it('Simpan mengirim PUT ke id yang benar dengan nama yang sudah dipangkas', async () => {
    pasangData();
    const catatan = rekam('put', '/admin/kategori/1', {});
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Ubah Servis & Bengkel' }));
    const modal = await screen.findByRole('dialog', { name: 'Ubah nama kategori' });
    const isian = within(modal).getByLabelText('Nama tampilan');
    await pengguna.clear(isian);
    expect(within(modal).getByRole('button', { name: 'Simpan' })).toBeDisabled();
    await pengguna.type(isian, ' Servis Berkala ');
    await pengguna.click(within(modal).getByRole('button', { name: 'Simpan' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/kategori/1');
    expect(catatan[0].badan).toEqual({ nama: 'Servis Berkala' });
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Nama kategori diperbarui.')).toBeInTheDocument();
    await tutupSelesai('Ubah nama kategori');
  });

  it('Escape menutup modal ubah nama', async () => {
    pasangData();
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Ubah Penjualan Unit' }));
    await screen.findByRole('dialog', { name: 'Ubah nama kategori' });
    await pengguna.keyboard('{Escape}');
    await tutupSelesai('Ubah nama kategori');
  });
});

describe('KategoriTab: hapus kategori', () => {
  it('X dan Batal pada konfirmasi tidak mengirim apa pun; konfirmasi mengirim DELETE ke path yang benar', async () => {
    const cacah = pasangData();
    const catatan = rekam('delete', '/admin/kategori/3', { ok: true });
    const { pengguna } = tampilkan();
    const hapus = await screen.findByRole('button', { name: 'Hapus Penjualan Unit' });

    await pengguna.click(hapus);
    const dialog = await screen.findByRole('dialog', { name: 'Hapus kategori' });
    expect(within(dialog).getByText(/"Penjualan Unit" hanya bisa dihapus bila tidak punya sub-kategori/)).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tutupSelesai('Hapus kategori');

    await pengguna.click(hapus);
    const kedua = await screen.findByRole('dialog', { name: 'Hapus kategori' });
    await pengguna.click(within(kedua).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Hapus kategori');
    expect(catatan).toHaveLength(0);

    const sebelum = cacah.kategori;
    await pengguna.click(hapus);
    const ketiga = await screen.findByRole('dialog', { name: 'Hapus kategori' });
    await pengguna.click(within(ketiga).getByRole('button', { name: 'Hapus kategori' }));
    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/kategori/3');
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Kategori dihapus.')).toBeInTheDocument();
    expect(cacah.kategori).toBeGreaterThan(sebelum);
  });

  it('galat server saat menghapus ditampilkan dan tidak mengubah pohon', async () => {
    pasangData();
    server.use(http.delete(`${API}/admin/kategori/1`, () => HttpResponse.json({ detail: 'Kategori masih punya sub-kategori.' }, { status: 409 })));
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Hapus Servis & Bengkel' }));
    const dialog = await screen.findByRole('dialog', { name: 'Hapus kategori' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Hapus kategori' }));
    expect(await screen.findByText('Kategori masih punya sub-kategori.')).toBeInTheDocument();
    expect(screen.getByText('Servis & Bengkel')).toBeInTheDocument();
  });
});

describe('KategoriTab: sumber data dan pemetaan', () => {
  const KATALOG = {
    total: 2, belum: 2,
    items: [
      { tipe: 'tabel', tabel: 'untt_servis', kategori_kode: [], jumlah_kolom: 12 },
      { tipe: 'view', tabel: 'v_stok', kategori_kode: ['unit'], jumlah_kolom: 5 },
    ],
  };

  function pasangKatalog(balasan = KATALOG) {
    const permintaan = [];
    server.use(http.get(`${API}/admin/kategori/sumber/7/katalog`, ({ request }) => {
      permintaan.push(Object.fromEntries(new URL(request.url).searchParams));
      return HttpResponse.json(balasan);
    }));
    return permintaan;
  }

  it('membuka detail sumber, memuat objek yang belum berkategori, dan menutupnya lewat X', async () => {
    pasangData();
    const permintaan = pasangKatalog();
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Petakan 4 objek' }));
    const modal = await screen.findByRole('dialog', { name: 'Objek di sumber data' });
    expect(await within(modal).findByText('untt_servis')).toBeInTheDocument();
    expect(within(modal).getByText('belum')).toBeInTheDocument();
    expect(within(modal).getByText('2 objek · 2 belum')).toBeInTheDocument();
    expect(permintaan[0]).toMatchObject({ limit: '100', offset: '0', hanya_belum: 'true' });

    await pengguna.click(within(modal).getByRole('button', { name: 'Tutup detail sumber' }));
    await tutupSelesai('Objek di sumber data');
  });

  it('menampilkan galat panel dan memulihkannya lewat Coba lagi', async () => {
    pasangData();
    server.use(http.get(`${API}/admin/kategori/sumber/7/katalog`, () => HttpResponse.json({ detail: 'Katalog tidak tersedia.' }, { status: 500 })));
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Petakan 4 objek' }));
    const modal = await screen.findByRole('dialog', { name: 'Objek di sumber data' });
    expect(await within(modal).findByText('Katalog tidak tersedia.')).toBeInTheDocument();

    pasangKatalog();
    await pengguna.click(within(modal).getByRole('button', { name: 'Coba lagi' }));
    // Muat ulang membongkar halaman ke kerangka lalu memasangnya lagi, jadi modal dicari ulang tiap percobaan.
    await waitFor(() => expect(within(screen.getByRole('dialog', { name: 'Objek di sumber data' })).getByText('untt_servis')).toBeInTheDocument());
    expect(screen.queryByText('Katalog tidak tersedia.')).not.toBeInTheDocument();
  });

  it('menampilkan keadaan kosong bila semua objek sudah dipetakan', async () => {
    pasangData();
    pasangKatalog({ total: 0, belum: 0, items: [] });
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Petakan 4 objek' }));
    const modal = await screen.findByRole('dialog', { name: 'Objek di sumber data' });
    expect(await within(modal).findByText('Semua objek sudah dipetakan pada sumber ini.')).toBeInTheDocument();
  });

  it('memetakan objek terpilih: POST dengan kategori tujuan, objek, dan ganti=false', async () => {
    pasangData();
    pasangKatalog();
    const catatan = rekam('post', '/admin/kategori/sumber/7/pemetaan', { masuk: 1 });
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Petakan 4 objek' }));
    const modal = await screen.findByRole('dialog', { name: 'Objek di sumber data' });
    await pengguna.click(await within(modal).findByRole('checkbox', { name: 'Pilih untt_servis' }));
    expect(within(modal).getByText('1 objek dipilih')).toBeInTheDocument();

    // Tanpa kategori tujuan tidak ada permintaan.
    const petakan = within(modal).getByRole('button', { name: 'Petakan terpilih' });
    expect(petakan).toBeDisabled();
    await pengguna.selectOptions(within(modal).getByRole('combobox', { name: 'Kategori tujuan' }), '2');
    await pengguna.click(petakan);

    await waitFor(() => expect(catatan).toHaveLength(1));
    expect(catatan[0].url.pathname).toBe('/admin/kategori/sumber/7/pemetaan');
    expect(catatan[0].badan).toEqual({
      kategori_id: 2,
      objek: [{ tipe: 'tabel', tabel: 'untt_servis', kolom: null }],
      ganti: false,
    });
    expect(catatan[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('1 objek dipetakan.')).toBeInTheDocument();
    // Pilihan dibersihkan setelah berhasil.
    await waitFor(() => expect(screen.queryByText('1 objek dipilih')).not.toBeInTheDocument());
  });

  it('"Pilih semua di halaman" memilih seluruh baris', async () => {
    pasangData();
    pasangKatalog();
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Petakan 4 objek' }));
    const modal = await screen.findByRole('dialog', { name: 'Objek di sumber data' });
    await pengguna.click(await within(modal).findByRole('checkbox', { name: 'Pilih semua di halaman' }));
    expect(within(modal).getByText('2 objek dipilih')).toBeInTheDocument();
    await pengguna.click(within(modal).getByRole('button', { name: 'Bersihkan' }));
    expect(within(modal).queryByText('2 objek dipilih')).not.toBeInTheDocument();
  });

  it('sumber yang sudah tuntas dibuka di daftar berkategori; Lepas meminta konfirmasi lalu DELETE, dan Urungkan memetakan kembali', async () => {
    pasangData();
    let muatObjek = 0;
    server.use(http.get(`${API}/admin/kategori/sumber/8/objek`, () => { muatObjek += 1; return HttpResponse.json({
      total: 1,
      items: [{ objek_tipe: 'tabel', objek_tabel: 'untt_faktur', objek_kolom: null, kategori_id: 2, kategori_kode: 'servis/faktur' }],
    }); }));
    const lepasan = rekam('delete', '/admin/kategori/sumber/8/pemetaan', { dilepas: 1 });
    const petakan = rekam('post', '/admin/kategori/sumber/8/pemetaan', { masuk: 1 });
    const { pengguna } = tampilkan();

    const barisSumber = (await screen.findByText('DB Siap')).closest('li');
    await pengguna.click(within(barisSumber).getByRole('button', { name: 'Lihat objek' }));
    const modal = await screen.findByRole('dialog', { name: 'Objek di sumber data' });
    expect(await within(modal).findByText('untt_faktur')).toBeInTheDocument();

    // Batal pada konfirmasi tidak mengirim apa pun.
    await pengguna.click(within(modal).getByRole('button', { name: 'Lepas untt_faktur' }));
    const tanya = await screen.findByRole('dialog', { name: 'Lepas pemetaan' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Lepas pemetaan');
    expect(lepasan).toHaveLength(0);

    await pengguna.click(within(modal).getByRole('button', { name: 'Lepas untt_faktur' }));
    const ya = await screen.findByRole('dialog', { name: 'Lepas pemetaan' });
    await pengguna.click(within(ya).getByRole('button', { name: 'Lepas pemetaan' }));
    await waitFor(() => expect(lepasan).toHaveLength(1));
    expect(lepasan[0].url.pathname).toBe('/admin/kategori/sumber/8/pemetaan');
    expect(lepasan[0].badan).toEqual({ objek: [{ tipe: 'tabel', tabel: 'untt_faktur', kolom: null, kategori_id: 2 }] });
    expect(lepasan[0].csrf).toBe('csrf-uji');

    // Pelepasan memuat ulang halaman (modal dipasang ulang); tunggu daftar dimuat lagi sebelum mengurungkan.
    await waitFor(() => expect(muatObjek).toBeGreaterThanOrEqual(2));
    const urungkan = await screen.findByRole('button', { name: /Urungkan/ });
    await waitFor(() => expect(urungkan).toBeEnabled());
    await pengguna.click(urungkan);
    await waitFor(() => expect(petakan).toHaveLength(1));
    expect(petakan[0].badan).toEqual({
      kategori_id: 2, objek: [{ tipe: 'tabel', tabel: 'untt_faktur', kolom: null }], ganti: false,
    });
    expect(await screen.findByText('Pemetaan dikembalikan.')).toBeInTheDocument();
  });

  it('ikon corong di pohon membuka sumber dengan filter kategori (termasuk sub-kategori)', async () => {
    pasangData();
    const permintaan = [];
    server.use(http.get(`${API}/admin/kategori/sumber/9/objek`, ({ request }) => {
      permintaan.push(Object.fromEntries(new URL(request.url).searchParams));
      return HttpResponse.json({ total: 0, items: [] });
    }));
    const { pengguna } = tampilkan();
    await pengguna.click(await screen.findByRole('button', { name: 'Lihat objek kategori Servis & Bengkel' }));
    const modal = await screen.findByRole('dialog', { name: 'Objek di sumber data' });
    expect(await within(modal).findByText(/Objek di kategori/)).toBeInTheDocument();
    await waitFor(() => expect(permintaan.length).toBeGreaterThan(0));
    expect(permintaan[0].kategori_ids).toBe('1,2');
  });
});

describe('KategoriTab: tinjau dampak aktivasi', () => {
  const PRATINJAU = {
    ringkas: { role: 2, pengguna: 5, ditutup: 3 },
    cabang: [{ code: 'JKT', name: 'Jakarta' }],
    items: [
      { role: 'sales', pengguna: 3, lama_jumlah: 10, kategori_jumlah: 0, ditutup_total: 2, ditutup: ['untt_a', 'untt_b'] },
      { role: 'servis', pengguna: 2, lama_jumlah: 5, kategori_jumlah: 4, ditutup_total: 1, ditutup: ['untt_c'] },
    ],
  };

  function pasangPratinjau() {
    const permintaan = [];
    server.use(http.get(`${API}/admin/kategori/sumber/8/pratinjau-aktivasi`, async ({ request }) => {
      permintaan.push(Object.fromEntries(new URL(request.url).searchParams));
      // Lebih lambat dari animasi tutup modal (180 ms): tes tidak boleh bergantung pada modal yang sedang memudar.
      await delay(300);
      return HttpResponse.json(PRATINJAU);
    }));
    return permintaan;
  }

  async function bukaPratinjau(pengguna) {
    const baris = (await screen.findByText('DB Siap')).closest('li');
    await pengguna.click(within(baris).getByRole('button', { name: 'Tinjau dampak & aktifkan' }));
    // Dialog ini tidak punya nama aksesibel (lihat laporan), jadi dicari lewat judulnya. Judul hanya ada di dialog yang
    // benar-benar baru, bukan di cangkang kosong modal sebelumnya yang masih memudar.
    const judul = await screen.findByText('Pratinjau aktivasi · DB Siap');
    return judul.closest('[role="dialog"]');
  }

  it('menampilkan dampak per role dan peringatan, lalu X dan Batal menutup tanpa PUT', async () => {
    pasangData();
    pasangPratinjau();
    const mode = rekam('put', '/admin/kategori/sumber/8/mode', {});
    const { pengguna } = tampilkan();
    const modal = await bukaPratinjau(pengguna);
    const tabel = within(modal).getAllByRole('table')[0];
    expect(within(tabel).getByText('sales')).toBeInTheDocument();
    expect(within(tabel).getByText('servis')).toBeInTheDocument();
    expect(within(modal).getByText('role tanpa grant')).toBeInTheDocument();
    // Satu role bergrant kosong: peringatan "semua role kehilangan akses" tidak muncul.
    expect(within(modal).queryByText(/Belum ada satu pun kategori yang diberikan ke role/)).not.toBeInTheDocument();

    await pengguna.click(within(modal).getByRole('button', { name: 'Tutup pratinjau' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    const modal2 = await bukaPratinjau(pengguna);
    await pengguna.click(within(modal2).getByRole('button', { name: 'Batal' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(mode).toHaveLength(0);
  });

  it('Aktifkan sekarang baru bisa setelah pernyataan dicentang, lalu PUT mode kategori', async () => {
    const cacah = pasangData();
    pasangPratinjau();
    const mode = rekam('put', '/admin/kategori/sumber/8/mode', { mode: 'kategori' });
    const { pengguna } = tampilkan();
    const modal = await bukaPratinjau(pengguna);
    const aktifkan = within(modal).getByRole('button', { name: 'Aktifkan sekarang' });
    expect(aktifkan).toBeDisabled();
    expect(within(modal).getByText('Langkah 1 dari 2: baca pratinjau, lalu centang pernyataan.')).toBeInTheDocument();

    await pengguna.click(within(modal).getByRole('checkbox', { name: /Saya paham aktivasi ini berlaku langsung/ }));
    expect(aktifkan).toBeEnabled();
    expect(within(modal).getByText('Langkah 2 dari 2 siap.')).toBeInTheDocument();
    const sebelum = cacah.sumber;
    await pengguna.click(aktifkan);

    await waitFor(() => expect(mode).toHaveLength(1));
    expect(mode[0].url.pathname).toBe('/admin/kategori/sumber/8/mode');
    expect(mode[0].badan).toEqual({ mode: 'kategori' });
    expect(mode[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Sumber kini memakai izin kategori.')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(cacah.sumber).toBeGreaterThan(sebelum);
  });

  it('memilih cabang memuat ulang pratinjau dengan branch_code', async () => {
    pasangData();
    const permintaan = pasangPratinjau();
    const { pengguna } = tampilkan();
    const modal = await bukaPratinjau(pengguna);
    expect(permintaan[0]).toEqual({});
    await pengguna.click(within(modal).getByRole('button', { name: /^Cabang untuk pratinjau:/ }));
    const daftar = await screen.findByRole('listbox', { name: 'Pilih cabang untuk pratinjau' });
    await pengguna.click(within(daftar).getByRole('option', { name: /Jakarta/ }));
    await waitFor(() => expect(permintaan).toHaveLength(2));
    expect(permintaan[1]).toEqual({ branch_code: 'JKT' });
    expect(await within(modal).findByText('Angka di bawah hanya untuk cabang ini.')).toBeInTheDocument();
  });

  it('memperingatkan bila tidak ada role yang diberi kategori', async () => {
    pasangData();
    server.use(http.get(`${API}/admin/kategori/sumber/8/pratinjau-aktivasi`, () => HttpResponse.json({
      ringkas: { role: 1, pengguna: 1, ditutup: 9 }, cabang: [],
      items: [{ role: 'sales', pengguna: 1, lama_jumlah: 3, kategori_jumlah: 0, ditutup_total: 9, ditutup: [] }],
    })));
    const { pengguna } = tampilkan();
    const modal = await bukaPratinjau(pengguna);
    expect(within(modal).getByText(/Belum ada satu pun kategori yang diberikan ke role/)).toBeInTheDocument();
  });

  it('galat pratinjau menampilkan notifikasi dan tidak membuka modal', async () => {
    pasangData();
    server.use(http.get(`${API}/admin/kategori/sumber/8/pratinjau-aktivasi`, () => HttpResponse.json({ detail: 'Pratinjau ditolak.' }, { status: 500 })));
    const { pengguna } = tampilkan();
    const baris = (await screen.findByText('DB Siap')).closest('li');
    await pengguna.click(within(baris).getByRole('button', { name: 'Tinjau dampak & aktifkan' }));
    expect(await screen.findByText('Pratinjau ditolak.')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('"Kembali ke aturan lama" meminta konfirmasi lalu PUT mode lama', async () => {
    pasangData();
    const mode = rekam('put', '/admin/kategori/sumber/9/mode', {});
    const { pengguna } = tampilkan();
    const baris = (await screen.findByText('DB Aktif')).closest('li');
    await pengguna.click(within(baris).getByRole('button', { name: 'Kembali ke aturan lama' }));
    const dialog = await screen.findByRole('dialog', { name: 'Kembalikan ke izin lama' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tutupSelesai('Kembalikan ke izin lama');
    expect(mode).toHaveLength(0);

    await pengguna.click(within(baris).getByRole('button', { name: 'Kembali ke aturan lama' }));
    const ya = await screen.findByRole('dialog', { name: 'Kembalikan ke izin lama' });
    await pengguna.click(within(ya).getByRole('button', { name: 'Kembalikan ke lama' }));
    await waitFor(() => expect(mode).toHaveLength(1));
    expect(mode[0].badan).toEqual({ mode: 'lama' });
    expect(await screen.findByText('Sumber kembali memakai izin lama.')).toBeInTheDocument();
  });
});
