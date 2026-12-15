// Teks konfirmasi dan pesan hasil aksi halaman Perusahaan & Cabang. Murni, tanpa React.
// Bentuk konfirmasi: { title, message, confirmText?, confirmVariant? } (tanpa onConfirm).

export function konfirmasiToggleCompany(company) {
  return {
    title: company.is_active ? 'Nonaktifkan Perusahaan?' : 'Aktifkan Perusahaan?',
    message: company.is_active
      ? `Akses ke semua cabang ${company.name} akan dijeda. Status aktif/nonaktif tiap cabang tetap tersimpan. Lanjutkan?`
      : `Akses cabang ${company.name} akan dibuka kembali. Cabang yang statusnya sendiri nonaktif akan tetap nonaktif. Lanjutkan?`,
    confirmText: company.is_active ? 'Jeda perusahaan' : 'Aktifkan perusahaan',
    confirmVariant: company.is_active ? 'danger' : 'primary',
  };
}

// Payload ubah status perusahaan: nama dan alamat dikirim ulang, hanya is_active yang dibalik.
export function payloadToggleCompany(company) {
  return { name: company.name, address: company.address || '', is_active: !company.is_active };
}

export function pesanToggleCompany(company) {
  return `Perusahaan berhasil ${!company.is_active ? 'diaktifkan' : 'dinonaktifkan'}`;
}

export function konfirmasiHapusCompany(code) {
  return {
    title: 'Hapus Perusahaan?',
    message: `Perusahaan ${code} beserta semua cabang di bawahnya akan dihapus permanen. Tindakan ini tidak bisa dibatalkan.`,
  };
}

// Galat hapus perusahaan yang menyebut tenant berarti masih ada database tenant terhubung.
export function galatMenyebutTenant(detail) {
  return String(detail).toLowerCase().includes('tenant');
}

export function konfirmasiHapusCabang(code) {
  return {
    title: 'Hapus Cabang?',
    message: `Cabang ${code} akan dihapus permanen. Tindakan ini tidak bisa dibatalkan.`,
  };
}

export function konfirmasiToggleCabang(b) {
  return {
    title: b.is_active ? 'Nonaktifkan Cabang?' : 'Aktifkan Cabang?',
    message: b.is_active
      ? `Akses cabang ${b.code} - ${b.name} akan dijeda. Data dan pemetaan database tetap tersimpan. Lanjutkan?`
      : `Akses cabang ${b.code} - ${b.name} akan dibuka kembali jika perusahaan induknya aktif. Lanjutkan?`,
    confirmText: b.is_active ? 'Jeda cabang' : 'Aktifkan cabang',
    confirmVariant: b.is_active ? 'danger' : 'primary',
  };
}

export function pesanToggleCabang(b) {
  return `Cabang ${b.code} berhasil ${!b.is_active ? 'diaktifkan' : 'dinonaktifkan'}`;
}

// Kode dan nama cabang untuk dialog putus koneksi. `branch` boleh string (kode) atau objek cabang.
export function cabangUntukPutus(branch, daftarCabang) {
  const code = typeof branch === 'string' ? branch : branch.code;
  const name = typeof branch === 'object' ? branch.name : (daftarCabang?.find(b => b.code === code)?.name || code);
  return { code, name };
}

export function konfirmasiPutusTenant({ code, name, dbLabel }) {
  return {
    title: 'Putuskan Koneksi Database?',
    message: `Koneksi antara cabang ${code} (${name}) dan "${dbLabel}" akan diputus. Cabang tidak lagi terhubung ke database ini. Tindakan ini aman dan database dapat dihubungkan kembali kapan saja.`,
    confirmText: 'Putuskan',
    confirmVariant: 'danger',
  };
}
