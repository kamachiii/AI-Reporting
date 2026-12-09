# Rancangan C: lapisan semantik (usulan, belum diputuskan)

Status: usulan 9 Des 2026. Belum ada kode. Perlu keputusan pengguna sebelum dikerjakan.

## Masalah yang mau diselesaikan

Pendekatan B (commit 359225e) memberi model rumus metrik dan syarat wajib dalam bentuk teks prompt. Setelah itu
model tetap menulis SQL dari nol, dan gerbang memeriksa apakah syaratnya ikut. Akibatnya:

- kebenaran angka resmi masih bergantung pada kepatuhan model terhadap prompt, dan gerbang hanya menangkap
  kesalahan yang aturannya sudah ditulis;
- setiap tolakan membuat percobaan ulang, sehingga panggilan AI dan waktu bertambah (eval #1025: 2 panggilan,
  ~55 ribu token per pertanyaan);
- syarat yang sama ditulis di tiga tempat: prompt, gerbang, dan SQL acuan golden set.

## Usulan

Untuk pertanyaan yang seluruhnya tercakup katalog (metrik disahkan + dimensi + periode + filter sederhana),
model tidak menulis SQL. Model hanya memilih:

```
{metrik: ["omzet_penjualan"], dimensi: ["salesman"], periode: {dari, sampai}, filter: [...], urut, batas}
```

Lalu kode deterministik menyusun SQL dari definisi katalog, termasuk syarat wajib, dasar tanggal, dan join.
SQL hasil susunan tetap melewati `query_verifier.verify_query`. Pertanyaan yang tidak tercakup tetap memakai jalur
Vanna seperti sekarang.

## Kenapa ini bukan `sql_composer` lama

`sql_composer` dan `query_planner` dihapus di commit 029452e (Fase 2.0). Bedanya dengan usulan ini harus jelas,
karena kalau tidak, kita membangun ulang hal yang sudah dibuang:

| | sql_composer lama (Tier 1) | Usulan C |
|---|---|---|
| Sumber definisi | aturan di kode/KB, tidak dikelola admin | katalog yang disahkan admin, berversi |
| Cakupan | mencoba menangani banyak bentuk pertanyaan | hanya metrik × dimensi × periode dari katalog |
| Jalur cadangan | mesin terpisah, dua jalur paralel | satu tool tambahan di agen Vanna yang sama |
| Penyusun SQL | kode bebas | dibatasi pada ekspresi katalog (sudah diparse sqlglot per dialek) |

## Risiko

- Ini dua jalur lagi. Bila cakupannya pelan-pelan melebar (ranking per periode, perbandingan tahun, CTE), kita
  kembali ke mesin Tier 1. Batasnya harus ditulis sebagai tes, bukan hanya kesepakatan.
- Model bisa memilih tool yang salah untuk pertanyaan campuran (sebagian metrik di katalog, sebagian tidak).
- Butuh dialek untuk lima engine (penyusun ekspresi katalog sudah ada di `katalog_definisi`).

## Prasyarat sebelum dikerjakan

1. B stabil: asap katalog nyala minimal setara katalog mati selama 2-3 putaran, dengan biaya (eval_biaya)
   tidak naik.
2. KB bentrok dibereskan admin (TST_01 sekarang punya 8 istilah yang menduplikasi metrik).
3. Ada angka: berapa persen pertanyaan golden set yang seluruhnya tercakup katalog. Kalau di bawah ~30%,
   manfaatnya tidak sebanding dengan jalur kedua.

## Keputusan yang dibutuhkan

- Lanjut ke prototipe C (tool `tanya_katalog` di agen, cakupan sempit, di balik flag), atau
- Tetap dengan B dan memperkuat gerbang/pesan tolakan saja.
