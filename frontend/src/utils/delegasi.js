// Logika murni tab Delegasi (tanpa React/DOM): siapa yang boleh ditawarkan sebagai admin sistem/perusahaan
// dan pengelompokan penugasan per perusahaan. Dipindah apa adanya dari DelegasiTab.jsx; diuji di tests/delegasi.test.js.

// Pengguna yang masih aktif dan bukan akun admin utama (role 'admin').
export function penggunaAktif(users) {
  return users.filter((u) => u.is_active !== false && u.role !== 'admin');
}

export function idPengguna(rows) {
  return new Set(rows.map((row) => row.user_id));
}

// Admin platform tidak boleh dirangkap admin perusahaan (backend menolak),
// jadi kandidat yang sudah memegang salah satunya tidak ditawarkan.
export function kandidatPlatform(pengguna, idPlatform, idAdminPerusahaan) {
  return pengguna.filter((u) => !idPlatform.has(u.id) && !idAdminPerusahaan.has(u.id));
}

// Admin perusahaan boleh dirangkap antar perusahaan, tetapi bukan oleh admin platform.
export function kandidatPerusahaan(pengguna, idPlatform) {
  return pengguna.filter((u) => !idPlatform.has(u.id));
}

export function perusahaanAktif(companies) {
  return companies.filter((k) => k.is_active !== false);
}

// Id pengguna yang sedang masuk (untuk lencana "Anda"); null bila tidak ada.
export function idSaya(user) {
  return user?.id ?? user?.user_id ?? null;
}

// Penugasan admin perusahaan dikelompokkan per perusahaan, urutan kemunculan dipertahankan.
export function kelompokPerPerusahaan(companyAdmins) {
  const peta = new Map();
  for (const row of companyAdmins) {
    if (!peta.has(row.company_code)) {
      peta.set(row.company_code, { kode: row.company_code, nama: row.company_name || row.company_code, baris: [] });
    }
    peta.get(row.company_code).baris.push(row);
  }
  return [...peta.values()];
}
