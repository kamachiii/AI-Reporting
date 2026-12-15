import { render } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';

// Render dalam router; `rute` memberi URL awal. Mengembalikan pengguna userEvent siap pakai.
export function renderDenganRouter(ui, { rute = '/' } = {}) {
  const pengguna = userEvent.setup();
  return { pengguna, ...render(<MemoryRouter initialEntries={[rute]}>{ui}</MemoryRouter>) };
}

export function renderBiasa(ui) {
  const pengguna = userEvent.setup();
  return { pengguna, ...render(ui) };
}
