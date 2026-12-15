import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import LogoAi from '../../../src/components/Admin/common/LogoAi';

describe('LogoAi', () => {
  it('provider dikenal menampilkan gambar logo dengan alt nama vendor', () => {
    render(<LogoAi provider="OpenAI" />);
    const gambar = screen.getByRole('img', { name: 'OpenAI' });
    expect(gambar).toHaveAttribute('src');
    expect(gambar.getAttribute('src')).not.toBe('');
  });

  it('vendor dikenali dari id model walau provider berupa router generik', () => {
    render(<LogoAi provider="bynara" model="deepseek-v4.1-flash" />);
    expect(screen.getByRole('img', { name: 'DeepSeek' })).toBeInTheDocument();
  });

  it('ukuran diterapkan pada gambar', () => {
    render(<LogoAi provider="anthropic" size={40} />);
    const gambar = screen.getByRole('img', { name: /Claude|Anthropic/ });
    expect(gambar).toHaveAttribute('width', '40');
    expect(gambar).toHaveAttribute('height', '40');
  });

  it('vendor tak dikenal memakai ikon umum, bukan gambar', () => {
    const { container } = render(<LogoAi provider="model-buatan-sendiri" model="xyz-1" />);
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    expect(container.querySelector('svg')).toBeInTheDocument();
    expect(container.firstChild).toHaveAttribute('aria-hidden', 'true');
  });

  it('tanpa provider dan model juga memakai ikon umum', () => {
    render(<LogoAi />);
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });

  it('gambar yang gagal dimuat diganti ikon umum', () => {
    const { container } = render(<LogoAi provider="OpenAI" />);
    fireEvent.error(screen.getByRole('img', { name: 'OpenAI' }));
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    expect(container.querySelector('svg')).toBeInTheDocument();
  });
});
