import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import TombolTutupModal from '../../../src/components/Admin/common/TombolTutupModal';

describe('TombolTutupModal', () => {
  it('tampil sebagai tombol "Tutup" dan memanggil onClick saat diklik', async () => {
    const onClick = vi.fn();
    render(<TombolTutupModal onClick={onClick} />);
    await userEvent.setup().click(screen.getByRole('button', { name: 'Tutup' }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it('label dapat diganti dan nonaktif saat disabled', async () => {
    const onClick = vi.fn();
    render(<TombolTutupModal onClick={onClick} label="Tutup formulir" disabled />);
    const tombol = screen.getByRole('button', { name: 'Tutup formulir' });
    expect(tombol).toBeDisabled();
    await userEvent.setup().click(tombol);
    expect(onClick).not.toHaveBeenCalled();
  });

  it('bukan tombol submit sehingga tidak mengirim formulir tempatnya berada', async () => {
    const onSubmit = vi.fn((e) => e.preventDefault());
    render(<form onSubmit={onSubmit}><TombolTutupModal onClick={() => {}} /></form>);
    await userEvent.setup().click(screen.getByRole('button', { name: 'Tutup' }));
    expect(onSubmit).not.toHaveBeenCalled();
  });
});
