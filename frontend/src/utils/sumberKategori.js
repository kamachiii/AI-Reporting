// Tahap migrasi satu sumber data ke izin berbasis kategori, dibaca dari ringkasan yang
// sudah dikirim backend. Urutannya memang berurutan: petakan objek -> tinjau dampak -> aktifkan.
//   katalog  : skema sumber belum dipanen, belum ada objek yang bisa dipetakan
//   petakan  : masih ada objek tanpa kategori
//   aktifkan : semua objek sudah berkategori, tinggal ditinjau dan diaktifkan
//   aktif    : sumber sudah memakai izin kategori
export function tahapSumber(item) {
  const r = item?.ringkasan || {};
  const total = r.katalog_tabel ?? 0;
  const belum = r.belum_dipetakan ?? 0;
  const dipetakan = r.tabel_dipetakan ?? Math.max(0, total - belum);
  const adaKatalog = r.katalog_tersedia !== false && total > 0;
  const persen = total > 0 ? Math.min(100, Math.round((dipetakan / total) * 100)) : 0;
  let tahap = 'aktifkan';
  if (item?.mode === 'kategori') tahap = 'aktif';
  else if (!adaKatalog) tahap = 'katalog';
  else if (belum > 0) tahap = 'petakan';
  return { tahap, total, belum, dipetakan, persen, tuntas: adaKatalog && belum === 0 };
}

export function ringkasSumber(daftar) {
  const hitung = { katalog: 0, petakan: 0, aktifkan: 0, aktif: 0 };
  for (const item of daftar || []) hitung[tahapSumber(item).tahap] += 1;
  return hitung;
}
