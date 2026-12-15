import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import TabelGeser from '../../../src/components/Admin/common/TabelGeser';

function tabel() {
  return (
    <TabelGeser>
      <table>
        <thead><tr><th>Nama</th><th>Engine</th><th>Host</th><th>Port</th></tr></thead>
        <tbody><tr><td>a</td><td>b</td><td>c</td><td>d</td></tr></tbody>
      </table>
    </TabelGeser>
  );
}

// jsdom tidak punya tata letak, jadi ukuran dipasang manual: wadah 400 px, tiap kolom 200 px lebar.
function aturUkuran(wadah, { scrollWidth, clientWidth, geser = 0 }) {
  Object.defineProperty(wadah, 'scrollWidth', { configurable: true, value: scrollWidth });
  Object.defineProperty(wadah, 'clientWidth', { configurable: true, value: clientWidth });
  wadah.getBoundingClientRect = () => ({ left: 0, right: clientWidth, width: clientWidth, top: 0, bottom: 10, height: 10 });
  wadah.querySelectorAll('thead th').forEach((th, i) => {
    th.getBoundingClientRect = () => ({ left: i * 200 - geser, right: (i + 1) * 200 - geser, width: 200, top: 0, bottom: 10, height: 10 });
  });
}

describe('TabelGeser', () => {
  it('menampilkan tabel di dalamnya tanpa keterangan bila semua kolom terlihat', () => {
    render(tabel());
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.queryByText(/Geser tabel ke samping/)).not.toBeInTheDocument();
  });

  it('memberi tahu berapa kolom yang tersembunyi setelah digulir/diukur ulang', () => {
    render(tabel());
    const wadah = screen.getByRole('table').parentElement;
    aturUkuran(wadah, { scrollWidth: 800, clientWidth: 400 });
    fireEvent.scroll(wadah);
    expect(screen.getByText('Geser tabel ke samping untuk 2 kolom lain', { exact: false })).toBeInTheDocument();
  });

  it('keterangan hilang ketika tabel digeser sampai semua kolom terlihat', () => {
    render(tabel());
    const wadah = screen.getByRole('table').parentElement;
    aturUkuran(wadah, { scrollWidth: 800, clientWidth: 400 });
    fireEvent.scroll(wadah);
    expect(screen.getByText(/Geser tabel ke samping/)).toBeInTheDocument();

    aturUkuran(wadah, { scrollWidth: 400, clientWidth: 400 });
    fireEvent.scroll(wadah);
    expect(screen.queryByText(/Geser tabel ke samping/)).not.toBeInTheDocument();
  });

  it('ref yang diberikan menunjuk wadah gulir', () => {
    const ref = { current: null };
    render(<TabelGeser ref={ref}><table><thead><tr><th>A</th></tr></thead></table></TabelGeser>);
    expect(ref.current).toBe(screen.getByRole('table').parentElement);
  });
});
