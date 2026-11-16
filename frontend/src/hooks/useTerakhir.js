import { useState } from 'react';

// Menahan nilai terakhir yang tidak kosong.
//
// Dipakai modal yang selalu ter-mount (supaya animasi keluarnya sempat
// berjalan): pemanggil mengosongkan prop datanya begitu modal ditutup, dan
// tanpa ini isi panel berkedip menjadi kosong selagi memudar.
//
// Penyesuaian keadaan dilakukan saat render (pola resmi React), bukan di dalam
// effect, supaya tidak ada render antara yang sempat menampilkan isi kosong.
export default function useTerakhir(nilai) {
  const [simpan, setSimpan] = useState(nilai);
  if (nilai && nilai !== simpan) setSimpan(nilai);
  return nilai || simpan;
}
