import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, renderHook, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import useAdminShortcuts from '../../../src/hooks/useAdminShortcuts';
import ModalFrame from '../../../src/components/Admin/common/ModalFrame';

const tekan = (key, target = document) => fireEvent.keyDown(target, { key, cancelable: true });

describe('useAdminShortcuts', () => {
  it('Escape memanggil onEscape', () => {
    const onEscape = vi.fn();
    renderHook(() => useAdminShortcuts({ onEscape }));
    tekan('Escape');
    expect(onEscape).toHaveBeenCalledTimes(1);
  });

  it('Escape diabaikan saat isBusy', () => {
    const onEscape = vi.fn();
    renderHook(() => useAdminShortcuts({ onEscape, isBusy: true }));
    tekan('Escape');
    expect(onEscape).not.toHaveBeenCalled();
  });

  it('Escape diabaikan bila ada <dialog> bawaan yang terbuka', () => {
    const onEscape = vi.fn();
    const dialog = document.createElement('dialog');
    dialog.setAttribute('open', '');
    document.body.appendChild(dialog);
    try {
      renderHook(() => useAdminShortcuts({ onEscape }));
      tekan('Escape');
      expect(onEscape).not.toHaveBeenCalled();
    } finally {
      dialog.remove();
    }
  });

  it('Escape yang sudah ditandai terpakai (defaultPrevented) dilewati', () => {
    const onEscape = vi.fn();
    renderHook(() => useAdminShortcuts({ onEscape }));
    const pakai = (e) => e.preventDefault();
    window.addEventListener('keydown', pakai, true); // fase capture, lebih dulu dari pendengar di document
    try {
      tekan('Escape');
    } finally {
      window.removeEventListener('keydown', pakai, true);
    }
    expect(onEscape).not.toHaveBeenCalled();
  });

  it('tanpa onEscape, Escape tidak menimbulkan error', () => {
    renderHook(() => useAdminShortcuts({}));
    expect(() => tekan('Escape')).not.toThrow();
  });

  it('"/" memfokuskan kolom cari bila fokus tidak sedang di kolom isian', () => {
    render(<><input id="cari" aria-label="Cari" /><button type="button">Lain</button></>);
    renderHook(() => useAdminShortcuts({ searchInputId: 'cari' }));
    screen.getByRole('button', { name: 'Lain' }).focus();
    tekan('/', document.activeElement);
    expect(screen.getByLabelText('Cari')).toHaveFocus();
  });

  it('"/" dicegah dari mengetik karakter di kolom cari (preventDefault)', () => {
    render(<input id="cari" aria-label="Cari" />);
    renderHook(() => useAdminShortcuts({ searchInputId: 'cari' }));
    const bukanDicegah = fireEvent.keyDown(document.body, { key: '/', cancelable: true });
    expect(bukanDicegah).toBe(false); // false = preventDefault dipanggil
  });

  it('"/" saat mengetik di kolom isian tidak dicuri', () => {
    render(<><input id="cari" aria-label="Cari" /><textarea aria-label="Catatan" /></>);
    renderHook(() => useAdminShortcuts({ searchInputId: 'cari' }));
    const catatan = screen.getByLabelText('Catatan');
    catatan.focus();
    const tidakDicegah = fireEvent.keyDown(catatan, { key: '/', cancelable: true });
    expect(tidakDicegah).toBe(true);
    expect(catatan).toHaveFocus();
  });

  it('"/" tidak berbuat apa-apa bila searchInputId tidak diberikan', () => {
    renderHook(() => useAdminShortcuts({}));
    expect(fireEvent.keyDown(document.body, { key: '/', cancelable: true })).toBe(true);
  });

  it('berhenti mendengarkan setelah dilepas', () => {
    const onEscape = vi.fn();
    const { unmount } = renderHook(() => useAdminShortcuts({ onEscape }));
    unmount();
    tekan('Escape');
    expect(onEscape).not.toHaveBeenCalled();
  });

  describe('bersama ModalFrame', () => {
    function Halaman({ onEscape, sibuk = false }) {
      useAdminShortcuts({ onEscape });
      return <ModalFrame open onClose={() => {}} sibuk={sibuk} labelId="m"><h2 id="m">Formulir</h2></ModalFrame>;
    }

    it('Escape yang menutup modal tidak ikut memicu pintasan halaman di bawahnya', async () => {
      const onEscape = vi.fn();
      render(<Halaman onEscape={onEscape} />);
      await screen.findByRole('dialog');
      await userEvent.setup().keyboard('{Escape}');
      expect(onEscape).not.toHaveBeenCalled();
    });

    it('modal sibuk pun tetap menahan pintasan halaman', async () => {
      const onEscape = vi.fn();
      render(<Halaman onEscape={onEscape} sibuk />);
      await screen.findByRole('dialog');
      await userEvent.setup().keyboard('{Escape}');
      expect(onEscape).not.toHaveBeenCalled();
    });
  });
});
