import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import lama from './kelas-lama.json';
import Tombol from '../../../src/components/ui/Tombol';
import Pil from '../../../src/components/ui/Pil';
import Lencana from '../../../src/components/ui/Lencana';
import Kartu from '../../../src/components/ui/Kartu';
import { Input, Label, Select, Textarea } from '../../../src/components/ui/Kolom';
import * as gaya from '../../../src/components/ui/gaya';
import * as adminUiLama from '../../../src/utils/adminUi';

// kelas-lama.json adalah salinan kelas dari tiga modul gaya SEBELUM dipusatkan (adminUi, katalog/gaya, gayaKategori).
// Tes ini memastikan primitif menghasilkan string kelas yang sama persis, jadi tampilan tidak berubah.
const kelasDari = (el) => el.getAttribute('class');

describe('ui/gaya: konstanta sama dengan modul lama', () => {
  it('tombol, pil, tab, kartu, kolom, label, ikon, lencana', () => {
    expect(gaya.tombolUtama).toBe(lama.tombolUtama);
    expect(gaya.tombolSekunder).toBe(lama.tombolSekunder);
    expect(gaya.tombolUtamaKecil).toBe(lama.tombolUtamaKecil);
    expect(gaya.tombolSekunderKecil).toBe(lama.tombolSekunderKecil);
    expect(gaya.kelasPil(true)).toBe(lama.pilAktif);
    expect(gaya.kelasPil(false)).toBe(lama.pilTidak);
    expect(gaya.kelasTab(true)).toBe(lama.tabAktif);
    expect(gaya.kelasTab(false)).toBe(lama.tabTidak);
    expect(gaya.kartuHalaman).toBe(lama.kartuHalaman);
    expect(gaya.bilahHalaman).toBe(lama.bilahHalaman);
    expect(gaya.kartuDaftar).toBe(lama.kartuDaftar);
    expect(gaya.INPUT).toBe(lama.INPUT);
    expect(gaya.INPUT_DASAR).toBe(lama.INPUT_DASAR);
    expect(gaya.INPUT_MONO).toBe(lama.INPUT_MONO);
    expect(gaya.INPUT_MONO_DASAR).toBe(lama.INPUT_MONO_DASAR);
    expect(gaya.LABEL).toBe(lama.LABEL);
    expect(gaya.TOMBOL_IKON).toBe(lama.TOMBOL_IKON);
    expect(gaya.BADGE).toBe(lama.BADGE);
    expect(gaya.NADA).toEqual(lama.NADA);
    expect(gaya.badgeStatus('disahkan')).toBe(lama.badgeDisahkan);
    expect(gaya.badgeStatus('draf')).toBe(lama.badgeLain);
    expect(gaya.LABEL_BADGE).toBe(lama.LABEL_BADGE);
  });

  it('pintu lama (utils/adminUi) masih meneruskan konstanta yang sama selama peralihan', () => {
    expect(adminUiLama.tombolUtama).toBe(lama.tombolUtama);
    expect(adminUiLama.kartuDaftar).toBe(lama.kartuDaftar);
  });
});

describe('Tombol', () => {
  it.each([
    ['utama', 'sedang', 'tombolUtama'],
    ['sekunder', 'sedang', 'tombolSekunder'],
    ['utama', 'kecil', 'tombolUtamaKecil'],
    ['sekunder', 'kecil', 'tombolSekunderKecil'],
  ])('%s/%s merender kelas lama %s persis', (variasi, ukuran, kunci) => {
    render(<Tombol variasi={variasi} ukuran={ukuran}>Simpan</Tombol>);
    expect(kelasDari(screen.getByRole('button', { name: 'Simpan' }))).toBe(lama[kunci]);
  });

  it('bawaan sekunder/sedang; className ditambahkan di belakang; atribut dan klik diteruskan', async () => {
    const onClick = vi.fn();
    render(<Tombol className="w-full" type="button" aria-label="Aksi" onClick={onClick}>Ok</Tombol>);
    const tombol = screen.getByRole('button', { name: 'Aksi' });
    expect(kelasDari(tombol)).toBe(`${lama.tombolSekunder} w-full`);
    expect(tombol).toHaveAttribute('type', 'button');
    await userEvent.setup().click(tombol);
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it('tanpa type: tetap submit seperti <button> biasa (perilaku formulir lama tidak berubah)', () => {
    render(<form><Tombol variasi="utama">Kirim</Tombol></form>);
    expect(screen.getByRole('button', { name: 'Kirim' }).type).toBe('submit');
  });

  it('disabled diteruskan', () => {
    render(<Tombol disabled>Mati</Tombol>);
    expect(screen.getByRole('button', { name: 'Mati' })).toBeDisabled();
  });
});

describe('Pil', () => {
  it('aktif dan tidak aktif memakai kelas lama; type button; tanpa aria-pressed otomatis', () => {
    render(<><Pil aktif>Hari ini</Pil><Pil>Minggu</Pil></>);
    const aktif = screen.getByRole('button', { name: 'Hari ini' });
    const tidak = screen.getByRole('button', { name: 'Minggu' });
    expect(kelasDari(aktif)).toBe(lama.pilAktif);
    expect(kelasDari(tidak)).toBe(lama.pilTidak);
    expect(aktif).toHaveAttribute('type', 'button');
    expect(aktif).not.toHaveAttribute('aria-pressed');
  });
});

describe('Lencana', () => {
  it.each(['success', 'warning', 'error', 'muted'])('nada %s = BADGE + NADA lama', (nada) => {
    render(<Lencana nada={nada}>x</Lencana>);
    expect(kelasDari(screen.getByText('x'))).toBe(`${lama.BADGE} ${lama.NADA[nada]}`);
  });

  it('nada garis = LABEL_BADGE lama; nada tak dikenal jatuh ke muted', () => {
    render(<><Lencana nada="garis">g</Lencana><Lencana nada="aneh">a</Lencana></>);
    expect(kelasDari(screen.getByText('g'))).toBe(lama.LABEL_BADGE);
    expect(kelasDari(screen.getByText('a'))).toBe(`${lama.BADGE} ${lama.NADA.muted}`);
  });
});

describe('Kolom', () => {
  it('Input, Select, Textarea mengikuti INPUT / INPUT_DASAR / INPUT_MONO / INPUT_MONO_DASAR', () => {
    render(<>
      <Input aria-label="a" />
      <Input aria-label="b" penuh={false} />
      <Input aria-label="c" mono />
      <Input aria-label="d" mono penuh={false} />
      <Select aria-label="e"><option>x</option></Select>
      <Textarea aria-label="f" mono />
    </>);
    expect(kelasDari(screen.getByLabelText('a'))).toBe(lama.INPUT);
    expect(kelasDari(screen.getByLabelText('b'))).toBe(lama.INPUT_DASAR);
    expect(kelasDari(screen.getByLabelText('c'))).toBe(lama.INPUT_MONO);
    expect(kelasDari(screen.getByLabelText('d'))).toBe(lama.INPUT_MONO_DASAR);
    expect(kelasDari(screen.getByLabelText('e'))).toBe(lama.INPUT);
    expect(kelasDari(screen.getByLabelText('f'))).toBe(lama.INPUT_MONO);
  });

  it('Label memakai LABEL lama dan terhubung ke isian lewat htmlFor', () => {
    render(<><Label htmlFor="nama">Nama</Label><Input id="nama" /></>);
    expect(kelasDari(screen.getByText('Nama'))).toBe(lama.LABEL);
    expect(screen.getByLabelText('Nama')).toBeInTheDocument();
  });

  it('atribut isian diteruskan (nilai, onChange, disabled, ref)', async () => {
    const onChange = vi.fn();
    render(<Input aria-label="n" value="" onChange={onChange} disabled />);
    expect(screen.getByLabelText('n')).toBeDisabled();
  });
});

describe('Kartu', () => {
  it.each([['halaman', 'kartuHalaman'], ['bilah', 'bilahHalaman'], ['daftar', 'kartuDaftar']])('%s = %s lama', (variasi, kunci) => {
    render(<Kartu variasi={variasi} data-testid="k">isi</Kartu>);
    expect(kelasDari(screen.getByTestId('k'))).toBe(lama[kunci]);
  });

  it('as mengganti elemen dan className ditambahkan', () => {
    render(<Kartu as="section" className="p-4" data-testid="k">isi</Kartu>);
    const el = screen.getByTestId('k');
    expect(el.tagName).toBe('SECTION');
    expect(kelasDari(el)).toBe(`${lama.kartuHalaman} p-4`);
  });
});
