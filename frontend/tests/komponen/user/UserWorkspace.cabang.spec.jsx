// Workspace chat: memilih sumber data (cabang) lewat BranchPickerModal. Cabang menentukan database yang dijawab,
// jadi pertanyaan berikutnya harus membawa cabang yang benar dan riwayat cabang lama tidak boleh terbawa.
import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import {
  PENGGUNA, CABANG_TST_01, CABANG_TST_02, renderWorkspace, kolomPertanyaan, tanya, tungguCabangSiap, tungguSusulan,
  streamLangsung, jawabanTabel, ringkasanPercakapan, riwayat,
} from './bantuChat.jsx';

vi.mock('../../../src/components/User/AnalyticsChart', () => ({ default: () => null }));
vi.mock('../../../src/components/User/blok/GrafikBlok', () => ({ default: () => null }));

const main = () => within(screen.getByRole('main'));
const sidebar = () => within(screen.getByRole('complementary', { name: 'Riwayat Percakapan' }));
const PENGGUNA_DUA = { ...PENGGUNA, allowed_branches: ['TST_01', 'TST_02'] };
const DUA_CABANG = [CABANG_TST_01, CABANG_TST_02];
const KUNCI_CABANG = 'dms.chat-branch.v1:7';
const tombolSumber = () => screen.getByRole('button', { name: /Ganti sumber data/ });
const dialogSumber = () => screen.findByRole('dialog', { name: 'Pilih sumber data' });
const tombolX = () => within(screen.getByRole('dialog', { name: 'Pilih sumber data' }))
  .getAllByRole('button', { name: 'Tutup' }).find((b) => b.getAttribute('title') === 'Tutup');

async function siapkan(opsi = {}) {
  const w = renderWorkspace({ user: PENGGUNA_DUA, cabang: DUA_CABANG, ...opsi });
  await tungguCabangSiap(w.catatan);
  return w;
}

describe('UserWorkspace: memilih sumber data', () => {
  it('akun dengan beberapa cabang melihat tombol sumber data berlabel cabang aktif; pemilih memuat semua cabangnya', async () => {
    const { pengguna } = await siapkan();
    expect(tombolSumber()).toHaveAccessibleName('Sumber data: Cabang Satu (TST_01) · PT Alfa · postgresql. Ganti sumber data');
    await pengguna.click(tombolSumber());
    const dialog = await dialogSumber();
    expect(within(dialog).getByRole('option', { name: /Cabang Satu/ })).toHaveAttribute('aria-selected', 'true');
    expect(within(dialog).getByRole('option', { name: /Cabang Dua/ })).toHaveAttribute('aria-selected', 'false');
  });

  it('memilih cabang lain: sumber aktif berganti, riwayat dan status layanan cabang itu dimuat, dan pertanyaan berikutnya membawa cabangnya', async () => {
    const { pengguna, catatan } = await siapkan({ stream: streamLangsung(jawabanTabel({ conversation_id: 70, ringkasan: 'Jawaban dari cabang dua.' })) });
    expect(catatan.percakapan).toEqual(['TST_01']);
    await pengguna.click(tombolSumber());
    await pengguna.click(await within(await dialogSumber()).findByRole('option', { name: /Cabang Dua/ }));
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Pilih sumber data' })).not.toBeInTheDocument());
    expect(await screen.findByText('Terhubung ke Cabang Dua (TST_02) · PT Beta · mysql')).toBeInTheDocument();
    expect(tombolSumber()).toHaveAccessibleName('Sumber data: Cabang Dua (TST_02) · PT Beta · mysql. Ganti sumber data');
    expect(localStorage.getItem(KUNCI_CABANG)).toBe('TST_02');
    await waitFor(() => expect(catatan.percakapan).toEqual(['TST_01', 'TST_02']));
    await waitFor(() => expect(catatan.layanan).toEqual(['TST_01', 'TST_02']));
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());

    await tanya(pengguna, 'total penjualan');
    await main().findByText('Jawaban dari cabang dua.');
    expect(catatan.stream).toHaveLength(1);
    expect(catatan.stream[0].badan).toEqual({ branch_code: 'TST_02', question: 'total penjualan' });
    await tungguSusulan(catatan, { percakapan: 3, layanan: 3 });
  });

  it('menutup pemilih dengan X atau Escape tidak mengubah cabang dan tidak memuat apa pun', async () => {
    const { pengguna, catatan } = await siapkan();
    await pengguna.click(tombolSumber());
    await dialogSumber();
    await pengguna.click(tombolX());
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Pilih sumber data' })).not.toBeInTheDocument());
    await pengguna.click(tombolSumber());
    await dialogSumber();
    await pengguna.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Pilih sumber data' })).not.toBeInTheDocument());
    expect(screen.getByText('Terhubung ke Cabang Satu (TST_01) · PT Alfa · postgresql')).toBeInTheDocument();
    expect(localStorage.getItem(KUNCI_CABANG)).toBeNull();
    expect(catatan.percakapan).toEqual(['TST_01']);
  });

  it('pilihan cabang tersimpan dipakai sejak awal, tanpa sempat memuat cabang lain dulu', async () => {
    localStorage.setItem(KUNCI_CABANG, 'TST_02');
    const { catatan } = await siapkan();
    expect(await screen.findByText('Terhubung ke Cabang Dua (TST_02) · PT Beta · mysql')).toBeInTheDocument();
    expect(catatan.percakapan).toEqual(['TST_02']);
    expect(catatan.layanan).toEqual(['TST_02']);
  });

  it('pilihan tersimpan yang sudah tidak termasuk penugasan diabaikan', async () => {
    localStorage.setItem(KUNCI_CABANG, 'TST_09');
    const { catatan } = await siapkan();
    expect(await screen.findByText(/Terhubung ke Cabang Satu \(TST_01\)/)).toBeInTheDocument();
    expect(catatan.percakapan).toEqual(['TST_01']);
  });

  it('urutan daftar dari server menentukan cabang awal, bukan urutan kode di data login', async () => {
    const { catatan } = await siapkan({ user: { ...PENGGUNA, allowed_branches: ['TST_02', 'TST_01'] } });
    expect(await screen.findByText(/Terhubung ke Cabang Satu \(TST_01\)/)).toBeInTheDocument();
    expect(catatan.percakapan).toEqual(['TST_01']);
  });

  it('daftar cabang server gagal: pemilih memakai kode dari data login', async () => {
    const { pengguna } = await siapkan({ cabang: null });
    expect(tombolSumber()).toHaveAccessibleName('Sumber data: TST_01. Ganti sumber data');
    await pengguna.click(tombolSumber());
    const dialog = await dialogSumber();
    expect(within(dialog).getAllByRole('option').map((o) => o.textContent)).toEqual([expect.stringContaining('TST_01'), expect.stringContaining('TST_02')]);
  });

  it('ganti cabang mengosongkan percakapan lama: pesan hilang dan pertanyaan berikutnya tidak membawa id percakapan cabang lama', async () => {
    const { pengguna, catatan } = await siapkan({
      percakapan: { TST_01: [ringkasanPercakapan(11, 'Percakapan cabang satu')], TST_02: [ringkasanPercakapan(21, 'Percakapan cabang dua')] },
      pesan: { 11: riwayat(11, { jawaban: jawabanTabel({ ringkasan: 'Isi cabang satu.' }) }), 21: riwayat(21, { pertanyaan: 'Tanya cabang dua', jawaban: jawabanTabel({ ringkasan: 'Isi cabang dua.' }) }) },
      stream: streamLangsung(jawabanTabel({ conversation_id: 21, ringkasan: 'Lanjutan cabang dua.' })),
    });
    await main().findByText('Isi cabang satu.');
    expect(await sidebar().findByRole('button', { name: 'Percakapan cabang satu' })).toBeInTheDocument();

    await pengguna.click(tombolSumber());
    await pengguna.click(await within(await dialogSumber()).findByRole('option', { name: /Cabang Dua/ }));
    expect(await main().findByText('Isi cabang dua.')).toBeInTheDocument();
    expect(main().queryByText('Isi cabang satu.')).not.toBeInTheDocument();
    expect(await sidebar().findByRole('button', { name: 'Percakapan cabang dua' })).toBeInTheDocument();
    expect(sidebar().queryByRole('button', { name: 'Percakapan cabang satu' })).not.toBeInTheDocument();
    expect(catatan.pesan.map((p) => p.id)).toEqual(['11', '21']);

    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tanya(pengguna, 'lanjut');
    await main().findByText('Lanjutan cabang dua.');
    expect(catatan.stream[0].badan).toEqual({ branch_code: 'TST_02', question: 'lanjut', conversation_id: 21 });
    await tungguSusulan(catatan, { percakapan: 3, layanan: 3 });
  });

  it('percakapan baru di cabang lain dimulai tanpa konteks dan kembali ke cabang semula memulihkan percakapan tersimpannya', async () => {
    const { pengguna, catatan } = await siapkan({
      percakapan: { TST_01: [ringkasanPercakapan(11, 'Percakapan cabang satu')], TST_02: [] },
      pesan: { 11: riwayat(11, { jawaban: jawabanTabel({ ringkasan: 'Isi cabang satu.' }) }) },
      stream: streamLangsung(jawabanTabel({ conversation_id: 90, ringkasan: 'Jawaban baru cabang dua.' })),
    });
    await main().findByText('Isi cabang satu.');
    await pengguna.click(tombolSumber());
    await pengguna.click(await within(await dialogSumber()).findByRole('option', { name: /Cabang Dua/ }));
    expect(await screen.findByRole('heading', { name: 'Eksplorasi Data & Kinerja Dealer' })).toBeInTheDocument();
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());
    await tanya(pengguna, 'tanya cabang dua');
    await main().findByText('Jawaban baru cabang dua.');
    expect(catatan.stream[0].badan).toEqual({ branch_code: 'TST_02', question: 'tanya cabang dua' });
    expect(sessionStorage.getItem('dms.active-conversation.v1:7:TST_02')).toBe('{"kind":"saved","id":90}');
    await waitFor(() => expect(kolomPertanyaan()).toBeEnabled());

    await pengguna.click(tombolSumber());
    await pengguna.click(await within(await dialogSumber()).findByRole('option', { name: /Cabang Satu/ }));
    expect(await main().findByText('Isi cabang satu.')).toBeInTheDocument();
    expect(main().queryByText('Jawaban baru cabang dua.')).not.toBeInTheDocument();
    expect(sessionStorage.getItem('dms.active-conversation.v1:7:TST_01')).toBe('{"kind":"saved","id":11}');
  });
});
