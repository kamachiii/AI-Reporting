import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { bolehKembalikanFokus, elemenFokus, fokusAwal, tujuanTab } from '../../../utils/fokusModal';

// Wadah modal bersama: latar menggelap dan panel menyusut/membesar halus.
//
// Kenapa tidak memakai AnimatePresence seperti modal lain: animasi keluarnya
// pernah tidak pernah selesai dan meninggalkan lapisan transparan di z-60 yang
// menelan seluruh klik halaman. Di sini masa tampil dikendalikan waktu, bukan
// callback animasi — begitu DURASI lewat, elemen benar-benar dilepas dari DOM.
//
// Perubahan keadaan dijadwalkan lewat requestAnimationFrame, bukan langsung di
// badan effect: keadaan awal harus sempat dilukis sebelum transisi masuk, dan
// setState sinkron di dalam effect memicu render berantai.
const DURASI = 180;

// Letak panel. `tengah` mengecil/membesar halus di tengah layar; `kiri` dan `kanan` adalah panel samping setinggi layar
// yang bergeser sedikit sambil memudar (laci riwayat, panel detail). Lebar panel samping diatur pemanggil lewat panelClassName.
const POSISI = {
  tengah: { wadah: 'items-center justify-center p-4', panel: 'w-full min-w-0', awal: 'scale(0.96)', akhir: 'scale(1)' },
  kiri: { wadah: 'items-stretch justify-start', panel: 'h-dvh max-w-[calc(100vw-1rem)]', awal: 'translateX(-12px)', akhir: 'translateX(0)' },
  kanan: { wadah: 'items-stretch justify-end', panel: 'h-dvh max-w-full', awal: 'translateX(12px)', akhir: 'translateX(0)' },
};

// Kunci gulir halaman selama ada modal terbuka.
//
// Tanpa ini roda tetikus di atas latar modal tetap menggulir halaman di
// belakangnya, sehingga isi modal bergeser dari konteksnya. Dihitung, bukan
// boolean: pemilih data bisa dibuka di atas modal lain, dan menutup yang atas
// tidak boleh membuka kunci selagi yang bawah masih terbuka.
let kunciTerbuka = 0;
let gayaSemula = null;

function kunciGulir() {
  if (kunciTerbuka === 0) {
    const gaya = document.body.style;
    gayaSemula = { overflow: gaya.overflow, paddingRight: gaya.paddingRight };
    // Lebar bilah gulir dikompensasi supaya halaman tidak melompat saat
    // gulirnya hilang.
    const lebarBilah = window.innerWidth - document.documentElement.clientWidth;
    gaya.overflow = 'hidden';
    if (lebarBilah > 0) gaya.paddingRight = `${lebarBilah}px`;
  }
  kunciTerbuka += 1;
}

function lepasGulir() {
  kunciTerbuka = Math.max(0, kunciTerbuka - 1);
  if (kunciTerbuka === 0 && gayaSemula) {
    document.body.style.overflow = gayaSemula.overflow;
    document.body.style.paddingRight = gayaSemula.paddingRight;
    gayaSemula = null;
  }
}

// Tumpukan modal terbuka, yang terakhir di atas. Escape hanya menutup modal
// teratas: tanpa ini pemilih data yang dibuka di atas formulir ikut menutup
// formulirnya, karena semua modal mendengar keydown di window.
const tumpukan = [];

export default function ModalFrame({
  open,
  onClose,
  children,
  labelId,
  zClass = 'z-50',
  panelClassName = '',
  sibuk = false,
  tutupDiLatar = true,
  posisi = 'tengah',
  fokusAwal: selektorFokus = null,
  pertahankan = false,
  latar = 50,
  label,
}) {
  const letak = POSISI[posisi] || POSISI.tengah;
  const [tampil, setTampil] = useState(open);
  const [aktif, setAktif] = useState(false);
  const timer = useRef(null);
  const frames = useRef([]);
  const token = useRef(null);
  if (token.current === null) token.current = {};
  const panel = useRef(null);
  const pemicu = useRef(null);
  // Panel baru terpasang setelah effect pembuka berjalan, jadi dibaca saat dibutuhkan, bukan disalin di awal.
  // Panel terakhir yang pernah terpasang tetap diingat: pada StrictMode (dev) ref dilepas sesaat saat effect
  // disimulasikan lepas-pasang, padahal fokus masih berada di dalam panel itu.
  const panelTerakhir = useRef(null);
  const panelSekarang = useCallback(() => panel.current || panelTerakhir.current, []);

  useEffect(() => {
    const batal = () => frames.current.forEach(cancelAnimationFrame);
    batal();
    window.clearTimeout(timer.current);

    if (open) {
      frames.current = [
        requestAnimationFrame(() => {
          setTampil(true);
          frames.current[1] = requestAnimationFrame(() => setAktif(true));
        }),
      ];
      return batal;
    }

    frames.current = [requestAnimationFrame(() => setAktif(false))];
    timer.current = window.setTimeout(() => setTampil(false), DURASI);
    return batal;
  }, [open]);

  useEffect(() => {
    if (!open) return undefined;
    kunciGulir();
    return lepasGulir;
  }, [open]);

  // Fokus (review 3.11): pemicu dicatat saat dibuka dan menerima fokus lagi saat ditutup atau dilepas.
  useEffect(() => {
    if (!open) return undefined;
    pemicu.current = document.activeElement;
    return () => {
      const asal = pemicu.current;
      pemicu.current = null;
      if (bolehKembalikanFokus(asal, document.activeElement, panelSekarang(), document.body)) {
        asal.focus({ preventScroll: true });
      }
    };
  }, [open, panelSekarang]);

  // Fokus masuk ke dialog setelah panel terpasang. Elemen anak yang memakai autoFocus sudah lebih dulu
  // memegang fokus dan tidak direbut.
  useEffect(() => {
    if (!open || !tampil || !panel.current) return;
    panelTerakhir.current = panel.current;
    if (panel.current.contains(document.activeElement)) return;
    // `fokusAwal` (selektor) memilih elemen pertama yang diinginkan pemanggil, mis. judul atau kolom isian utama.
    const pilihan = selektorFokus ? panel.current.querySelector(selektorFokus) : null;
    (pilihan || fokusAwal(panel.current))?.focus({ preventScroll: true });
  }, [open, tampil, selektorFokus]);

  useEffect(() => {
    if (!open) return undefined;
    const milik = token.current;
    tumpukan.push(milik);
    return () => {
      const i = tumpukan.lastIndexOf(milik);
      if (i >= 0) tumpukan.splice(i, 1);
    };
  }, [open]);

  useEffect(() => () => {
    frames.current.forEach(cancelAnimationFrame);
    window.clearTimeout(timer.current);
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => {
      if (tumpukan[tumpukan.length - 1] !== token.current) return;
      if (event.key === 'Tab' && panel.current) {
        // Tab dan Shift+Tab berputar di dalam dialog teratas.
        const tujuan = tujuanTab(elemenFokus(panel.current), document.activeElement, event.shiftKey);
        if (tujuan) {
          event.preventDefault();
          (tujuan === 'panel' ? panel.current : tujuan).focus();
        }
        return;
      }
      if (event.key !== 'Escape') return;
      // preventDefault menandai Escape sudah dipakai: pintasan halaman
      // (useAdminShortcuts, di document) melewati event yang defaultPrevented,
      // jadi tidak ikut menutup formulir di bawah pemilih.
      event.preventDefault();
      if (!sibuk) {
        event.stopPropagation();
        onClose?.();
      }
    };
    // Fase capture: berjalan sebelum pendengar keydown di document.
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [open, sibuk, onClose]);

  // `pertahankan`: isi tetap terpasang (disembunyikan) selagi tertutup, untuk modal yang harus menyimpan keadaan
  // isinya antar pembukaan. Tanpa itu isi dilepas begitu animasi keluar selesai.
  if (!tampil && !pertahankan) return null;

  // <dialog> bawaan yang dibuka sebagai modal berada di lapisan teratas browser;
  // z-index berapa pun tidak bisa menembusnya. Bila ada yang terbuka, modal ini ikut
  // masuk ke dalam dialog paling atas supaya tidak tertutup dan tetap bisa diklik.
  const wadah = [...document.querySelectorAll('dialog[open]')].pop() || document.body;

  // Dirender lewat portal ke body: panel modal memakai transform untuk animasi,
  // dan transform membuat elemen `fixed` di dalamnya (mis. pemilih data di dalam
  // formulir) terkurung di kotak panel, bukan menutupi layar.
  return createPortal(
    <div
      role="presentation"
      onClick={(event) => {
        if (tutupDiLatar && !sibuk && event.target === event.currentTarget) onClose?.();
      }}
      className={`fixed inset-0 flex ${letak.wadah} ${zClass}`}
      style={{
        backgroundColor: `color-mix(in srgb, var(--color-scrim) ${aktif ? latar : 0}%, transparent)`,
        transition: `background-color ${DURASI}ms ease`,
        display: tampil ? undefined : 'none',
      }}
    >
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelId}
        aria-label={labelId ? undefined : label}
        tabIndex={-1}
        className={`${letak.panel} outline-none ${panelClassName}`}
        style={{
          opacity: aktif ? 1 : 0,
          transform: aktif ? letak.akhir : letak.awal,
          transition: `opacity ${DURASI}ms ease, transform ${DURASI}ms ease`,
        }}
      >
        {children}
      </div>
    </div>,
    wadah,
  );
}
