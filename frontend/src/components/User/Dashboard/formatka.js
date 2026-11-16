const NAMA_BULAN = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun',
  'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];

export const WARNA_GRAFIK = {
  // Selaras dengan --color-primary di index.css; ubah keduanya bersamaan.
  utama: '#9e4f35',
  teal: '#2a6f66',
  amber: '#e8a55a',
  hijau: '#35704a',
  merah: '#c64545',
  abu: '#6b6860',
};

export function keAngka(nilai) {
  const n = Number(nilai);
  return Number.isFinite(n) ? n : 0;
}

export function formatAngka(nilai) {
  return new Intl.NumberFormat('id-ID', { maximumFractionDigits: 0 })
    .format(Math.round(keAngka(nilai)));
}

export function formatRupiah(nilai) {
  const n = Math.round(keAngka(nilai));
  const abs = new Intl.NumberFormat('id-ID').format(Math.abs(n));
  return n < 0 ? `-Rp ${abs}` : `Rp ${abs}`;
}

export function formatSingkat(nilai) {
  const n = keAngka(nilai);
  const abs = Math.abs(n);
  const awalan = n < 0 ? '-Rp ' : 'Rp ';
  const koma = (v) => v.toFixed(2).replace(/\.?0+$/, '').replace('.', ',');
  if (abs >= 1_000_000_000_000) return `${awalan}${koma(abs / 1_000_000_000_000)} Triliun`;
  if (abs >= 1_000_000_000) return `${awalan}${koma(abs / 1_000_000_000)} Miliar`;
  if (abs >= 1_000_000) return `${awalan}${koma(abs / 1_000_000)} Juta`;
  return formatRupiah(n);
}

export function formatBulan(yyyyMm) {
  const m = /^(\d{4})-(\d{2})$/.exec(String(yyyyMm || ''));
  if (!m) return String(yyyyMm || '');
  const idx = parseInt(m[2], 10) - 1;
  return `${NAMA_BULAN[idx] || m[2]} ${m[1].slice(2)}`;
}

export function keIsoTanggal(t) {
  const y = t.getFullYear();
  const mo = String(t.getMonth() + 1).padStart(2, '0');
  const d = String(t.getDate()).padStart(2, '0');
  return `${y}-${mo}-${d}`;
}

export function awalTahunBerjalan() {
  const kini = new Date();
  return keIsoTanggal(new Date(kini.getFullYear(), 0, 1));
}

export function awalTahunBerikutnya() {
  const kini = new Date();
  return keIsoTanggal(new Date(kini.getFullYear() + 1, 0, 1));
}

export function rentangTahun(tahun) {
  return {
    dari: `${tahun}-01-01`,
    sampai: `${tahun + 1}-01-01`,
  };
}

export function duaBelasBulanTerakhir() {
  const kini = new Date();
  const mulai = new Date(kini.getFullYear(), kini.getMonth() - 11, 1);
  const akhir = new Date(kini.getFullYear(), kini.getMonth() + 1, 1);
  return { dari: keIsoTanggal(mulai), sampai: keIsoTanggal(akhir) };
}

export function pesanErrorDashboard(error) {  const status = error?.response?.status;
  const detail = error?.response?.data?.detail;
  if (!status) {
    return 'Tidak dapat terhubung ke server. Periksa koneksi lalu coba lagi.';
  }
  if (status === 403) {
    return typeof detail === 'string' ? detail : 'Anda tidak punya akses ke cabang ini.';
  }
  if (status === 409) {
    return typeof detail === 'string' ? detail : 'Cabang belum siap. Hubungi administrator.';
  }
  if (status === 503) {
    return 'Database cabang sedang tidak tersedia. Coba lagi nanti.';
  }
  if (status === 400) {
    return typeof detail === 'string' ? detail : 'Rentang tanggal tidak valid.';
  }
  return 'Gagal memuat dashboard. Silakan coba lagi.';
}
