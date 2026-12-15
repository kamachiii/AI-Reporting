import { describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import KartuTabel from '../../../src/components/Admin/common/KartuTabel';
import KolomUrut from '../../../src/components/Admin/common/KolomUrut';

const kepala = (onUrut = () => {}) => (
  <>
    <KolomUrut kunci="nama" urutan={{ key: 'nama', direction: 'asc' }} onUrut={onUrut}>Nama</KolomUrut>
    <th scope="col">Aksi</th>
  </>
);

describe('KartuTabel', () => {
  it('menampilkan kepala kartu, judul kolom, dan baris yang diberikan sebagai children', () => {
    render(
      <KartuTabel judul="Perusahaan" jumlah={2} label="Tabel perusahaan" kepala={kepala()}>
        <tr><td>Acme</td><td>-</td></tr>
        <tr><td>Beta</td><td>-</td></tr>
      </KartuTabel>,
    );
    const kartu = screen.getByRole('region', { name: 'Tabel perusahaan' });
    expect(within(kartu).getByRole('banner')).toHaveTextContent('Perusahaan');
    expect(within(kartu).getAllByRole('columnheader').map((th) => th.textContent.trim())).toEqual(['Nama', 'Aksi']);
    expect(within(kartu).getAllByRole('row')).toHaveLength(3); // judul kolom + 2 baris
    expect(within(kartu).getByRole('cell', { name: 'Acme' })).toBeInTheDocument();
  });

  it('judul kolom yang bisa diurutkan meneruskan klik ke pemanggil', async () => {
    const onUrut = vi.fn();
    render(<KartuTabel judul="P" jumlah={0} kepala={kepala(onUrut)}><tr><td>a</td><td>b</td></tr></KartuTabel>);
    await userEvent.setup().click(screen.getByRole('button', { name: 'Nama' }));
    expect(onUrut).toHaveBeenCalledWith('nama');
  });

  it('tanpa paginasi tidak ada bilah halaman', () => {
    render(<KartuTabel judul="P" jumlah={1} kepala={kepala()}><tr><td>a</td><td>b</td></tr></KartuTabel>);
    expect(screen.queryByText(/Halaman \d+ dari/)).not.toBeInTheDocument();
  });

  it('dengan paginasi menampilkan bilah halaman yang berfungsi', async () => {
    const onChange = vi.fn();
    render(
      <KartuTabel judul="P" jumlah={25} kepala={kepala()}
        paginasi={{ page: 1, totalPages: 3, totalItems: 25, pageSize: 10, onChange }}>
        <tr><td>a</td><td>b</td></tr>
      </KartuTabel>,
    );
    expect(screen.getByText('Halaman 1 dari 3')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Halaman berikutnya' }));
    expect(onChange).toHaveBeenCalledWith(2);
  });

  it('kolomGrup diteruskan ke dalam tabel', () => {
    const { container } = render(
      <KartuTabel judul="P" jumlah={0} kepala={kepala()} kolomGrup={<colgroup><col data-uji="kolom" /></colgroup>}>
        <tr><td>a</td><td>b</td></tr>
      </KartuTabel>,
    );
    expect(container.querySelector('table > colgroup > col[data-uji="kolom"]')).toBeInTheDocument();
  });

  it('kontainerRef menunjuk wadah gulir tabel', () => {
    const ref = { current: null };
    render(<KartuTabel judul="P" jumlah={0} kepala={kepala()} kontainerRef={ref}><tr><td>a</td><td>b</td></tr></KartuTabel>);
    expect(ref.current).toBeInstanceOf(HTMLElement);
    expect(ref.current.querySelector('table')).toBeInTheDocument();
  });
});
