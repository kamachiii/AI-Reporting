import { useCallback, useMemo, useState } from 'react';

import {
  formatAngka, idUntukSimpan, kategoriEfektif, petaTurunan as buatPetaTurunan, pilihanDariGrant,
  ratakanPohon, samaSet, saringDatar,
} from '../../../utils/kategoriIzin';
import {
  balikId, cariHasil, hitungEfektifCabang, hitungTerpilih, statusSubtree, ubahIds,
} from '../../../utils/rolePerusahaan';

// Pilihan hak kategori satu role di satu cabang: yang dicentang, yang dicabut, lipatan pohon, pencarian,
// dan angka turunannya. Pilihan disinkronkan dari `grant` saat render (kunci reset render-time) dan
// dipindah apa adanya dari RolePerusahaanTab. `tanya` = dialog konfirmasi dari useKonfirmasi.
export default function useHakKategori({ kategori, grant, branch, tanya }) {
  const [dipilih, setDipilih] = useState(() => new Set());
  const [ditolak, setDitolak] = useState(() => new Set());
  const [awal, setAwal] = useState(() => new Set());
  const [awalTolak, setAwalTolak] = useState(() => new Set());
  const [lipat, setLipat] = useState(() => new Set());
  // Saringan tampilan pohon. Katalognya ratusan baris dan satu kategori saja
  // bisa berisi 110 sub, jadi mencari dan menyaring "hanya yang diberikan"
  // adalah cara memeriksa satu role tanpa menggulir seluruh katalog.
  const [cari, setCari] = useState('');
  const [hanyaDiberikan, setHanyaDiberikan] = useState(false);

  const datarKategori = useMemo(() => ratakanPohon(kategori), [kategori]);
  // Satu pohon untuk semua kategori. Dulu kolom sensitif dipisah ke blok sendiri
  // karena dianggap lapisan lain; padahal kategorinya juga buatan admin dan
  // memberinya hanya membuka kolom pada tabel yang topiknya sudah diberikan.
  // Pemisahan itu membuat admin melihat dua daftar untuk satu pekerjaan.
  const saringan = useMemo(
    () => ({ kata: cari, hanyaDiberikan, diberikan: dipilih, tertutup: lipat }),
    [cari, hanyaDiberikan, dipilih, lipat],
  );
  const tampilKategori = useMemo(
    () => saringDatar(datarKategori, saringan), [datarKategori, saringan]);
  // Baris yang benar-benar cocok dengan kata kunci (tanpa leluhur yang hanya
  // ikut tampil sebagai konteks). Inilah sasaran aksi massal: mencari "piutang"
  // lalu memberi atau melepas seluruh hasilnya tanpa 110 klik.
  const hasilCari = useMemo(() => cariHasil(datarKategori, cari), [cari, datarKategori]);
  const kotor = !samaSet(dipilih, awal) || !samaSet(ditolak, awalTolak);

  // Peta id -> seluruh id subtree (diri sendiri + turunan) untuk tri-state.
  const petaTurunan = useMemo(() => buatPetaTurunan(kategori), [kategori]);

  const jumlahTurunan = useCallback((node) => (
    ((petaTurunan.get(node.id) || []).length - 1)
  ), [petaTurunan]);

  const jumlahTerpilih = useCallback((node) => (
    hitungTerpilih(petaTurunan.get(node.id) || [node.id], dipilih)
  ), [dipilih, petaTurunan]);

  const statusNode = useCallback((node) => (
    statusSubtree(petaTurunan.get(node.id) || [node.id], dipilih)
  ), [dipilih, petaTurunan]);

  const efektif = useMemo(() => kategoriEfektif(kategori, dipilih), [kategori, dipilih]);
  const simpanIds = useMemo(() => idUntukSimpan(kategori, dipilih), [kategori, dipilih]);

  // Efek gabungan untuk cabang terpilih: hak cabang ditambahkan di atas hak
  // semua cabang, lalu kategori yang dicabut di cabang itu ditutup.
  const efektifCabang = useMemo(
    () => hitungEfektifCabang({ kategori, branch, ditolak, efektif, grant }),
    [branch, ditolak, efektif, grant, kategori],
  );

  // Satu angka, bukan dua lapisan: sekarang kolom sensitif tampil di pohon yang
  // sama, jadi memisahkan hitungannya hanya akan membuat badge dan footer
  // menjumlah dua daftar yang di layar sudah menyatu.
  const totalEfektif = branch ? efektifCabang.size : efektif.size;
  // Angka di layar untuk role yang sedang dibuka. Badge daftar memakainya
  // supaya tidak ada dua angka berbeda untuk hal yang sama: badge menghitung
  // yang tersimpan, footer menghitung yang di layar.
  const totalDipilih = useMemo(
    () => kategoriEfektif(kategori, dipilih).size,
    [kategori, dipilih],
  );

  // Muat pilihan dari server lalu kembangkan warisan: menyimpan induk berarti seluruh turunannya efektif,
  // jadi tampilan harus mencentang turunannya juga. Disinkronkan saat render ketika grant, cabang, atau
  // katalog berganti (pola React untuk state turunan; effect akan menambah satu render berantai).
  // Nilai awal sengaja `undefined`: render pertama juga menyinkronkan, jadi memasang hook dengan grant yang sudah
  // ada tidak menghasilkan pilihan kosong (yang bila disimpan akan mencabut semua hak).
  const [sumberPilihan, setSumberPilihan] = useState(() => ({ grant: undefined, branch: undefined, kategori: undefined }));
  if (sumberPilihan.grant !== grant || sumberPilihan.branch !== branch || sumberPilihan.kategori !== kategori) {
    setSumberPilihan({ grant, branch, kategori });
    if (grant && kategori.length) {
      const pilihan = pilihanDariGrant(kategori, grant, branch, petaTurunan);
      setDipilih(pilihan.izin);
      setAwal(new Set(pilihan.izin));
      setDitolak(pilihan.tolak);
      setAwalTolak(new Set(pilihan.tolak));
      setLipat(pilihan.lipat);
    }
  }

  const idsSubtree = (node) => petaTurunan.get(node.id) || [node.id];

  const toggleNode = (node) => {
    const ids = idsSubtree(node);
    const penuh = ids.every((id) => dipilih.has(id));
    setDipilih((prev) => ubahIds(prev, ids, !penuh));
  };

  // Cabut hanya untuk cabang: menutup kategori (dan turunannya) di cabang ini
  // walaupun perusahaan memberikannya.
  const toggleTolak = (node) => {
    const ids = idsSubtree(node);
    const sudah = ids.every((id) => ditolak.has(id));
    setDitolak((prev) => ubahIds(prev, ids, !sudah));
    if (!sudah) setDipilih((prev) => ubahIds(prev, ids, false));
  };

  const toggleLipat = (node) => setLipat((prev) => balikId(prev, node.id));

  // Aksi massal atas hasil pencarian. Klik checkbox induk sudah memberi seluruh
  // subtree-nya, tetapi tidak menolong saat yang dicari justru baris yang
  // tersebar di banyak induk (mis. semua view "piutang" di 110 baris `view`):
  // tanpa ini, memberi enam baris berarti enam klik dan mencari posisinya.
  const pilihSemuaHasil = () => {
    if (!hasilCari.length) return;
    setDipilih((prev) => {
      const next = new Set(prev);
      for (const node of hasilCari) for (const id of idsSubtree(node)) next.add(id);
      return next;
    });
  };

  const kosongkanHasil = async () => {
    if (!hasilCari.length) return;
    const ya = await tanya({
      judul: 'Kosongkan hasil pencarian?',
      pesan: `${formatAngka(hasilCari.length)} kategori yang cocok akan dilepas beserta`
        + ' turunannya. Perubahan baru berlaku setelah Anda menekan Simpan hak kategori.',
      teksYa: 'Kosongkan',
    });
    if (!ya) return;
    setDipilih((prev) => {
      const next = new Set(prev);
      for (const node of hasilCari) for (const id of idsSubtree(node)) next.delete(id);
      return next;
    });
  };

  return {
    dipilih, setDipilih, ditolak, setDitolak, awal, awalTolak, lipat, cari, setCari,
    hanyaDiberikan, setHanyaDiberikan,
    datarKategori, tampilKategori, hasilCari, kotor,
    jumlahTurunan, jumlahTerpilih, statusNode,
    efektif, simpanIds, efektifCabang, totalEfektif, totalDipilih,
    toggleNode, toggleTolak, toggleLipat, pilihSemuaHasil, kosongkanHasil,
  };
}
