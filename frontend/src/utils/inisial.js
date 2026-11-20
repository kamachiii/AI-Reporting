// Inisial dua huruf untuk avatar: "adminOp" -> AO, "admin" -> AD,
// "lcl_ch01" -> LC. Dipakai halaman Pengguna dan Delegasi Admin supaya dua
// akun berbeda tidak tampil dengan inisial yang sama.
export function inisial(nama) {
  const bagian = String(nama || '?')
    .replace(/[_-]+/g, ' ')
    .replace(/([a-z])([A-Z])/g, '$1 $2')
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (bagian.length >= 2) return (bagian[0][0] + bagian[1][0]).toUpperCase();
  return (bagian[0] || '?').slice(0, 2).toUpperCase();
}

// Warna avatar dipilih deterministik dari nama supaya akun dengan inisial sama
// (mis. empat akun "multidb_browser_*") tetap bisa dibedakan sekilas.
const TINT = [
  ['hsl(18 55% 94%)', 'hsl(18 50% 34%)'],
  ['hsl(200 35% 93%)', 'hsl(200 42% 30%)'],
  ['hsl(145 28% 93%)', 'hsl(145 36% 28%)'],
  ['hsl(35 60% 92%)', 'hsl(35 55% 30%)'],
  ['hsl(265 30% 94%)', 'hsl(265 30% 36%)'],
];

export function warnaAvatar(nama) {
  let h = 0;
  for (const huruf of String(nama || '')) h = (h * 31 + huruf.charCodeAt(0)) >>> 0;
  const [latar, teks] = TINT[h % TINT.length];
  return { backgroundColor: latar, color: teks };
}
