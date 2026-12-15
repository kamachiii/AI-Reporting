import { useEffect, useRef, useState } from 'react';

import useTinggiLayar from '../../../hooks/useTinggiLayar';
import { batasKartuAwal, hitungBatasKartu } from '../../../utils/rolePerusahaan';

// Tinggi kartu hak kategori, dibatasi dari posisi kartu itu sendiri di layar (bukan angka tetap).
// Kartunya kolom flex: daftar yang menggulir, footer menetap di dasar kartu, sehingga tombol
// "Simpan hak kategori" tetap terlihat. Dipindah apa adanya dari RolePerusahaanTab.
// Mengembalikan ref kartu dan ref daftar (dipasang di RolePerusahaanHakPanel) serta batasnya dalam px.
export default function useBatasKartu({ memuat, memuatGrant, jumlahPerusahaan, branch }) {
  // Tinggi layar dipakai untuk membatasi wadah pohon kategori. Katalognya
  // ratusan baris dan sebelumnya memanjang bebas.
  const tinggiLayar = useTinggiLayar();
  const kartuRef = useRef(null);
  const daftarRef = useRef(null);
  const [batasKartu, setBatasKartu] = useState(
    () => batasKartuAwal(typeof window === 'undefined' ? 900 : window.innerHeight));
  useEffect(() => {
    const hitung = () => {
      const el = kartuRef.current;
      if (!el) return;
      const atas = el.getBoundingClientRect().top + window.scrollY;
      // Tinggi bagian tetap kartu (judul, keterangan, saringan, footer) diukur,
      // bukan ditebak. Kalau ruang layar lebih kecil daripada kebutuhan itu,
      // daftar dulu yang dikorbankan sampai tingginya 0 dan kategorinya hilang
      // sama sekali (terjadi pada jendela 1209x645: daftar tinggal 16 px).
      // Karena itu batas kartu tidak boleh lebih pendek dari bagian tetap + 240.
      const daftar = daftarRef.current;
      const tetap = daftar
        ? Math.round(el.getBoundingClientRect().height - daftar.getBoundingClientRect().height)
        : 0;
      setBatasKartu(hitungBatasKartu({ tinggiLayar, atas, tetap }));
    };
    hitung();
    window.addEventListener('resize', hitung);
    return () => window.removeEventListener('resize', hitung);
    // `memuat` ikut jadi dependensi: saat komponen pertama kali dirender ia
    // masih menampilkan keadaan "memuat", jadi kartunya belum ada di DOM dan
    // pengukuran pertama tidak mengenai apa pun.
  }, [tinggiLayar, memuat, memuatGrant, jumlahPerusahaan, branch]);

  return { kartuRef, daftarRef, batasKartu };
}
