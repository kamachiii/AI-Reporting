import { StrictMode, useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ModalFrame from '../../../src/components/Admin/common/ModalFrame';

// jsdom tidak punya tata letak: getClientRects() selalu kosong sehingga semua elemen dianggap tak terlihat oleh
// pengelola fokus. Untuk tes fokus, elemen dibuat "terlihat" seperti di peramban sungguhan.
function anggapTerlihat() {
  vi.spyOn(Element.prototype, 'getClientRects').mockImplementation(() => [{}]);
}

function Contoh({ awal = true, sibuk = false, tutupDiLatar, onTutup }) {
  const [buka, setBuka] = useState(awal);
  return (
    <div>
      <button type="button" onClick={() => setBuka(true)}>Buka modal</button>
      <ModalFrame
        open={buka}
        onClose={() => { onTutup?.(); setBuka(false); }}
        labelId="judul-uji"
        sibuk={sibuk}
        tutupDiLatar={tutupDiLatar}
      >
        <h2 id="judul-uji">Judul Uji</h2>
        <button type="button">Aksi pertama</button>
        <button type="button">Aksi kedua</button>
      </ModalFrame>
    </div>
  );
}

describe('ModalFrame', () => {
  it('tidak menampilkan apa pun selagi tertutup', () => {
    render(<Contoh awal={false} />);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('menampilkan dialog bernama sesuai labelId dan isinya saat terbuka', async () => {
    render(<Contoh />);
    const dialog = await screen.findByRole('dialog', { name: 'Judul Uji' });
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(screen.getByRole('button', { name: 'Aksi pertama' })).toBeInTheDocument();
  });

  it('membuka lewat pemicu dan melepas dialog dari DOM setelah ditutup', async () => {
    const pengguna = userEvent.setup();
    render(<Contoh awal={false} />);
    await pengguna.click(screen.getByRole('button', { name: 'Buka modal' }));
    expect(await screen.findByRole('dialog')).toBeInTheDocument();
    await pengguna.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('Escape menutup modal dengan memanggil onClose sekali', async () => {
    const onTutup = vi.fn();
    const pengguna = userEvent.setup();
    render(<Contoh onTutup={onTutup} />);
    await screen.findByRole('dialog');
    await pengguna.keyboard('{Escape}');
    expect(onTutup).toHaveBeenCalledTimes(1);
  });

  it('klik pada latar menutup, tetapi klik di dalam panel tidak', async () => {
    const onTutup = vi.fn();
    const pengguna = userEvent.setup();
    render(<Contoh onTutup={onTutup} />);
    const dialog = await screen.findByRole('dialog');
    await pengguna.click(screen.getByRole('heading', { name: 'Judul Uji' }));
    expect(onTutup).not.toHaveBeenCalled();
    await pengguna.click(dialog.parentElement); // elemen latar (role=presentation)
    expect(onTutup).toHaveBeenCalledTimes(1);
  });

  it('tutupDiLatar=false membuat klik latar diabaikan, Escape tetap menutup', async () => {
    const onTutup = vi.fn();
    const pengguna = userEvent.setup();
    render(<Contoh tutupDiLatar={false} onTutup={onTutup} />);
    const dialog = await screen.findByRole('dialog');
    await pengguna.click(dialog.parentElement);
    expect(onTutup).not.toHaveBeenCalled();
    await pengguna.keyboard('{Escape}');
    expect(onTutup).toHaveBeenCalledTimes(1);
  });

  it('sibuk mencegah penutupan lewat Escape maupun klik latar', async () => {
    const onTutup = vi.fn();
    const pengguna = userEvent.setup();
    render(<Contoh sibuk onTutup={onTutup} />);
    const dialog = await screen.findByRole('dialog');
    await pengguna.keyboard('{Escape}');
    await pengguna.click(dialog.parentElement);
    expect(onTutup).not.toHaveBeenCalled();
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('Escape hanya menutup modal teratas ketika ada dua modal bertumpuk', async () => {
    const tutupBawah = vi.fn();
    const tutupAtas = vi.fn();
    const pengguna = userEvent.setup();
    const { rerender } = render(
      <>
        <ModalFrame open onClose={tutupBawah} labelId="bawah"><h2 id="bawah">Bawah</h2></ModalFrame>
        <ModalFrame open={false} onClose={tutupAtas} labelId="atas"><h2 id="atas">Atas</h2></ModalFrame>
      </>,
    );
    await screen.findByRole('dialog', { name: 'Bawah' });
    rerender(
      <>
        <ModalFrame open onClose={tutupBawah} labelId="bawah"><h2 id="bawah">Bawah</h2></ModalFrame>
        <ModalFrame open onClose={tutupAtas} labelId="atas"><h2 id="atas">Atas</h2></ModalFrame>
      </>,
    );
    await screen.findByRole('dialog', { name: 'Atas' });

    await pengguna.keyboard('{Escape}');
    expect(tutupAtas).toHaveBeenCalledTimes(1);
    expect(tutupBawah).not.toHaveBeenCalled();
  });

  it('Escape yang menutup modal tidak sampai ke pendengar pintasan halaman di document', async () => {
    const diterima = vi.fn();
    document.addEventListener('keydown', diterima);
    try {
      const pengguna = userEvent.setup();
      render(<Contoh />);
      await screen.findByRole('dialog');
      await pengguna.keyboard('{Escape}');
      expect(diterima).not.toHaveBeenCalled();
    } finally {
      document.removeEventListener('keydown', diterima);
    }
  });

  it('pada modal sibuk Escape tetap ditandai terpakai (defaultPrevented) agar pintasan halaman melewatinya', async () => {
    const dipakai = [];
    const catat = (e) => dipakai.push(e.defaultPrevented);
    document.addEventListener('keydown', catat);
    try {
      const pengguna = userEvent.setup();
      render(<Contoh sibuk />);
      await screen.findByRole('dialog');
      await pengguna.keyboard('{Escape}');
      expect(dipakai).toEqual([true]);
    } finally {
      document.removeEventListener('keydown', catat);
    }
  });

  it('mengunci gulir halaman selama terbuka dan memulihkannya setelah tertutup', async () => {
    document.body.style.overflow = 'auto';
    const pengguna = userEvent.setup();
    render(<Contoh />);
    await screen.findByRole('dialog');
    expect(document.body.style.overflow).toBe('hidden');
    await pengguna.keyboard('{Escape}');
    await waitFor(() => expect(document.body.style.overflow).toBe('auto'));
    document.body.style.overflow = '';
  });

  it('kunci gulir bertahan sampai modal terakhir ditutup', async () => {
    const { rerender } = render(
      <>
        <ModalFrame open onClose={() => {}} labelId="a"><h2 id="a">A</h2></ModalFrame>
        <ModalFrame open onClose={() => {}} labelId="b"><h2 id="b">B</h2></ModalFrame>
      </>,
    );
    await screen.findByRole('dialog', { name: 'B' });
    rerender(
      <>
        <ModalFrame open onClose={() => {}} labelId="a"><h2 id="a">A</h2></ModalFrame>
        <ModalFrame open={false} onClose={() => {}} labelId="b"><h2 id="b">B</h2></ModalFrame>
      </>,
    );
    expect(document.body.style.overflow).toBe('hidden');
    rerender(
      <>
        <ModalFrame open={false} onClose={() => {}} labelId="a"><h2 id="a">A</h2></ModalFrame>
        <ModalFrame open={false} onClose={() => {}} labelId="b"><h2 id="b">B</h2></ModalFrame>
      </>,
    );
    expect(document.body.style.overflow).not.toBe('hidden');
  });

  describe('fokus', () => {
    it('memindahkan fokus ke elemen interaktif pertama di dalam dialog', async () => {
      anggapTerlihat();
      render(<Contoh />);
      await screen.findByRole('dialog');
      await waitFor(() => expect(screen.getByRole('button', { name: 'Aksi pertama' })).toHaveFocus());
    });

    it('tidak merebut fokus dari anak yang sudah fokus sendiri', async () => {
      anggapTerlihat();
      render(
        <ModalFrame open onClose={() => {}} labelId="x">
          <h2 id="x">Judul</h2>
          <button type="button">Satu</button>
          <input aria-label="Kolom" autoFocus />
        </ModalFrame>,
      );
      await screen.findByRole('dialog');
      await waitFor(() => expect(screen.getByLabelText('Kolom')).toHaveFocus());
    });

    it('Tab berputar di dalam dialog: dari elemen terakhir kembali ke yang pertama, dan sebaliknya', async () => {
      anggapTerlihat();
      const pengguna = userEvent.setup();
      render(<Contoh />);
      await screen.findByRole('dialog');
      const pertama = screen.getByRole('button', { name: 'Aksi pertama' });
      const kedua = screen.getByRole('button', { name: 'Aksi kedua' });
      await waitFor(() => expect(pertama).toHaveFocus());
      await pengguna.tab({ shift: true });
      expect(kedua).toHaveFocus();
      await pengguna.tab();
      expect(pertama).toHaveFocus();
    });

    it('mengembalikan fokus ke pemicu setelah dialog ditutup', async () => {
      anggapTerlihat();
      const pengguna = userEvent.setup();
      render(<Contoh awal={false} />);
      const pemicu = screen.getByRole('button', { name: 'Buka modal' });
      await pengguna.click(pemicu);
      await screen.findByRole('dialog');
      await waitFor(() => expect(screen.getByRole('button', { name: 'Aksi pertama' })).toHaveFocus());
      await pengguna.keyboard('{Escape}');
      await waitFor(() => expect(pemicu).toHaveFocus());
    });

    it('mengembalikan fokus ke pemicu juga saat dialog langsung terpasang dalam keadaan terbuka (StrictMode)', async () => {
      anggapTerlihat();
      const pengguna = userEvent.setup();
      function Induk() {
        const [dialog, setDialog] = useState(false);
        return (
          <>
            <button type="button" onClick={() => setDialog(true)}>Pemicu langsung</button>
            {dialog && <ModalFrame open onClose={() => setDialog(false)} labelId="j"><h2 id="j">J</h2><input aria-label="isian" /></ModalFrame>}
          </>
        );
      }
      render(<StrictMode><Induk /></StrictMode>);
      const pemicu = screen.getByRole('button', { name: 'Pemicu langsung' });
      await pengguna.click(pemicu);
      await waitFor(() => expect(screen.getByLabelText('isian')).toHaveFocus());
      await pengguna.keyboard('{Escape}');
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
      expect(pemicu).toHaveFocus();
    });
  });
});
