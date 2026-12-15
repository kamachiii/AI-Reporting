// Pesan galat untuk pengguna: ambil `detail` dari jawaban server, jika tidak ada pakai kalimat bawaan.
export function pesanGalat(error, bawaan) {
  return error?.response?.data?.detail || bawaan;
}
