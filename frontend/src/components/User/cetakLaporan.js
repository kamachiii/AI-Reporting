import css from './cetakLaporan.css?inline';

const tunggu = (ms) => new Promise((resolve) => { window.setTimeout(resolve, ms); });

function salinGaya(tujuan) {
  const menunggu = [];
  document.querySelectorAll('link[rel="stylesheet"], style').forEach((node) => {
    if (node.tagName === 'LINK') {
      const link = tujuan.createElement('link');
      link.rel = 'stylesheet';
      link.href = node.href;
      menunggu.push(new Promise((resolve) => { link.onload = resolve; link.onerror = resolve; }));
      tujuan.head.appendChild(link);
    } else tujuan.head.appendChild(tujuan.importNode(node, true));
  });
  const cetak = tujuan.createElement('style');
  cetak.textContent = css;
  tujuan.head.appendChild(cetak);
  return Promise.all(menunggu);
}

// Mencetak satu elemen lewat iframe tersembunyi. Dialog modal berada di lapisan teratas browser dan terpotong
// oleh tinggi layar, jadi isi laporan disalin ke dokumen sendiri yang mengalir seperti halaman biasa.
export async function cetakLaporan(elemen, judul) {
  if (!elemen) return;
  const frame = document.createElement('iframe');
  frame.setAttribute('aria-hidden', 'true');
  frame.tabIndex = -1;
  frame.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden';
  document.body.appendChild(frame);
  const dokumen = frame.contentDocument;
  dokumen.title = judul;
  dokumen.documentElement.lang = 'id';
  try {
    await salinGaya(dokumen);
    const salinan = dokumen.importNode(elemen, true);
    salinan.removeAttribute('id');
    dokumen.body.appendChild(salinan);
    // Grafik mengukur diri dari lebar wadah; beri satu putaran agar ukurannya terpasang sebelum dicetak.
    await tunggu(300);
    const jendela = frame.contentWindow;
    const bersihkan = () => { frame.remove(); };
    jendela.addEventListener('afterprint', bersihkan, { once: true });
    window.setTimeout(bersihkan, 5 * 60 * 1000);
    jendela.focus();
    jendela.print();
  } catch (error) {
    frame.remove();
    throw error;
  }
}
