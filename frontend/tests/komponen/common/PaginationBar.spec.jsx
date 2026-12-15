import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import PaginationBar from '../../../src/components/Admin/common/PaginationBar';

describe('PaginationBar', () => {
  it('menampilkan rentang dan nomor halaman', () => {
    render(<PaginationBar page={2} totalPages={3} totalItems={25} pageSize={10} onChange={() => {}} />);
    expect(screen.getByText('Menampilkan 11-20 dari 25')).toBeInTheDocument();
    expect(screen.getByText('Halaman 2 dari 3')).toBeInTheDocument();
  });

  it('menonaktifkan tombol di ujung dan memanggil onChange dengan halaman tujuan', async () => {
    const onChange = vi.fn();
    const pengguna = userEvent.setup();
    const { rerender } = render(<PaginationBar page={1} totalPages={3} totalItems={25} pageSize={10} onChange={onChange} />);
    expect(screen.getByRole('button', { name: 'Halaman sebelumnya' })).toBeDisabled();
    await pengguna.click(screen.getByRole('button', { name: 'Halaman berikutnya' }));
    expect(onChange).toHaveBeenCalledWith(2);
    rerender(<PaginationBar page={3} totalPages={3} totalItems={25} pageSize={10} onChange={onChange} />);
    expect(screen.getByRole('button', { name: 'Halaman berikutnya' })).toBeDisabled();
  });

  it('tidak menampilkan apa pun bila tidak ada data', () => {
    const { container } = render(<PaginationBar page={1} totalPages={1} totalItems={0} pageSize={10} onChange={() => {}} />);
    expect(container).toBeEmptyDOMElement();
  });
});
