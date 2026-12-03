// Parser Server-Sent Events untuk /chat/query-stream.
// Mengikuti aturan dasar spesifikasi: baris dipisah LF, CRLF, atau CR. Event berakhir di baris kosong.
// Beberapa baris `data:` digabung dengan LF, dan satu spasi setelah titik dua dibuang.
// Baris komentar (diawali `:`) serta field selain `data` diabaikan.

export function buatParserSse() {
  let sisa = '';
  let data = [];

  const prosesBaris = (baris, hasil) => {
    if (baris === '') {
      if (data.length) hasil.push(data.join('\n'));
      data = [];
      return;
    }
    if (baris.startsWith(':')) return;
    const titikDua = baris.indexOf(':');
    const field = titikDua === -1 ? baris : baris.slice(0, titikDua);
    if (field !== 'data') return;
    let nilai = titikDua === -1 ? '' : baris.slice(titikDua + 1);
    if (nilai.startsWith(' ')) nilai = nilai.slice(1);
    data.push(nilai);
  };

  return {
    // Masukkan potongan teks, kembalikan daftar payload `data` dari event yang sudah lengkap.
    dorong(potongan) {
      const hasil = [];
      sisa += potongan;
      // CR di akhir potongan bisa jadi separuh dari CRLF: tahan sampai potongan berikutnya.
      const tahanCr = sisa.endsWith('\r');
      if (tahanCr) sisa = sisa.slice(0, -1);
      const baris = sisa.split(/\r\n|\n|\r/);
      sisa = baris.pop() + (tahanCr ? '\r' : '');
      for (const b of baris) prosesBaris(b, hasil);
      return hasil;
    },
    // Panggil saat stream selesai: event terakhir tanpa baris kosong penutup tetap dikirim.
    akhiri() {
      const hasil = [];
      const terakhir = sisa.endsWith('\r') ? sisa.slice(0, -1) : sisa;
      if (terakhir) prosesBaris(terakhir, hasil);
      else if (sisa) prosesBaris('', hasil);
      sisa = '';
      prosesBaris('', hasil);
      return hasil;
    },
  };
}
