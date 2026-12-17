import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ErrorBoundary from '../../../src/components/ErrorBoundary';

function Rusak({ rusak }) {
  if (rusak) throw new Error('detail-teknis-rahasia');
  return <p>Halaman baik</p>;
}

describe('ErrorBoundary', () => {
  let konsol;
  beforeEach(() => { konsol = vi.spyOn(console, 'error').mockImplementation(() => {}); });
  afterEach(() => konsol.mockRestore());

  it('menampilkan pesan ramah dan melaporkan galat lewat onError', () => {
    const onError = vi.fn();
    render(<ErrorBoundary onError={onError}><Rusak rusak /></ErrorBoundary>);
    expect(screen.getByRole('alert')).toHaveTextContent('Terjadi kesalahan tak terduga');
    expect(onError).toHaveBeenCalledTimes(1);
    expect(onError.mock.calls[0][0].message).toBe('detail-teknis-rahasia');
  });

  it('Coba Lagi memulihkan tampilan setelah penyebab galat hilang', async () => {
    const { rerender } = render(<ErrorBoundary><Rusak rusak /></ErrorBoundary>);
    rerender(<ErrorBoundary><Rusak rusak={false} /></ErrorBoundary>);
    await userEvent.click(screen.getByRole('button', { name: 'Coba Lagi' }));
    expect(screen.getByText('Halaman baik')).toBeInTheDocument();
  });

  it('berpindah halaman (resetKeys berubah) membersihkan galat lama', () => {
    const { rerender } = render(<ErrorBoundary resetKeys={['/a']}><Rusak rusak /></ErrorBoundary>);
    expect(screen.getByRole('alert')).toBeInTheDocument();
    rerender(<ErrorBoundary resetKeys={['/b']}><Rusak rusak={false} /></ErrorBoundary>);
    expect(screen.getByText('Halaman baik')).toBeInTheDocument();
  });
});
