import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import TeksJeda from '../../../src/components/Admin/common/TeksJeda';

describe('TeksJeda', () => {
  it('teks yang terbaca tetap utuh walau disisipi titik jeda baris', () => {
    render(<TeksJeda teks="public.faktur_servis_valid" />);
    expect(screen.getByText('public.faktur_servis_valid')).toBeInTheDocument();
  });

  it('menyisipkan titik jeda hanya setelah pemisah _ . - : /', () => {
    const { container } = render(<TeksJeda teks="a_b.c-d:e/f" />);
    // 5 pemisah -> 5 titik jeda; tidak ada jeda di tengah kata.
    expect(container.querySelectorAll('wbr')).toHaveLength(5);
    const { container: polos } = render(<TeksJeda teks="kataTanpaPemisah" />);
    expect(polos.querySelectorAll('wbr')).toHaveLength(0);
  });

  it('title bawaan adalah teks itu sendiri, dan bisa diganti', () => {
    const { rerender } = render(<TeksJeda teks="tabel_a" />);
    expect(screen.getByText('tabel_a')).toHaveAttribute('title', 'tabel_a');
    rerender(<TeksJeda teks="tabel_a" title="Tabel utama" />);
    expect(screen.getByText('tabel_a')).toHaveAttribute('title', 'Tabel utama');
  });

  it('teks kosong atau null tidak menimbulkan error dan tidak menampilkan isi', () => {
    const { container, rerender } = render(<TeksJeda teks="" />);
    expect(container).toHaveTextContent('');
    rerender(<TeksJeda teks={null} />);
    expect(container).toHaveTextContent('');
  });
});
