// Status layanan AI cabang untuk banner di chat. Hanya jawaban server yang menyatakan masalah secara
// eksplisit yang dianggap masalah; respons tak lengkap atau gagal dimuat tidak memunculkan peringatan palsu.
export function layananAiBermasalah(data) {
  return data?.bermasalah === true;
}

// Kegagalan provider pada permintaan pengguna sendiri sudah cukup bukti untuk memperingatkan seketika,
// tanpa menunggu pengecekan berikutnya.
export function kegagalanProvider(failure) {
  return failure?.code === 'provider_failure';
}
