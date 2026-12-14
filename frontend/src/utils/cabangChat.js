// Pilihan cabang (= sumber database tenant) di workspace chat.
//
// Setiap cabang terhubung ke satu database tenant, jadi akun yang ditugaskan di
// beberapa cabang/perusahaan bisa bertanya ke beberapa database. Sebelumnya
// workspace selalu memakai cabang pertama, sehingga database lain tidak pernah
// bisa dipakai. Pilihan ini hanya tampilan: server tetap menolak cabang yang
// bukan penugasan akun.

const kunci = (userKey) => `dms.chat-branch.v1:${encodeURIComponent(userKey)}`;

// Kode cabang yang boleh dipilih: dari daftar server bila sudah dimuat
// (sumber kebenaran terbaru), selain itu dari data login.
export function kodeCabangChat(user, daftarServer) {
  if (Array.isArray(daftarServer)) return daftarServer.map((c) => c.code);
  return [...new Set(user?.allowed_branches || [])];
}

// Cabang aktif: pilihan tersimpan bila masih termasuk cakupan, selain itu yang
// pertama. Pilihan lama yang sudah dicabut tidak pernah dipakai.
export function pilihCabangChat(kodeTersedia, tersimpan) {
  const daftar = kodeTersedia || [];
  if (tersimpan && daftar.includes(tersimpan)) return tersimpan;
  return daftar[0] || null;
}

// Cabang aktif untuk sebuah sesi. Urutan kode dari data login berbeda dengan urutan
// daftar server, jadi memilih sebelum daftar server selesai dimuat membuat cabang
// aktif berpindah sendiri (percakapan dan pertanyaan bisa menuju database yang
// lain dari yang akhirnya tampil). Karena itu hasilnya null sampai daftar selesai
// (berhasil maupun gagal); `memuat` memberi tahu tampilan agar tidak menulis
// "belum ditugaskan" pada jeda itu.
export function cabangAktifChat({ user, daftarServer, daftarSelesai, tersimpan }) {
  if (!daftarSelesai) return { kode: null, memuat: true };
  return { kode: pilihCabangChat(kodeCabangChat(user, daftarServer), tersimpan), memuat: false };
}

export function bacaCabangChat(storage, userKey) {
  try { return storage.getItem(kunci(userKey)) || null; } catch { return null; }
}

export function simpanCabangChat(storage, userKey, kode) {
  try {
    if (kode) storage.setItem(kunci(userKey), kode);
    else storage.removeItem(kunci(userKey));
  } catch { /* Chat tetap berjalan tanpa penyimpanan browser. */ }
}

// Label opsi: nama cabang, perusahaan, dan jenis database bila diketahui.
export function labelCabangChat(cabang) {
  if (!cabang) return '';
  const nama = cabang.name && cabang.name !== cabang.code ? `${cabang.name} (${cabang.code})` : cabang.code;
  const bagian = [nama];
  if (cabang.company_name) bagian.push(cabang.company_name);
  if (cabang.source_engine) bagian.push(cabang.source_engine);
  if (cabang.connected === false) bagian.push('belum terhubung');
  return bagian.join(' · ');
}

// Kelompokkan cabang per perusahaan untuk modal pemilih. Kode tanpa info
// server (daftar belum termuat) tetap tampil, di kelompok tanpa nama.
export function kelompokCabangChat(kodeTersedia, daftarServer) {
  const info = new Map((daftarServer || []).map((c) => [c.code, c]));
  const kelompok = new Map();
  for (const kode of kodeTersedia || []) {
    const c = info.get(kode) || { code: kode };
    const kunciGrup = c.company_code || '';
    if (!kelompok.has(kunciGrup)) {
      kelompok.set(kunciGrup, { company_code: kunciGrup, company_name: c.company_name || kunciGrup, cabang: [] });
    }
    kelompok.get(kunciGrup).cabang.push(c);
  }
  return [...kelompok.values()];
}
