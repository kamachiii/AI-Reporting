import { afterEach, describe, expect, it } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import useTinggiLayar from '../../../src/hooks/useTinggiLayar';

const semula = window.innerHeight;
const aturTinggi = (n) => { window.innerHeight = n; };

describe('useTinggiLayar', () => {
  afterEach(() => aturTinggi(semula));

  it('mengembalikan tinggi jendela saat ini', () => {
    aturTinggi(640);
    const { result } = renderHook(() => useTinggiLayar());
    expect(result.current).toBe(640);
  });

  it('ikut berubah ketika jendela diubah ukurannya', () => {
    aturTinggi(640);
    const { result } = renderHook(() => useTinggiLayar());
    aturTinggi(900);
    act(() => { window.dispatchEvent(new Event('resize')); });
    expect(result.current).toBe(900);
  });

  it('berhenti mendengarkan setelah dilepas', () => {
    aturTinggi(640);
    const { result, unmount } = renderHook(() => useTinggiLayar());
    unmount();
    aturTinggi(300);
    act(() => { window.dispatchEvent(new Event('resize')); });
    expect(result.current).toBe(640);
  });
});
