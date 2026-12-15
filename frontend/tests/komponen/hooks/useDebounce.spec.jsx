import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import useDebounce from '../../../src/hooks/useDebounce';

describe('useDebounce', () => {
  beforeEach(() => { vi.useFakeTimers(); });
  afterEach(() => { vi.useRealTimers(); });

  it('nilai awal langsung tersedia', () => {
    const { result } = renderHook(() => useDebounce('a'));
    expect(result.current).toBe('a');
  });

  it('menunda perubahan 300 ms secara bawaan', () => {
    const { result, rerender } = renderHook(({ v }) => useDebounce(v), { initialProps: { v: 'a' } });
    rerender({ v: 'b' });
    act(() => { vi.advanceTimersByTime(299); });
    expect(result.current).toBe('a');
    act(() => { vi.advanceTimersByTime(1); });
    expect(result.current).toBe('b');
  });

  it('ketikan beruntun hanya meneruskan nilai terakhir', () => {
    const { result, rerender } = renderHook(({ v }) => useDebounce(v, 200), { initialProps: { v: '' } });
    for (const v of ['a', 'ab', 'abc']) {
      rerender({ v });
      act(() => { vi.advanceTimersByTime(100); });
    }
    expect(result.current).toBe('');
    act(() => { vi.advanceTimersByTime(200); });
    expect(result.current).toBe('abc');
  });

  it('jeda kustom dihormati', () => {
    const { result, rerender } = renderHook(({ v }) => useDebounce(v, 50), { initialProps: { v: 1 } });
    rerender({ v: 2 });
    act(() => { vi.advanceTimersByTime(50); });
    expect(result.current).toBe(2);
  });

  it('tidak memperbarui setelah dilepas', () => {
    const { rerender, unmount } = renderHook(({ v }) => useDebounce(v), { initialProps: { v: 'a' } });
    rerender({ v: 'b' });
    unmount();
    expect(() => act(() => { vi.advanceTimersByTime(500); })).not.toThrow();
    expect(vi.getTimerCount()).toBe(0);
  });
});
