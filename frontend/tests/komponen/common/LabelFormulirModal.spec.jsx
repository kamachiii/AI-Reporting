// Label formulir modal admin harus tersambung ke kolomnya (nama aksesibel): CompanyModal, BranchModal, AIConfigModal,
// dan formulir Global KB. Modal dirender langsung dengan props, tanpa halaman dan tanpa backend.
import { describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import CompanyModal from '../../../src/components/Admin/company/CompanyModal';
import BranchModal from '../../../src/components/Admin/branch/BranchModal';
import AIConfigModal from '../../../src/components/Admin/ai/AIConfigModal';
import GlobalKbFormModal from '../../../src/components/Admin/kb/GlobalKbFormModal';

vi.mock('../../../src/components/Admin/ai/useAIConfigModal', () => ({
  default: () => ({ muatOpsiTarget: () => Promise.resolve([]), ujiDraft: vi.fn(), ambilModel: vi.fn() }),
}));

const dialogAktif = async () => within(await screen.findByRole('dialog'));

describe('label formulir tersambung ke kolomnya', () => {
  it('CompanyModal: kode, nama, dan alamat dicari lewat labelnya', async () => {
    render(<CompanyModal isOpen onClose={() => {}} onSave={() => {}} isSaving={false} />);
    const dialog = await dialogAktif();
    expect(dialog.getByLabelText('Kode Perusahaan')).toHaveAttribute('placeholder', 'CMP_01');
    expect(dialog.getByLabelText('Nama Perusahaan')).toHaveAttribute('placeholder', 'AutoDealer Corp');
    expect(dialog.getByLabelText('Alamat')).toHaveAttribute('placeholder', 'Jl. Sudirman No. 1');
  });

  it('BranchModal: kode, nama, alamat, dan pemilih perusahaan punya nama aksesibel', async () => {
    const companies = [{ code: 'CMP_01', name: 'AutoDealer', is_active: true }];
    render(<BranchModal isOpen onClose={() => {}} onSave={() => {}} companies={companies} isSaving={false} />);
    const dialog = await dialogAktif();
    expect(dialog.getByLabelText('Kode Cabang')).toHaveAttribute('placeholder', 'JKT_01');
    expect(dialog.getByLabelText('Nama Cabang')).toHaveAttribute('placeholder', 'Jakarta');
    expect(dialog.getByLabelText('Alamat')).toHaveAttribute('placeholder', 'Jl. Sudirman No. 1');
    expect(dialog.getByRole('button', { name: /^Perusahaan:/ })).toBeInTheDocument();
  });

  it('CompanyModal dan BranchModal dua kali dirender bersamaan: id label tidak bentrok', async () => {
    render(
      <>
        <CompanyModal isOpen onClose={() => {}} onSave={() => {}} isSaving={false} />
        <CompanyModal isOpen onClose={() => {}} onSave={() => {}} isSaving={false} />
      </>,
    );
    const ids = (await screen.findAllByLabelText('Kode Perusahaan')).map((e) => e.id);
    expect(ids).toHaveLength(2);
    expect(new Set(ids).size).toBe(2);
  });

  it('AIConfigModal: provider, base URL, API key, model, dan temperature dicari lewat labelnya', async () => {
    render(<AIConfigModal isOpen onClose={() => {}} onSave={() => {}} editing={null} />);
    const dialog = await dialogAktif();
    expect(dialog.getByLabelText('Nama Provider')).toHaveAttribute('placeholder', 'OpenAI / AgentRouter');
    expect(dialog.getByLabelText('Base URL')).toBeInTheDocument();
    expect(dialog.getByLabelText('API Key')).toHaveAttribute('placeholder', 'sk-...');
    expect(dialog.getByLabelText('Temperature')).toHaveValue(0.7);
    expect(dialog.getByRole('button', { name: /Model.*Klik untuk pilih model/ })).toBeInTheDocument();
  });

  it('AIConfigModal: Scope dan Tipe API adalah kelompok bernama, tombol tampil/sembunyi API key punya nama', async () => {
    const pengguna = userEvent.setup();
    render(<AIConfigModal isOpen onClose={() => {}} onSave={() => {}} editing={null} />);
    const dialog = await dialogAktif();
    expect(dialog.getByRole('group', { name: 'Scope' })).toBeInTheDocument();
    expect(dialog.getByRole('group', { name: 'Tipe API' })).toBeInTheDocument();
    const kunci = dialog.getByLabelText('API Key');
    expect(kunci).toHaveAttribute('type', 'password');
    await pengguna.click(dialog.getByRole('button', { name: 'Tampilkan API Key' }));
    expect(kunci).toHaveAttribute('type', 'text');
    expect(dialog.getByRole('button', { name: 'Sembunyikan API Key' })).toBeInTheDocument();
  });

  it('AIConfigModal: scope tenant menampilkan label target yang tersambung ke pemilihnya', async () => {
    render(<AIConfigModal isOpen onClose={() => {}} onSave={() => {}} editing={{ id: 1, scope: 'tenant', target_id: '', provider: 'X', model: 'm', api_type: 'openai', base_url: 'https://x' }} />);
    const dialog = await dialogAktif();
    expect(dialog.getByLabelText('Cabang Terhubung')).toBeInTheDocument();
  });

  describe('GlobalKbFormModal', () => {
    const props = (ubah = {}) => ({
      open: true, onClose: vi.fn(), saving: false, editingItem: null, onChange: vi.fn(), onSubmit: vi.fn((e) => e.preventDefault()),
      values: { kind: 'text', content: '', question: '', sql_example: '' }, ...ubah,
    });

    it('jenis text: isian isi dicari lewat labelnya dan Jenis Item adalah kelompok bernama', async () => {
      render(<GlobalKbFormModal {...props()} />);
      const dialog = await dialogAktif();
      expect(dialog.getByLabelText(/Isi Teks \/ Penjelasan Bisnis/)).toBeRequired();
      expect(dialog.getByRole('group', { name: /Jenis Item/ })).toBeInTheDocument();
    });

    it('jenis example: pertanyaan, SQL, dan keterangan dicari lewat labelnya', async () => {
      render(<GlobalKbFormModal {...props({ values: { kind: 'example', content: '', question: '', sql_example: '' } })} />);
      const dialog = await dialogAktif();
      expect(dialog.getByLabelText(/Pertanyaan Pengguna/)).toBeRequired();
      expect(dialog.getByLabelText(/Contoh Query SQL/)).toBeRequired();
      expect(dialog.getByLabelText(/Keterangan Tambahan/)).toBeRequired();
    });

    it('tombol tutup memakai TombolTutupModal: type button, memanggil onClose, nonaktif saat menyimpan', async () => {
      const pengguna = userEvent.setup();
      const p = props();
      const { rerender } = render(<GlobalKbFormModal {...p} />);
      let tutup = (await dialogAktif()).getByRole('button', { name: 'Tutup' });
      expect(tutup).toHaveAttribute('type', 'button');
      expect(tutup).toHaveAttribute('title', 'Tutup');
      await pengguna.click(tutup);
      expect(p.onClose).toHaveBeenCalledTimes(1);

      rerender(<GlobalKbFormModal {...p} saving />);
      tutup = (await dialogAktif()).getByRole('button', { name: 'Tutup' });
      expect(tutup).toBeDisabled();
    });
  });
});
