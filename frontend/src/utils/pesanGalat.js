// Pesan galat untuk pengguna: ambil `detail` dari jawaban server bila berupa teks, jika tidak pakai kalimat bawaan.
// `detail` yang bukan teks (FastAPI membalas 422 dengan array objek) tidak boleh dikembalikan: dirender di React,
// array itu membuat halaman runtuh.
export function pesanGalat(error, bawaan) {
  const detail = error?.response?.data?.detail;
  return typeof detail === 'string' && detail ? detail : bawaan;
}
