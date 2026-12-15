// Tes halaman Knowledge Base (KnowledgeBaseTab + kb/*: editor KB per tenant, KB global, glosarium perusahaan).
// Editor KB bekerja pada rancangan di memori; hanya "Simpan perubahan" yang menulis ke server (validasi lalu PUT).
// Navigasi antar-tab/Back saat ada rancangan diuji lewat AdminLayout di AdminNavigasiKb.spec.jsx.
import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within, fireEvent } from '@testing-library/react';
import KnowledgeBaseTab from '../../../src/components/Admin/KnowledgeBaseTab';
import { server, http, HttpResponse, API } from '../server.js';
import { renderAdmin, ambil, tahan, galat500, tulis } from './bantuAdmin.jsx';

vi.setConfig({ testTimeout: 20000 });

const TENANTS = { tenants: [{ branch_code: 'KB_GUARD', branch_name: 'KB Guard', db_engine: 'postgresql', db_name_label: 'DB Guard' }] };
const KB_AWAL = {
  glossary: [
    { istilah: 'Omzet', arti: 'Total penjualan bersih per periode.' },
    { istilah: 'Kunjungan', arti: 'Jumlah unit masuk bengkel.' },
  ],
  catatan_kolom: { 'penjualan.tgl_invoice': 'Pakai tanggal invoice untuk omzet.' },
};

function pasangDunia({ tenants = TENANTS, kb = KB_AWAL, sumber = 'tersimpan' } = {}) {
  const dunia = { tenants, kb, sumber };
  ambil('/admin/tenants', () => dunia.tenants);
  ambil('/admin/tenants/KB_GUARD/knowledge-base', () => ({ branch_code: 'KB_GUARD', knowledge_base: dunia.kb, sumber: dunia.sumber }));
  const validasi = tulis('post', '/admin/tenants/KB_GUARD/knowledge-base/validate', () => ({ ok: true, errors: [] }));
  const simpan = tulis('put', '/admin/tenants/KB_GUARD/knowledge-base', (badan) => ({ branch_code: 'KB_GUARD', knowledge_base: badan, sumber: 'tersimpan' }));
  return { dunia, validasi, simpan };
}

const tungguDialogTutup = async () => { await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument()); };
const bukaTambah = async (pengguna) => {
  await pengguna.click(await screen.findByRole('button', { name: 'Tambah entri' }));
  return screen.findByRole('dialog', { name: /Tambah definisi/ });
};
const isiDefinisi = async (pengguna, dialog, istilah, arti) => {
  await pengguna.type(within(dialog).getByLabelText(/Istilah atau nama metrik/), istilah);
  await pengguna.type(within(dialog).getByLabelText(/Definisi & perhitungan/), arti);
};

describe('KnowledgeBaseTab: memuat dan keadaan halaman', () => {
  it('menampilkan editor KB cabang pertama dengan entri, jumlah per bagian, dan status tersimpan', async () => {
    pasangDunia();
    renderAdmin(<KnowledgeBaseTab />);

    expect(await screen.findByRole('heading', { name: 'Pengetahuan cabang' })).toBeInTheDocument();
    expect(screen.getByText(/KB_GUARD/, { selector: 'p.kb-eyebrow' })).toHaveTextContent('PostgreSQL');
    expect(screen.getByText('Omzet')).toBeInTheDocument();
    expect(screen.getByText('Total penjualan bersih per periode.')).toBeInTheDocument();
    expect(screen.getByText('Kunjungan')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Definisi & metrik 2' })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('button', { name: 'Catatan kolom 1' })).toBeInTheDocument();
    expect(screen.getByText(/3 entri dalam 6 bagian/)).toBeInTheDocument();
    expect(screen.getByText('Sesuai data tersimpan')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pilih cabang: KB_GUARD' })).toBeInTheDocument();
  });

  it('menampilkan kerangka saat daftar cabang dimuat, lalu kerangka saat isi KB dimuat', async () => {
    pasangDunia();
    const lepasTenant = tahan('get', '/admin/tenants', TENANTS);
    const lepasKb = tahan('get', '/admin/tenants/KB_GUARD/knowledge-base', { branch_code: 'KB_GUARD', knowledge_base: KB_AWAL, sumber: 'tersimpan' });
    renderAdmin(<KnowledgeBaseTab />);

    expect(screen.getByRole('status')).toHaveTextContent('Memuat daftar cabang…');
    lepasTenant();
    expect(await screen.findByText('Memuat pengetahuan KB_GUARD…')).toBeInTheDocument();
    expect(screen.queryByText('Omzet')).not.toBeInTheDocument();
    lepasKb();
    expect(await screen.findByText('Omzet')).toBeInTheDocument();
  });

  it('galat daftar cabang menampilkan pesan galat (bukan "belum ada tenant") dan "Coba lagi" berhasil', async () => {
    pasangDunia();
    galat500('get', '/admin/tenants');
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);

    const peringatan = await screen.findByRole('alert');
    expect(peringatan).toHaveTextContent('Daftar cabang belum berhasil dimuat');
    expect(screen.queryByText(/Belum ada tenant terhubung/)).not.toBeInTheDocument();

    ambil('/admin/tenants', TENANTS);
    await pengguna.click(screen.getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByRole('heading', { name: 'Pengetahuan cabang' })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('galat memuat isi KB menampilkan pesan server dan "Coba lagi" memuat ulang', async () => {
    pasangDunia();
    galat500('get', '/admin/tenants/KB_GUARD/knowledge-base', 'Skema KB rusak');
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);

    const peringatan = await screen.findByRole('alert');
    expect(peringatan).toHaveTextContent('KB belum dapat dimuat');
    expect(peringatan).toHaveTextContent('Skema KB rusak');

    ambil('/admin/tenants/KB_GUARD/knowledge-base', { branch_code: 'KB_GUARD', knowledge_base: KB_AWAL, sumber: 'tersimpan' });
    await pengguna.click(within(peringatan).getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('Omzet')).toBeInTheDocument();
  });

  it('keadaan kosong: tanpa tenant diarahkan ke menu Database & Tenant', async () => {
    pasangDunia({ tenants: { tenants: [] } });
    renderAdmin(<KnowledgeBaseTab />);

    expect(await screen.findByText(/Belum ada tenant terhubung/)).toBeInTheDocument();
  });

  it('keadaan kosong: KB cabang tanpa isi mengajak menambah entri pertama dan menyatakan belum ada KB tersimpan', async () => {
    pasangDunia({ kb: {}, sumber: 'default' });
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);

    expect(await screen.findByText('Mulai dari istilah yang sering ditanyakan')).toBeInTheDocument();
    expect(screen.getByText('Belum ada KB tersimpan')).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: /Tambah entri pertama/ }));
    expect(await screen.findByRole('dialog', { name: /Tambah definisi/ })).toBeInTheDocument();
  });

  it('pencarian menyaring entri dan hasil kosong dinyatakan', async () => {
    pasangDunia();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');

    await pengguna.type(screen.getByRole('searchbox', { name: /Cari di Definisi & metrik/ }), 'bengkel');
    await waitFor(() => expect(screen.queryByText('Omzet')).not.toBeInTheDocument());
    expect(screen.getByText('Kunjungan')).toBeInTheDocument();

    await pengguna.clear(screen.getByRole('searchbox'));
    await pengguna.type(screen.getByRole('searchbox'), 'tidak-ada');
    expect(await screen.findByText('Tidak ada entri yang cocok')).toBeInTheDocument();
  });

  it('berpindah bagian menampilkan entri bagian itu dan ringkasan cakupan akses tersimpan', async () => {
    pasangDunia({ kb: { ...KB_AWAL, tabel_diizinkan: ['penjualan'] } });
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');

    await pengguna.click(screen.getByRole('button', { name: 'Catatan kolom 1' }));
    expect(await screen.findByText('penjualan.tgl_invoice')).toBeInTheDocument();
    expect(screen.queryByText('Omzet')).not.toBeInTheDocument();

    await pengguna.click(screen.getByText('Lanjutan'));
    await pengguna.click(screen.getByRole('button', { name: 'Cakupan akses' }));
    expect(await screen.findByText('Cakupan akses tersimpan')).toBeInTheDocument();
    expect(screen.getByText('penjualan')).toBeInTheDocument();
  });
});

describe('KnowledgeBaseTab: menyusun rancangan lalu menyimpan', () => {
  it('menambah definisi lalu menyimpan: validasi dan PUT membawa KB lengkap, status kembali tersimpan', async () => {
    const { validasi, simpan } = pasangDunia();
    const dilaporkan = vi.fn();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab onNavigationStateChange={dilaporkan} />);
    await screen.findByText('Omzet');
    expect(dilaporkan).toHaveBeenLastCalledWith({ dirty: false, busy: false, editing: false });

    const dialog = await bukaTambah(pengguna);
    await waitFor(() => expect(dilaporkan).toHaveBeenLastCalledWith({ dirty: false, busy: false, editing: true }));
    await isiDefinisi(pengguna, dialog, 'Piutang', 'Tagihan yang belum dibayar pelanggan.');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan ke rancangan' }));
    await tungguDialogTutup();

    // Masih rancangan: belum ada permintaan tulis.
    expect(await screen.findByText('Piutang')).toBeInTheDocument();
    expect(screen.getByText('Perubahan belum disimpan')).toBeInTheDocument();
    expect(screen.getByText('1 bagian berubah')).toBeInTheDocument();
    expect(validasi).toHaveLength(0);
    expect(simpan).toHaveLength(0);
    expect(dilaporkan).toHaveBeenLastCalledWith({ dirty: true, busy: false, editing: false });

    await pengguna.click(screen.getByRole('button', { name: 'Simpan perubahan' }));
    expect(await screen.findByText('KB KB_GUARD berhasil disimpan')).toBeInTheDocument();
    const kbBaru = {
      glossary: [...KB_AWAL.glossary, { istilah: 'Piutang', arti: 'Tagihan yang belum dibayar pelanggan.' }],
      catatan_kolom: KB_AWAL.catatan_kolom,
    };
    expect(validasi).toHaveLength(1);
    expect(validasi[0].badan).toEqual(kbBaru);
    expect(simpan).toHaveLength(1);
    expect(simpan[0].badan).toEqual(kbBaru);
    expect(simpan[0].csrf).toBe('csrf-uji');
    expect(await screen.findByText('Sesuai data tersimpan')).toBeInTheDocument();
    expect(screen.getByText(/Struktur KB valid/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Simpan perubahan' })).not.toBeInTheDocument();
    expect(dilaporkan).toHaveBeenLastCalledWith({ dirty: false, busy: false, editing: false });
  });

  it('validasi server menolak: galat ditampilkan, PUT tidak dikirim, rancangan tetap ada', async () => {
    const { validasi, simpan } = pasangDunia();
    server.use(http.post(`${API}/admin/tenants/KB_GUARD/knowledge-base/validate`, () => HttpResponse.json({ ok: false, errors: ['Istilah "Piutang" bentrok dengan Katalog'] })));
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');

    const dialog = await bukaTambah(pengguna);
    await isiDefinisi(pengguna, dialog, 'Piutang', 'Tagihan.');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan ke rancangan' }));
    await tungguDialogTutup();
    await pengguna.click(screen.getByRole('button', { name: 'Simpan perubahan' }));

    const peringatan = await screen.findByRole('alert');
    expect(peringatan).toHaveTextContent('Belum dapat diterapkan');
    expect(peringatan).toHaveTextContent('Istilah "Piutang" bentrok dengan Katalog');
    expect(simpan).toHaveLength(0);
    expect(validasi).toHaveLength(0);
    expect(screen.getByText('Piutang')).toBeInTheDocument();
    expect(screen.getByText('Perubahan belum disimpan')).toBeInTheDocument();
  });

  it('galat jaringan saat menyimpan tampil sebagai pesan dan rancangan tidak hilang', async () => {
    pasangDunia();
    galat500('put', '/admin/tenants/KB_GUARD/knowledge-base', 'Disk penuh');
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');

    const dialog = await bukaTambah(pengguna);
    await isiDefinisi(pengguna, dialog, 'Piutang', 'Tagihan.');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan ke rancangan' }));
    await tungguDialogTutup();
    await pengguna.click(screen.getByRole('button', { name: 'Simpan perubahan' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Disk penuh');
    expect(screen.getByText('Piutang')).toBeInTheDocument();
    expect(screen.getByText('Perubahan belum disimpan')).toBeInTheDocument();
  });

  it('dialog entri: isian wajib kosong tidak diterapkan ke rancangan', async () => {
    const { simpan } = pasangDunia();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');

    const dialog = await bukaTambah(pengguna);
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan ke rancangan' }));

    expect(within(dialog).getByLabelText(/Istilah atau nama metrik/)).toBeInvalid();
    expect(screen.getByRole('dialog', { name: /Tambah definisi/ })).toBeInTheDocument();
    expect(screen.getByText('Sesuai data tersimpan')).toBeInTheDocument();
    expect(simpan).toHaveLength(0);
  });

  it('dialog entri: nama tabel.kolom yang sudah ada ditolak dengan pesan di dalam dialog', async () => {
    pasangDunia();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');

    await pengguna.click(screen.getByRole('button', { name: 'Catatan kolom 1' }));
    await pengguna.click(await screen.findByRole('button', { name: 'Tambah entri' }));
    const dialog = await screen.findByRole('dialog', { name: /Tambah catatan kolom/ });
    await pengguna.type(within(dialog).getByLabelText(/Tabel\.kolom/), 'penjualan.tgl_invoice');
    await pengguna.type(within(dialog).getByLabelText(/Catatan penggunaan/), 'Duplikat');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan ke rancangan' }));

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Nama tabel.kolom sudah ada. Edit entri tersebut.');
    expect(screen.getByRole('dialog', { name: /Tambah catatan kolom/ })).toBeInTheDocument();
  });

  it('mengubah entri yang ada: dialog terisi, Terapkan perubahan memperbarui rancangan', async () => {
    const { simpan } = pasangDunia();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');

    await pengguna.click(screen.getByRole('button', { name: 'Edit Omzet' }));
    const dialog = await screen.findByRole('dialog', { name: /Edit definisi/ });
    expect(within(dialog).getByLabelText(/Istilah atau nama metrik/)).toHaveValue('Omzet');
    const arti = within(dialog).getByLabelText(/Definisi & perhitungan/);
    await pengguna.clear(arti);
    await pengguna.type(arti, 'Penjualan bersih setelah retur.');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan ke rancangan' }));
    await tungguDialogTutup();

    expect(await screen.findByText('Penjualan bersih setelah retur.')).toBeInTheDocument();
    expect(screen.queryByText('Total penjualan bersih per periode.')).not.toBeInTheDocument();
    expect(screen.getByText('Perubahan belum disimpan')).toBeInTheDocument();
    expect(simpan).toHaveLength(0);
  });

  it('menghapus entri hanya dari rancangan setelah konfirmasi; "Kembali" tidak mengubah apa pun dan tidak ada permintaan', async () => {
    const { validasi, simpan } = pasangDunia();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');

    await pengguna.click(screen.getByRole('button', { name: 'Hapus Kunjungan' }));
    let tanya = await screen.findByRole('dialog', { name: 'Hapus pengetahuan ini?' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Kembali' }));
    await tungguDialogTutup();
    expect(screen.getByText('Kunjungan')).toBeInTheDocument();
    expect(screen.getByText('Sesuai data tersimpan')).toBeInTheDocument();

    await pengguna.click(screen.getByRole('button', { name: 'Hapus Kunjungan' }));
    tanya = await screen.findByRole('dialog', { name: 'Hapus pengetahuan ini?' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Hapus dari rancangan' }));
    await tungguDialogTutup();

    expect(screen.queryByText('Kunjungan')).not.toBeInTheDocument();
    expect(screen.getByText('Perubahan belum disimpan')).toBeInTheDocument();
    expect(validasi).toHaveLength(0);
    expect(simpan).toHaveLength(0);
  });

  it('"Batalkan perubahan" mengembalikan rancangan ke versi tersimpan setelah konfirmasi', async () => {
    pasangDunia();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');

    await pengguna.click(screen.getByRole('button', { name: 'Hapus Kunjungan' }));
    await pengguna.click(within(await screen.findByRole('dialog', { name: 'Hapus pengetahuan ini?' })).getByRole('button', { name: 'Hapus dari rancangan' }));
    await tungguDialogTutup();
    await pengguna.click(screen.getByRole('button', { name: 'Batalkan perubahan' }));
    await pengguna.click(within(await screen.findByRole('dialog', { name: 'Batalkan perubahan?' })).getByRole('button', { name: 'Batalkan perubahan' }));
    await tungguDialogTutup();

    expect(await screen.findByText('Kunjungan')).toBeInTheDocument();
    expect(screen.getByText('Sesuai data tersimpan')).toBeInTheDocument();
  });

  it('X dan Batal pada dialog entri: tanpa isian menutup langsung, dengan isian meminta konfirmasi; tidak ada permintaan', async () => {
    const { validasi, simpan } = pasangDunia();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');

    let dialog = await bukaTambah(pengguna);
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup editor' }));
    await tungguDialogTutup();

    dialog = await bukaTambah(pengguna);
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();

    dialog = await bukaTambah(pengguna);
    await pengguna.type(within(dialog).getByLabelText(/Istilah atau nama metrik/), 'Setengah');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    const tanya = await screen.findByRole('dialog', { name: 'Batalkan edit entri?' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Kembali' }));
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Batalkan edit entri?' })).not.toBeInTheDocument());
    expect(within(dialog).getByLabelText(/Istilah atau nama metrik/)).toHaveValue('Setengah');

    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup editor' }));
    await pengguna.click(within(await screen.findByRole('dialog', { name: 'Batalkan edit entri?' })).getByRole('button', { name: 'Buang isian' }));
    await tungguDialogTutup();

    expect(screen.queryByText('Setengah')).not.toBeInTheDocument();
    expect(screen.getByText('Sesuai data tersimpan')).toBeInTheDocument();
    expect(validasi).toHaveLength(0);
    expect(simpan).toHaveLength(0);
  });
});

describe('KnowledgeBaseTab: JSON lanjutan', () => {
  async function bukaJson(pengguna) {
    await pengguna.click(screen.getByText('Lanjutan'));
    await pengguna.click(screen.getByRole('button', { name: 'JSON lanjutan' }));
    return screen.findByLabelText('Isi KB lengkap');
  }

  it('JSON tidak valid ditolak sebelum ke server; JSON valid diperiksa server lalu menjadi rancangan', async () => {
    const { validasi, simpan } = pasangDunia();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');
    const area = await bukaJson(pengguna);
    expect(JSON.parse(area.value)).toEqual(KB_AWAL);

    fireEvent.change(area, { target: { value: '{ rusak' } });
    await pengguna.click(screen.getByRole('button', { name: 'Periksa & terapkan JSON' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Belum dapat diterapkan');
    expect(validasi).toHaveLength(0);

    const baru = { glossary: [{ istilah: 'Laba', arti: 'Pendapatan dikurangi biaya.' }] };
    fireEvent.change(area, { target: { value: JSON.stringify(baru) } });
    await pengguna.click(screen.getByRole('button', { name: 'Periksa & terapkan JSON' }));
    await waitFor(() => expect(validasi).toHaveLength(1));
    expect(validasi[0].badan).toEqual(baru);
    expect(await screen.findByText(/Struktur KB valid/)).toBeInTheDocument();
    expect(screen.getByText('Perubahan belum disimpan')).toBeInTheDocument();
    expect(simpan).toHaveLength(0);
  });

  it('berpindah bagian saat JSON belum diterapkan meminta konfirmasi; menolaknya mempertahankan teks', async () => {
    pasangDunia();
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');
    const area = await bukaJson(pengguna);
    fireEvent.change(area, { target: { value: '{}' } });

    await pengguna.click(screen.getByRole('button', { name: 'Catatan kolom 1' }));
    const tanya = await screen.findByRole('dialog', { name: 'Perubahan JSON belum diterapkan' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Kembali' }));
    await tungguDialogTutup();
    expect(screen.getByLabelText('Isi KB lengkap')).toHaveValue('{}');

    await pengguna.click(screen.getByRole('button', { name: 'Catatan kolom 1' }));
    await pengguna.click(within(await screen.findByRole('dialog', { name: 'Perubahan JSON belum diterapkan' })).getByRole('button', { name: 'Buang perubahan JSON' }));
    expect(await screen.findByText('penjualan.tgl_invoice')).toBeInTheDocument();
  });
});

describe('KnowledgeBaseTab: sub-tab dan penjagaan rancangan', () => {
  it('sub-tab KB per Tenant, Glosarium Perusahaan, dan KB Global tersedia; berpindah tanpa rancangan tidak bertanya', async () => {
    pasangDunia();
    ambil('/admin/global-kb/stats', { total: 0, text: 0, example: 0 });
    ambil('/admin/global-kb/items', { items: [], total: 0 });
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');

    expect(screen.getByRole('button', { name: /KB per Tenant/ })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('button', { name: /Glosarium Perusahaan/ })).toBeInTheDocument();
    await pengguna.click(screen.getByRole('button', { name: /^KB Global$/ }));
    expect(await screen.findByText('Global Knowledge Base')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^KB Global$/ })).toHaveAttribute('aria-current', 'page');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('berpindah sub-tab saat ada rancangan meminta konfirmasi: Batal tetap di editor, Tinggalkan membuang rancangan', async () => {
    pasangDunia();
    ambil('/admin/global-kb/stats', { total: 0, text: 0, example: 0 });
    ambil('/admin/global-kb/items', { items: [], total: 0 });
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');
    const dialog = await bukaTambah(pengguna);
    await isiDefinisi(pengguna, dialog, 'Piutang', 'Tagihan.');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Terapkan ke rancangan' }));
    await tungguDialogTutup();

    await pengguna.click(screen.getByRole('button', { name: /^KB Global$/ }));
    let tanya = await screen.findByRole('dialog', { name: 'Rancangan KB belum disimpan' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();
    expect(screen.getByText('Piutang')).toBeInTheDocument();
    expect(screen.queryByText('Global Knowledge Base')).not.toBeInTheDocument();

    await pengguna.click(screen.getByRole('button', { name: /^KB Global$/ }));
    tanya = await screen.findByRole('dialog', { name: 'Rancangan KB belum disimpan' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Tinggalkan rancangan' }));
    expect(await screen.findByText('Global Knowledge Base')).toBeInTheDocument();

    await pengguna.click(screen.getByRole('button', { name: /KB per Tenant/ }));
    expect(await screen.findByText('Omzet')).toBeInTheDocument();
    expect(screen.queryByText('Piutang')).not.toBeInTheDocument();
  });

  it('dialog entri yang terbuka (editing) juga ditanyakan saat berpindah sub-tab', async () => {
    pasangDunia();
    ambil('/admin/global-kb/stats', { total: 0, text: 0, example: 0 });
    ambil('/admin/global-kb/items', { items: [], total: 0 });
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await screen.findByText('Omzet');
    await bukaTambah(pengguna);

    // Dialog modal menutupi halaman di peramban; di jsdom tombol sub-tab tetap bisa diklik langsung.
    fireEvent.click(screen.getByRole('button', { name: /^KB Global$/ }));
    expect(await screen.findByRole('dialog', { name: 'Rancangan KB belum disimpan' })).toBeInTheDocument();
  });
});

describe('KnowledgeBaseTab: KB global', () => {
  const butir = [
    { id: 1, kind: 'text', content: 'Omzet dihitung dari invoice terbit.', question: null, sql_example: null },
    { id: 2, kind: 'example', content: 'Contoh omzet bulanan', question: 'Berapa omzet bulan ini?', sql_example: 'SELECT 1' },
  ];

  async function bukaGlobal(pengguna) {
    await pengguna.click(await screen.findByRole('button', { name: /^KB Global$/ }));
    return screen.findByText('Global Knowledge Base');
  }

  it('menampilkan statistik dan item, dan keadaan kosong menyatakan tidak ada item', async () => {
    pasangDunia();
    ambil('/admin/global-kb/stats', { total: 2, text: 1, example: 1 });
    ambil('/admin/global-kb/items', { items: butir, total: 2 });
    const { pengguna, unmount } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlobal(pengguna);

    expect(await screen.findByText('Omzet dihitung dari invoice terbit.')).toBeInTheDocument();
    expect(screen.getByText('Teks/Aturan:').closest('span')).toHaveTextContent('1');
    expect(screen.getByRole('button', { name: 'Edit item #2' })).toBeInTheDocument();
    unmount();

    pasangDunia();
    ambil('/admin/global-kb/stats', { total: 0, text: 0, example: 0 });
    ambil('/admin/global-kb/items', { items: [], total: 0 });
    const kedua = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlobal(kedua.pengguna);
    expect(await screen.findByText('Tidak ada item ditemukan')).toBeInTheDocument();
  });

  it('galat memuat item global tampil sebagai pesan galat dari server', async () => {
    pasangDunia();
    ambil('/admin/global-kb/stats', { total: 0, text: 0, example: 0 });
    galat500('get', '/admin/global-kb/items', 'KB global tidak tersedia');
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlobal(pengguna);

    expect(await screen.findByText('KB global tidak tersedia')).toBeInTheDocument();
  });

  it('menambah item teks: POST membawa jenis dan isi, daftar dimuat ulang', async () => {
    pasangDunia();
    const dunia = { items: [] };
    ambil('/admin/global-kb/stats', { total: 0, text: 0, example: 0 });
    ambil('/admin/global-kb/items', () => ({ items: dunia.items, total: dunia.items.length }));
    const post = tulis('post', '/admin/global-kb/items', (badan) => { dunia.items = [{ id: 9, ...badan }]; return { id: 9 }; });
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlobal(pengguna);
    await screen.findByText('Tidak ada item ditemukan');

    await pengguna.click(screen.getByRole('button', { name: /Tambah Item/ }));
    const dialog = await screen.findByRole('dialog');
    await pengguna.type(within(dialog).getByPlaceholderText(/Tuliskan aturan bisnis/), '  Retur mengurangi omzet.  ');
    await pengguna.click(within(dialog).getByRole('button', { name: /Simpan|Buat|Tambah/ }));

    expect(await screen.findByText('Item Global KB baru berhasil dibuat')).toBeInTheDocument();
    expect(post).toHaveLength(1);
    expect(post[0].badan).toEqual({ kind: 'text', content: 'Retur mengurangi omzet.', question: null, sql_example: null });
    expect(await screen.findByText('Retur mengurangi omzet.')).toBeInTheDocument();
    await tungguDialogTutup();
  });

  it('jenis contoh mewajibkan pertanyaan dan SQL; X pada formulir tidak mengirim permintaan', async () => {
    pasangDunia();
    ambil('/admin/global-kb/stats', { total: 0, text: 0, example: 0 });
    ambil('/admin/global-kb/items', { items: [], total: 0 });
    const post = tulis('post', '/admin/global-kb/items');
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlobal(pengguna);
    await screen.findByText('Tidak ada item ditemukan');

    await pengguna.click(screen.getByRole('button', { name: /Tambah Item/ }));
    const dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: /Contoh Q/ }));
    expect(within(dialog).getByPlaceholderText(/Berapa total omzet dealer bulan ini/)).toBeRequired();
    expect(within(dialog).getByPlaceholderText(/SELECT SUM/)).toBeRequired();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tungguDialogTutup();
    expect(post).toHaveLength(0);
  });

  it('menghapus item: DELETE hanya setelah konfirmasi, Batal dan X tidak mengirim permintaan', async () => {
    pasangDunia();
    const dunia = { items: butir };
    ambil('/admin/global-kb/stats', { total: 2, text: 1, example: 1 });
    ambil('/admin/global-kb/items', () => ({ items: dunia.items, total: dunia.items.length }));
    const hapus = tulis('delete', '/admin/global-kb/items/1', () => { dunia.items = dunia.items.filter((i) => i.id !== 1); });
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlobal(pengguna);
    await screen.findByText('Omzet dihitung dari invoice terbit.');

    await pengguna.click(screen.getByRole('button', { name: 'Hapus item #1' }));
    let dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(/dihapus permanen dari Global Knowledge Base/)).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();

    await pengguna.click(screen.getByRole('button', { name: 'Hapus item #1' }));
    dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tungguDialogTutup();
    expect(hapus).toHaveLength(0);

    await pengguna.click(screen.getByRole('button', { name: 'Hapus item #1' }));
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Ya, Hapus' }));
    expect(await screen.findByText('Item #1 berhasil dihapus')).toBeInTheDocument();
    expect(hapus).toHaveLength(1);
    await waitFor(() => expect(screen.queryByText('Omzet dihitung dari invoice terbit.')).not.toBeInTheDocument());
  });
});

describe('KnowledgeBaseTab: glosarium perusahaan', () => {
  async function bukaGlosarium(pengguna) {
    await pengguna.click(await screen.findByRole('button', { name: /Glosarium Perusahaan/ }));
    return screen.findByRole('heading', { name: /Glosarium Perusahaan/ });
  }
  const PERUSAHAAN = [{ code: 'CO_01', name: 'Company One' }, { code: 'CO_02', name: 'Company Dua' }];

  it('memuat istilah perusahaan pertama; menambah istilah lalu menyimpan mengirim PUT dengan company_code', async () => {
    pasangDunia();
    const dunia = { items: [{ istilah: 'piutang', arti: 'tagihan belum dibayar' }] };
    ambil('/admin/companies', PERUSAHAAN);
    ambil('/admin/perusahaan/glosarium', () => ({ items: dunia.items }));
    const put = tulis('put', '/admin/perusahaan/glosarium', (badan) => { dunia.items = badan.items; return { items: badan.items }; });
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlosarium(pengguna);

    expect(await screen.findByText('tagihan belum dibayar')).toBeInTheDocument();
    expect(screen.getByText(/1 istilah tersimpan untuk Company One/)).toBeInTheDocument();

    await pengguna.click(screen.getByRole('button', { name: /Tambah istilah/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah istilah perusahaan' });
    await pengguna.type(within(dialog).getByPlaceholderText('mis. piutang bengkel'), 'DP');
    await pengguna.type(within(dialog).getByPlaceholderText(/tagihan servis/), 'Uang muka pembelian.');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tambahkan' }));
    await tungguDialogTutup();

    expect(screen.getByText('Ada perubahan yang belum disimpan.')).toBeInTheDocument();
    expect(put).toHaveLength(0);
    await pengguna.click(screen.getByRole('button', { name: 'Simpan glosarium' }));

    expect(await screen.findByText('Glosarium perusahaan tersimpan (2 istilah)')).toBeInTheDocument();
    expect(put).toHaveLength(1);
    expect(put[0].url.searchParams.get('company_code')).toBe('CO_01');
    expect(put[0].badan).toEqual({ items: [{ istilah: 'piutang', arti: 'tagihan belum dibayar' }, { istilah: 'DP', arti: 'Uang muka pembelian.' }] });
  });

  it('istilah kembar (tanpa membedakan huruf besar/kecil) ditolak dan X/Batal tidak mengubah rancangan', async () => {
    pasangDunia();
    ambil('/admin/companies', PERUSAHAAN);
    ambil('/admin/perusahaan/glosarium', { items: [{ istilah: 'piutang', arti: 'tagihan belum dibayar' }] });
    const put = tulis('put', '/admin/perusahaan/glosarium');
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlosarium(pengguna);
    await screen.findByText('tagihan belum dibayar');

    await pengguna.click(screen.getByRole('button', { name: /Tambah istilah/ }));
    let dialog = await screen.findByRole('dialog', { name: 'Tambah istilah perusahaan' });
    await pengguna.type(within(dialog).getByPlaceholderText('mis. piutang bengkel'), 'PIUTANG');
    await pengguna.type(within(dialog).getByPlaceholderText(/tagihan servis/), 'dobel');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tambahkan' }));
    expect(await screen.findByText('Istilah "PIUTANG" sudah ada di baris 1')).toBeInTheDocument();

    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tungguDialogTutup();
    await pengguna.click(screen.getByRole('button', { name: /Tambah istilah/ }));
    dialog = await screen.findByRole('dialog', { name: 'Tambah istilah perusahaan' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();

    expect(screen.getByText(/1 istilah tersimpan untuk Company One/)).toBeInTheDocument();
    expect(put).toHaveLength(0);
  });

  it('menghapus istilah dari rancangan meminta konfirmasi; "Batalkan perubahan" mengembalikannya', async () => {
    pasangDunia();
    ambil('/admin/companies', PERUSAHAAN);
    ambil('/admin/perusahaan/glosarium', { items: [{ istilah: 'piutang', arti: 'tagihan belum dibayar' }] });
    const put = tulis('put', '/admin/perusahaan/glosarium');
    const { pengguna } = renderAdmin(<KnowledgeBaseTab />);
    await bukaGlosarium(pengguna);
    await screen.findByText('tagihan belum dibayar');

    await pengguna.click(screen.getByRole('button', { name: 'Hapus istilah piutang' }));
    await pengguna.click(within(await screen.findByRole('dialog', { name: 'Hapus istilah glosarium' })).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();
    expect(screen.getByText('tagihan belum dibayar')).toBeInTheDocument();

    await pengguna.click(screen.getByRole('button', { name: 'Hapus istilah piutang' }));
    await pengguna.click(within(await screen.findByRole('dialog', { name: 'Hapus istilah glosarium' })).getByRole('button', { name: 'Hapus istilah' }));
    await tungguDialogTutup();
    expect(screen.queryByText('tagihan belum dibayar')).not.toBeInTheDocument();
    expect(screen.getByText(/Belum ada istilah tingkat perusahaan/)).toBeInTheDocument();

    await pengguna.click(screen.getByRole('button', { name: 'Batalkan perubahan' }));
    expect(await screen.findByText('tagihan belum dibayar')).toBeInTheDocument();
    expect(put).toHaveLength(0);
  });
});
