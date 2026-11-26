import { useEffect } from 'react';

export default function useAdminShortcuts({ onEscape, isBusy = false, searchInputId }) {
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') {
        if (isBusy || e.defaultPrevented || document.querySelector('dialog[open]')) return;
        onEscape?.();
      } else if (e.key === '/' && searchInputId) {
        const tag = document.activeElement?.tagName;
        if (tag === 'INPUT' || tag === 'TEXTAREA') return;
        e.preventDefault();
        document.getElementById(searchInputId)?.focus();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onEscape, isBusy, searchInputId]);
}
