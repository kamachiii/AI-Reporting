import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { Inbox } from 'lucide-react';
import EmptyState from '../../../src/components/Admin/common/EmptyState';

describe('EmptyState', () => {
  it('menampilkan judul dan deskripsi', () => {
    render(<EmptyState title="Belum ada data" description="Tambahkan perusahaan pertama." />);
    expect(screen.getByText('Belum ada data')).toBeInTheDocument();
    expect(screen.getByText('Tambahkan perusahaan pertama.')).toBeInTheDocument();
  });

  it('tanpa judul/deskripsi tidak merender paragraf kosong', () => {
    const { container } = render(<EmptyState />);
    expect(container.querySelectorAll('p')).toHaveLength(0);
  });

  it.each(['box', 'bot', 'plug', 'tidak-dikenal'])('varian %s merender ilustrasi', (variant) => {
    const { container } = render(<EmptyState variant={variant} title="T" />);
    expect(container.querySelector('svg')).toBeInTheDocument();
  });

  it('ikon kustom menggantikan ilustrasi bawaan', () => {
    const { container } = render(<EmptyState icon={Inbox} title="Kotak masuk kosong" />);
    expect(container.querySelectorAll('svg')).toHaveLength(1);
    expect(container.querySelector('svg')).toHaveClass('lucide-inbox');
    expect(screen.getByText('Kotak masuk kosong')).toBeInTheDocument();
  });
});
