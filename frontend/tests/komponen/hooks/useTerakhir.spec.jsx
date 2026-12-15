import { describe, expect, it } from 'vitest';
import { renderHook } from '@testing-library/react';
import useTerakhir from '../../../src/hooks/useTerakhir';

describe('useTerakhir', () => {
  it('mengembalikan nilai terkini selama tidak kosong', () => {
    const { result, rerender } = renderHook(({ v }) => useTerakhir(v), { initialProps: { v: 'A' } });
    expect(result.current).toBe('A');
    rerender({ v: 'B' });
    expect(result.current).toBe('B');
  });

  it.each([[''], [null], [undefined], [0], [false]])('menahan nilai terakhir ketika nilai menjadi %p', (kosong) => {
    const { result, rerender } = renderHook(({ v }) => useTerakhir(v), { initialProps: { v: 'Hapus kategori' } });
    rerender({ v: kosong });
    expect(result.current).toBe('Hapus kategori');
  });

  it('nilai baru yang tidak kosong menggantikan yang ditahan', () => {
    const { result, rerender } = renderHook(({ v }) => useTerakhir(v), { initialProps: { v: 'A' } });
    rerender({ v: null });
    rerender({ v: 'C' });
    expect(result.current).toBe('C');
    rerender({ v: '' });
    expect(result.current).toBe('C');
  });

  it('sejak awal kosong mengembalikan nilai kosong itu', () => {
    const { result } = renderHook(() => useTerakhir(undefined));
    expect(result.current).toBeUndefined();
  });

  it('bekerja untuk objek (identitas dipertahankan)', () => {
    const a = { id: 1 };
    const { result, rerender } = renderHook(({ v }) => useTerakhir(v), { initialProps: { v: a } });
    rerender({ v: null });
    expect(result.current).toBe(a);
  });
});
