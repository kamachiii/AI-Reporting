// Pesan galat untuk pengguna: ambil `detail` dari jawaban server bila berupa teks, jika tidak pakai kalimat bawaan.
// `detail` yang bukan teks (FastAPI membalas 422 dengan array objek) tidak boleh dikembalikan: dirender di React,
// array itu membuat halaman runtuh. Bentuk objek yang dikenal: `{ message }` dan `{ errors: [teks, ...] }`.
const teksTidakKosong = (nilai) => (typeof nilai === 'string' && nilai.trim() ? nilai : null);

export function pesanGalat(error, bawaan) {
  const detail = error?.response?.data?.detail;
  return teksTidakKosong(detail)
    || teksTidakKosong(detail?.message)
    || teksTidakKosong(detail?.errors?.[0])
    || bawaan;
}
