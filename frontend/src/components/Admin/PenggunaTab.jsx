import UsersTab from './UsersTab';
import PenggunaWilayahTab from './wilayah/PenggunaWilayahTab';
import { TINGKAT, tingkatAdmin } from '../../utils/aksesAdmin';

/**
 * Satu menu "Pengguna", tiga cakupan.
 *
 * Dulu ada dua entri menu untuk pekerjaan yang sama: "Pengguna & Izin" (admin
 * sistem) dan "Pengguna" (admin perusahaan/cabang). Admin sistem melihat
 * keduanya sekaligus karena aturan tingkatnya memang membuka semua tab.
 *
 * Yang benar bukan menyembunyikan salah satunya, melainkan satu halaman yang
 * isinya menyesuaikan tingkat akun — pola yang sama dengan Dashboard. Panel
 * wilayah melayani ketiga tingkat: server sudah menetapkan cakupan pemanggil
 * (`require_company_admin` membiarkan admin platform lolos dengan cakupan
 * seluruh perusahaan), jadi admin sistem memakai layar yang sama dengan
 * cakupan penuh.
 */
export default function PenggunaTab({ user }) {
  const tingkat = tingkatAdmin(user);

  return (
    <div className="space-y-6">
      {tingkat === TINGKAT.SISTEM ? (
        // Pengelolaan akun platform: akun, role platform, akses cabang, dan
        // penghapusan permanen. Tidak ada padanannya di tingkat lain.
        <UsersTab />
      ) : (
        // Admin perusahaan dan admin cabang: akun di wilayahnya. Perbedaan
        // keduanya hanya luas wilayah, bukan kemampuan.
        <PenggunaWilayahTab user={user} />
      )}
    </div>
  );
}
