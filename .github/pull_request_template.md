## Ringkasan

<!-- Apa yang berubah dan kenapa (bukan daftar berkas). -->

## Cara menguji

- [ ] Backend: `pytest tests/ -q -m contract` dan tes terkait lulus
- [ ] Frontend: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build` lulus
- [ ] Perubahan migrasi: ada berkas rollback terpisah
- [ ] Tidak mengubah data/indeks/izin database tenant; SQL tenant tetap lewat verifier
- [ ] Tidak ada rahasia (`.env`, kunci, token) di diff

## Catatan

<!-- Risiko, keputusan yang menunggu pemilik, dokumen yang diubah. -->
