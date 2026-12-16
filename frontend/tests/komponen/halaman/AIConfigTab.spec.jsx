// Tes halaman Penyedia & Model AI (AIConfigTab + ai/AIConfigModal, ModelPickerModal, TargetPicker).
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import AIConfigTab from '../../../src/components/Admin/AIConfigTab';
import { server, http, HttpResponse, API } from '../server.js';
import { renderAdmin, ambil, tahan, galat500, tulis, rekamStatus } from './bantuAdmin.jsx';

vi.setConfig({ testTimeout: 20000 });

const GLOBAL = {
  id: 1, scope: 'global', target_id: '', provider: 'OpenAI', api_type: 'openai', base_url: 'https://api.openai.com/v1',
  model: 'gpt-4o-mini', temperature: 0.2, manual_pricing: null,
};
const TENANT = {
  id: 2, scope: 'tenant', target_id: 'BR_01', provider: 'AgentRouter', api_type: 'anthropic', base_url: '',
  model: 'claude-haiku', temperature: 0.1, manual_pricing: null,
};

function pasangDunia(awal = {}) {
  const dunia = { configs: [{ ...GLOBAL }, { ...TENANT }], status: { 1: { status: 'connected' }, 2: { status: 'disconnected', message: 'kunci ditolak' } }, ...awal };
  const dibaca = { configs: ambil('/admin/ai-configs', () => dunia.configs) };
  const uji = tulis('post', '/admin/ai-configs/test-all', () => dunia.status);
  return { dunia, dibaca, uji };
}

const tungguDialogTutup = async () => { await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument()); };

// Mengisi model lewat input manual di pemilih model, seperti pengguna yang gagal memuat daftar dari provider.
async function pilihModelManual(pengguna, dialog, nama) {
  await pengguna.click(within(dialog).getByRole('button', { name: /Klik untuk pilih model|^gpt|^claude/ }));
  const pemilih = await screen.findByRole('dialog', { name: 'Pilih Model AI' });
  await pengguna.type(within(pemilih).getByPlaceholderText('cth: glm-5.3-flash'), nama);
  await pengguna.click(within(pemilih).getByRole('button', { name: 'Gunakan' }));
  await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Pilih Model AI' })).not.toBeInTheDocument());
}

describe('AIConfigTab: memuat dan keadaan halaman', () => {
  it('menampilkan konfigurasi dengan scope, provider, tipe API, model, temperatur, dan status koneksi', async () => {
    pasangDunia();
    renderAdmin(<AIConfigTab />);

    const barisGlobal = (await screen.findByText('gpt-4o-mini')).closest('tr');
    expect(within(barisGlobal).getByText('Global')).toBeInTheDocument();
    expect(within(barisGlobal).getByText('OpenAI', { selector: 'span' })).toBeInTheDocument();
    expect(within(barisGlobal).getByText('0.2')).toBeInTheDocument();
    expect(await within(barisGlobal).findByText('Terhubung')).toBeInTheDocument();

    const barisTenant = screen.getByText('claude-haiku').closest('tr');
    expect(within(barisTenant).getByText('Tenant: BR_01')).toBeInTheDocument();
    expect(within(barisTenant).getByText('AgentRouter')).toBeInTheDocument();
    expect(within(barisTenant).getByText('Anthropic')).toBeInTheDocument();
    expect(await within(barisTenant).findByText('Terputus')).toBeInTheDocument();
  });

  it('menampilkan kerangka memuat sampai data tiba', async () => {
    pasangDunia();
    const lepas = tahan('get', '/admin/ai-configs', [GLOBAL]);
    renderAdmin(<AIConfigTab />);

    expect(screen.getByRole('status')).toHaveTextContent('Memuat data…');
    expect(screen.queryByText('gpt-4o-mini')).not.toBeInTheDocument();
    lepas();
    expect(await screen.findByText('gpt-4o-mini')).toBeInTheDocument();
  });

  it('galat server menampilkan pesan galat, bukan keadaan kosong, dan "Coba lagi" berhasil memuat', async () => {
    pasangDunia();
    galat500('get', '/admin/ai-configs');
    const { pengguna } = renderAdmin(<AIConfigTab />);

    const peringatan = await screen.findByRole('alert');
    expect(peringatan).toHaveTextContent('Gagal memuat konfigurasi AI');
    expect(screen.queryByText('Belum ada konfigurasi AI')).not.toBeInTheDocument();

    ambil('/admin/ai-configs', [GLOBAL]);
    await pengguna.click(screen.getByRole('button', { name: 'Coba lagi' }));
    expect(await screen.findByText('gpt-4o-mini')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('keadaan kosong mengajak menambah konfigurasi dan tidak menguji koneksi apa pun', async () => {
    const { uji } = pasangDunia({ configs: [] });
    renderAdmin(<AIConfigTab />);

    expect(await screen.findByText('Belum ada konfigurasi AI')).toBeInTheDocument();
    expect(screen.getByText(/Klik "Tambah konfigurasi"/)).toBeInTheDocument();
    expect(uji).toHaveLength(0);
  });

  it('pencarian menyaring provider/model, dan tanpa hasil menampilkan "Tidak ada hasil pencarian"', async () => {
    pasangDunia();
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('gpt-4o-mini');

    await pengguna.type(screen.getByRole('searchbox', { name: 'Cari provider atau model' }), 'claude');
    await waitFor(() => expect(screen.queryByText('gpt-4o-mini')).not.toBeInTheDocument());
    expect(screen.getByText('claude-haiku')).toBeInTheDocument();

    await pengguna.clear(screen.getByRole('searchbox'));
    await pengguna.type(screen.getByRole('searchbox'), 'tidak-ada-model');
    expect(await screen.findByText('Tidak ada hasil pencarian')).toBeInTheDocument();
  });

  it('kegagalan tes massal tidak menyembunyikan daftar: status ditandai belum diuji dan ada tombol coba lagi', async () => {
    pasangDunia();
    galat500('post', '/admin/ai-configs/test-all');
    const { pengguna } = renderAdmin(<AIConfigTab />);

    expect(await screen.findByText('gpt-4o-mini')).toBeInTheDocument();
    const peringatan = await screen.findByRole('alert');
    expect(peringatan).toHaveTextContent('Status provider belum dapat diperiksa');
    expect(peringatan).toHaveTextContent('Kegagalan pemeriksaan belum membuktikan provider terputus');
    expect(screen.getAllByText('Belum diuji')).toHaveLength(2);

    tulis('post', '/admin/ai-configs/test-all', () => ({ 1: { status: 'connected' }, 2: { status: 'connected' } }));
    await pengguna.click(within(peringatan).getByRole('button', { name: 'Coba lagi' }));
    await waitFor(() => expect(screen.getAllByText('Terhubung')).toHaveLength(2));
  });

  it('menguji koneksi satu konfigurasi mengirim POST dan menampilkan hasilnya', async () => {
    pasangDunia();
    const uji = tulis('post', '/admin/ai-configs/2/test', () => ({ status: 'connected' }));
    const { pengguna } = renderAdmin(<AIConfigTab />);
    const barisTenant = (await screen.findByText('claude-haiku')).closest('tr');
    expect(await within(barisTenant).findByText('Terputus')).toBeInTheDocument();

    await pengguna.click(within(barisTenant).getByRole('button', { name: 'Uji koneksi AgentRouter' }));
    expect(await screen.findByText('Koneksi AI berhasil!')).toBeInTheDocument();
    expect(uji).toHaveLength(1);
    expect(await within(barisTenant).findByText('Terhubung')).toBeInTheDocument();
  });

  it('uji koneksi yang gagal menampilkan alasan dari server', async () => {
    pasangDunia();
    tulis('post', '/admin/ai-configs/1/test', () => ({ status: 'disconnected', message: 'kunci kedaluwarsa' }));
    const { pengguna } = renderAdmin(<AIConfigTab />);
    const baris = (await screen.findByText('gpt-4o-mini')).closest('tr');
    await within(baris).findByText('Terhubung');

    await pengguna.click(within(baris).getByRole('button', { name: 'Uji koneksi OpenAI' }));
    expect(await screen.findByText('Koneksi gagal: kunci kedaluwarsa')).toBeInTheDocument();
    expect(await within(baris).findByText('Terputus')).toBeInTheDocument();
  });
});

describe('AIConfigTab: menambah dan mengubah konfigurasi', () => {
  it('menambah konfigurasi global: badan POST persis, modal tertutup, daftar dimuat ulang', async () => {
    const { dunia } = pasangDunia({ configs: [] });
    const post = tulis('post', '/admin/ai-configs', (badan) => { dunia.configs = [{ id: 5, ...badan }]; return { id: 5 }; });
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('Belum ada konfigurasi AI');

    await pengguna.click(screen.getByRole('button', { name: /Tambah konfigurasi/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah Konfigurasi AI' });
    await pengguna.type(within(dialog).getByPlaceholderText('OpenAI / AgentRouter'), 'ByNara');
    await pengguna.type(within(dialog).getByPlaceholderText('https://openai.com/v1'), 'https://api.bynara.test/v1');
    await pengguna.type(within(dialog).getByPlaceholderText('sk-...'), 'sk-uji-123');
    await pilihModelManual(pengguna, dialog, 'glm-5.3-flash');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Config AI' }));

    expect(await screen.findByText('Konfigurasi AI berhasil disimpan!')).toBeInTheDocument();
    expect(post).toHaveLength(1);
    expect(post[0].csrf).toBe('csrf-uji');
    expect(post[0].badan).toEqual({
      scope: 'global', target_id: '', provider: 'ByNara', api_key: 'sk-uji-123', model: 'glm-5.3-flash',
      temperature: 0.7, api_type: 'openai', base_url: 'https://api.bynara.test/v1', manual_pricing: null,
    });
    expect(await screen.findByText('glm-5.3-flash')).toBeInTheDocument();
    await tungguDialogTutup();
  });

  it('menambah konfigurasi scope tenant: target dipilih dari cabang terhubung, tarif manual ikut terkirim', async () => {
    pasangDunia({ configs: [] });
    ambil('/admin/branches-with-tenants', [
      { code: 'BR_01', name: 'Branch 01', is_active: true, company_active: true, tenant_active: true, db_connection_active: true, db_host: 'db.lokal', db_name_label: 'Shared DB' },
      { code: 'BR_OFF', name: 'Cabang Mati', is_active: false, company_active: true, tenant_active: true, db_connection_active: true, db_host: 'db.lokal' },
    ]);
    const post = tulis('post', '/admin/ai-configs');
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('Belum ada konfigurasi AI');

    await pengguna.click(screen.getByRole('button', { name: /Tambah konfigurasi/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah Konfigurasi AI' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tenant' }));
    await pengguna.click(within(dialog).getByRole('button', { name: 'Cabang Terhubung Pilih cabang...' }));
    expect(await within(dialog).findByText('BR_01: Branch 01')).toBeInTheDocument();
    expect(within(dialog).queryByText(/BR_OFF/)).not.toBeInTheDocument();
    await pengguna.click(within(dialog).getByText('BR_01: Branch 01'));

    await pengguna.click(within(dialog).getByRole('button', { name: 'Anthropic' }));
    await pengguna.type(within(dialog).getByPlaceholderText('sk-...'), 'sk-ant');
    await pilihModelManual(pengguna, dialog, 'claude-haiku-4');
    await pengguna.type(within(dialog).getByLabelText('Tarif Input biasa per sejuta token'), '1.5');
    await pengguna.type(within(dialog).getByLabelText('Tarif Output per sejuta token'), '6');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Config AI' }));

    await waitFor(() => expect(post).toHaveLength(1));
    expect(post[0].badan).toEqual({
      scope: 'tenant', target_id: 'BR_01', provider: '', api_key: 'sk-ant', model: 'claude-haiku-4',
      temperature: 0.7, api_type: 'anthropic', base_url: '',
      manual_pricing: { input_per_million: '1.5', output_per_million: '6', cached_input_per_million: null, currency: 'USD' },
    });
  });

  it('validasi di modal: Base URL, model, dan pasangan tarif wajib; tidak ada permintaan yang dikirim', async () => {
    pasangDunia({ configs: [] });
    const post = tulis('post', '/admin/ai-configs');
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('Belum ada konfigurasi AI');

    await pengguna.click(screen.getByRole('button', { name: /Tambah konfigurasi/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah Konfigurasi AI' });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Config AI' }));
    expect(await screen.findByText(/Base URL wajib diisi \(harus cocok dengan provider API key-mu\)/)).toBeInTheDocument();

    await pengguna.type(within(dialog).getByPlaceholderText('https://openai.com/v1'), 'https://api.test/v1');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Config AI' }));
    expect(await screen.findByText(/Pilih model terlebih dahulu/)).toBeInTheDocument();

    await pilihModelManual(pengguna, dialog, 'm-uji');
    await pengguna.type(within(dialog).getByLabelText('Tarif Input biasa per sejuta token'), '2');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Config AI' }));
    expect(await screen.findByText('Isi kedua tarif input dan output, atau kosongkan keduanya.')).toBeInTheDocument();

    expect(post).toHaveLength(0);
    expect(screen.getByRole('dialog', { name: 'Tambah Konfigurasi AI' })).toBeInTheDocument();
  });

  it('uji koneksi dan ambil model dari draf: tanpa API key ditolak, dengan API key memanggil endpoint draf', async () => {
    pasangDunia({ configs: [] });
    const draf = tulis('post', '/admin/ai-configs/test-draft', () => ({ status: 'connected', message: 'Provider merespons' }));
    const model = tulis('post', '/admin/ai-providers/models', () => ({ models: [{ id: 'gpt-uji-1', label: 'GPT Uji 1', provider: 'OpenAI' }] }));
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('Belum ada konfigurasi AI');

    await pengguna.click(screen.getByRole('button', { name: /Tambah konfigurasi/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah Konfigurasi AI' });
    await pengguna.click(within(dialog).getByTitle('Uji Koneksi'));
    expect(await screen.findByText('Masukkan API Key terlebih dahulu')).toBeInTheDocument();
    expect(draf).toHaveLength(0);

    await pengguna.type(within(dialog).getByPlaceholderText('https://openai.com/v1'), 'https://api.test/v1');
    await pengguna.type(within(dialog).getByPlaceholderText('sk-...'), 'sk-draf');
    await pengguna.click(within(dialog).getByTitle('Uji Koneksi'));
    expect(await within(dialog).findByText('Provider merespons')).toBeInTheDocument();
    expect(draf[0].badan).toEqual({ api_type: 'openai', base_url: 'https://api.test/v1', api_key: 'sk-draf', config_id: null });

    await pengguna.click(within(dialog).getByTitle('Refresh Model'));
    expect(await screen.findByText('Berhasil mengambil 1 model!')).toBeInTheDocument();
    expect(model[0].badan).toEqual({ provider: 'Custom', api_key: 'sk-draf', api_type: 'openai', base_url: 'https://api.test/v1', config_id: null });

    await pengguna.click(within(dialog).getByRole('button', { name: /Klik untuk pilih model/ }));
    const pemilih = await screen.findByRole('dialog', { name: 'Pilih Model AI' });
    await pengguna.click(within(pemilih).getByRole('button', { name: /GPT Uji 1/ }));
    await waitFor(() => expect(within(dialog).getByRole('button', { name: /gpt-uji-1/ })).toBeInTheDocument());
  });

  it('mengubah konfigurasi: isian terisi dari baris, API key kosong, PUT membawa perubahan', async () => {
    const { dunia } = pasangDunia();
    const put = tulis('put', '/admin/ai-configs/1', (badan) => { dunia.configs = dunia.configs.map((c) => (c.id === 1 ? { ...c, ...badan } : c)); });
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('gpt-4o-mini');

    await pengguna.click(screen.getByRole('button', { name: 'Edit konfigurasi OpenAI' }));
    const dialog = await screen.findByRole('dialog', { name: 'Edit Konfigurasi AI' });
    expect(within(dialog).getByPlaceholderText('OpenAI / AgentRouter')).toHaveValue('OpenAI');
    expect(within(dialog).getByPlaceholderText('sk-...')).toHaveValue('');
    expect(within(dialog).getByRole('button', { name: /gpt-4o-mini/ })).toBeInTheDocument();
    // Label "Temperature" tidak terhubung ke inputnya (AIConfigModal.jsx), jadi dicari lewat nilai awalnya.
    fireEvent.change(within(dialog).getByDisplayValue('0.2'), { target: { value: '0.5' } });
    await pengguna.click(within(dialog).getByRole('button', { name: 'Update Config AI' }));

    expect(await screen.findByText('Konfigurasi AI berhasil diperbarui!')).toBeInTheDocument();
    expect(put).toHaveLength(1);
    expect(put[0].badan).toEqual({
      scope: 'global', target_id: '', provider: 'OpenAI', api_key: '', model: 'gpt-4o-mini', temperature: 0.5,
      api_type: 'openai', base_url: 'https://api.openai.com/v1', manual_pricing: null,
    });
    expect(await screen.findByText('0.5')).toBeInTheDocument();
  });

  it('tombol X dan Batal pada modal tidak mengirim permintaan dan modal tidak menyimpan isian lama', async () => {
    pasangDunia();
    const post = tulis('post', '/admin/ai-configs');
    const put = tulis('put', '/admin/ai-configs/1');
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('gpt-4o-mini');

    await pengguna.click(screen.getByRole('button', { name: /Tambah konfigurasi/ }));
    let dialog = await screen.findByRole('dialog');
    await pengguna.type(within(dialog).getByPlaceholderText('OpenAI / AgentRouter'), 'Setengah');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tungguDialogTutup();

    await pengguna.click(screen.getByRole('button', { name: 'Edit konfigurasi OpenAI' }));
    dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();

    await pengguna.click(screen.getByRole('button', { name: /Tambah konfigurasi/ }));
    dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByPlaceholderText('OpenAI / AgentRouter')).toHaveValue('');
    expect(post).toHaveLength(0);
    expect(put).toHaveLength(0);
  });

  it('galat simpan berbentuk teks tampil sebagai pesan dan modal tetap terbuka', async () => {
    pasangDunia({ configs: [] });
    server.use(http.post(`${API}/admin/ai-configs`, () => HttpResponse.json({ detail: 'Model tidak dikenali provider' }, { status: 422 })));
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('Belum ada konfigurasi AI');

    await pengguna.click(screen.getByRole('button', { name: /Tambah konfigurasi/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah Konfigurasi AI' });
    await pengguna.type(within(dialog).getByPlaceholderText('https://openai.com/v1'), 'https://api.test/v1');
    await pilihModelManual(pengguna, dialog, 'm-salah');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Config AI' }));

    expect(await screen.findByText('Model tidak dikenali provider')).toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Tambah Konfigurasi AI' })).toBeInTheDocument();
  });
});

describe('AIConfigTab: konflik konfigurasi Global (409)', () => {
  async function simpanKonfigurasiBaru(pengguna) {
    await pengguna.click(screen.getByRole('button', { name: /Tambah konfigurasi/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Tambah Konfigurasi AI' });
    await pengguna.type(within(dialog).getByPlaceholderText('OpenAI / AgentRouter'), 'Baru');
    await pengguna.type(within(dialog).getByPlaceholderText('https://openai.com/v1'), 'https://baru.test/v1');
    await pengguna.type(within(dialog).getByPlaceholderText('sk-...'), 'sk-baru');
    await pilihModelManual(pengguna, dialog, 'm-baru');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Simpan Config AI' }));
  }
  const konflik = { existing: { id: 1, provider: 'OpenAI', model: 'gpt-4o-mini' } };

  it('"Ganti" menimpa konfigurasi global yang ada lewat PUT dengan scope global', async () => {
    const { dunia } = pasangDunia();
    rekamStatus('post', '/admin/ai-configs', 409, { detail: konflik });
    const put = tulis('put', '/admin/ai-configs/1', (badan) => { dunia.configs = dunia.configs.map((c) => (c.id === 1 ? { ...c, ...badan } : c)); });
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('gpt-4o-mini');

    await simpanKonfigurasiBaru(pengguna);
    const tanya = await screen.findByRole('dialog', { name: 'Ganti Konfigurasi Global?' });
    expect(within(tanya).getByText(/Sudah ada konfigurasi scope Global \(OpenAI · gpt-4o-mini\)/)).toBeInTheDocument();
    await pengguna.click(within(tanya).getByRole('button', { name: 'Ganti' }));

    expect(await screen.findByText('Konfigurasi Global diganti ke Baru')).toBeInTheDocument();
    expect(put).toHaveLength(1);
    expect(put[0].badan).toMatchObject({ scope: 'global', target_id: '', provider: 'Baru', api_key: 'sk-baru', model: 'm-baru' });
    expect(await screen.findByText('m-baru')).toBeInTheDocument();
  });

  it('Batal pada dialog konflik tidak mengirim PUT dan daftar tetap seperti semula', async () => {
    pasangDunia();
    rekamStatus('post', '/admin/ai-configs', 409, { detail: konflik });
    const put = tulis('put', '/admin/ai-configs/1');
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('gpt-4o-mini');

    await simpanKonfigurasiBaru(pengguna);
    const tanya = await screen.findByRole('dialog', { name: 'Ganti Konfigurasi Global?' });
    await pengguna.click(within(tanya).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();

    expect(put).toHaveLength(0);
    expect(screen.getByText('gpt-4o-mini')).toBeInTheDocument();
    expect(screen.queryByText('m-baru')).not.toBeInTheDocument();
  });
});

describe('AIConfigTab: menghapus konfigurasi', () => {
  it('DELETE hanya setelah konfirmasi; Batal dan X tidak mengirim apa pun', async () => {
    const { dunia } = pasangDunia();
    const hapus = tulis('delete', '/admin/ai-configs/2', () => { dunia.configs = dunia.configs.filter((c) => c.id !== 2); });
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('claude-haiku');

    await pengguna.click(screen.getByRole('button', { name: 'Hapus konfigurasi AgentRouter' }));
    let dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Hapus Konfigurasi?')).toBeInTheDocument();
    await pengguna.click(within(dialog).getByRole('button', { name: 'Batal' }));
    await tungguDialogTutup();

    await pengguna.click(screen.getByRole('button', { name: 'Hapus konfigurasi AgentRouter' }));
    dialog = await screen.findByRole('dialog');
    await pengguna.click(within(dialog).getByRole('button', { name: 'Tutup' }));
    await tungguDialogTutup();
    expect(hapus).toHaveLength(0);

    await pengguna.click(screen.getByRole('button', { name: 'Hapus konfigurasi AgentRouter' }));
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Hapus' }));
    expect(await screen.findByText('Konfigurasi berhasil dihapus')).toBeInTheDocument();
    expect(hapus).toHaveLength(1);
    await waitFor(() => expect(screen.queryByText('claude-haiku')).not.toBeInTheDocument());
    expect(screen.getByText('gpt-4o-mini')).toBeInTheDocument();
  });

  it('hapus yang gagal menampilkan pesan galat dan konfigurasi tetap ada', async () => {
    pasangDunia();
    galat500('delete', '/admin/ai-configs/2');
    const { pengguna } = renderAdmin(<AIConfigTab />);
    await screen.findByText('claude-haiku');

    await pengguna.click(screen.getByRole('button', { name: 'Hapus konfigurasi AgentRouter' }));
    await pengguna.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Hapus' }));
    expect(await screen.findByText('Gagal menghapus konfigurasi')).toBeInTheDocument();
    expect(screen.getByText('claude-haiku')).toBeInTheDocument();
  });
});
