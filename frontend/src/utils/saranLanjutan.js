// Saran pertanyaan lanjutan tanpa token: disusun dari teks pertanyaan, bukan ditebak.
// Hanya bentuk yang terbukti dijawab benar oleh eval lanjutan backend (grain diwarisi dari konteks).
const POLA_TAHUN = /\b(20\d{2})\b/g;
const POLA_BULAN_TAHUN = /\b(januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember)\s+20\d{2}\b/i;
const POLA_PER_BULAN = /\b(per\s+bulan|bulanan|tiap\s+bulan|setiap\s+bulan)\b/i;

export function saranLanjutan(pertanyaan) {
  const teks = String(pertanyaan || '');
  const tahun = [...new Set(teks.match(POLA_TAHUN) || [])];
  // Lebih dari satu periode = perbandingan/rentang; tidak ada dasar tunggal untuk saran.
  if (tahun.length !== 1) return [];
  const y = Number(tahun[0]);
  const saran = [];
  if (!/\bbandingkan\b/i.test(teks)) saran.push(`Bandingkan dengan tahun ${y - 1}`);
  if (!POLA_PER_BULAN.test(teks) && !POLA_BULAN_TAHUN.test(teks)) saran.push('Rinci per bulan');
  return saran;
}
