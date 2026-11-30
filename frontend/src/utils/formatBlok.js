// Format dan pemetaan data untuk blok jawaban. Murni, diuji tanpa DOM.

const BULAN = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
const NAMA_WAKTU = new Set(['bulan', 'month', 'tahun', 'year', 'thn', 'periode', 'period', 'tanggal', 'tgl', 'date']);
const TAHUN_BULAN = /^(20\d{2})-(0[1-9]|1[0-2])(?:-\d{2})?(?:[ T].*)?$/;

export function angkaID(nilai, maksPecahan = 2) {
  const n = Number(nilai);
  if (!Number.isFinite(n)) return '—';
  return new Intl.NumberFormat('id-ID', { maximumFractionDigits: maksPecahan }).format(n);
}

/** Rupiah ringkas: Rp 205,88 M untuk miliar. Di bawah satu juta ditulis utuh. */
export function uangSingkat(nilai) {
  const n = Number(nilai);
  if (!Number.isFinite(n)) return '—';
  const besar = Math.abs(n);
  const satuan = besar >= 1e12 ? [1e12, 'T'] : besar >= 1e9 ? [1e9, 'M'] : besar >= 1e6 ? [1e6, 'jt'] : null;
  return satuan ? `Rp ${angkaID(n / satuan[0], 2)} ${satuan[1]}` : `Rp ${angkaID(n, 0)}`;
}

export function nilaiBerjenis(nilai, kind, ringkas = false) {
  if (nilai === null || nilai === undefined || nilai === '') return '—';
  if (kind === 'money') return ringkas ? uangSingkat(nilai) : `Rp ${angkaID(nilai, 0)}`;
  if (kind === 'quantity') return angkaID(nilai, 2);
  return Number.isFinite(Number(nilai)) && typeof nilai !== 'string' ? angkaID(nilai, 2) : String(nilai);
}

export function persenTeks(persen) {
  if (persen === null || persen === undefined) return '—';
  const n = Number(persen);
  if (!Number.isFinite(n)) return '—';
  return `${n > 0 ? '+' : n < 0 ? '−' : ''}${angkaID(Math.abs(n), 1)}%`;
}

export function selisihTeks(selisih, kind, ringkas = false) {
  if (selisih === null || selisih === undefined) return '—';
  const n = Number(selisih);
  if (!Number.isFinite(n)) return '—';
  const isi = nilaiBerjenis(Math.abs(n), kind, ringkas);
  return `${n > 0 ? '+' : n < 0 ? '−' : ''}${isi}`;
}

/** Label kunci baris: bulan 1..12 -> "Jan", "2023-03" -> "Mar 2023", lainnya apa adanya. */
export function labelKunci(nilai, nama = '') {
  if (nilai === null || nilai === undefined || nilai === '') return '—';
  const bulan = Number(nilai);
  if (['bulan', 'month'].includes(String(nama).toLowerCase()) && Number.isInteger(bulan) && bulan >= 1 && bulan <= 12) {
    return BULAN[bulan - 1];
  }
  const cocok = TAHUN_BULAN.exec(String(nilai));
  return cocok ? `${BULAN[Number(cocok[2]) - 1]} ${cocok[1]}` : String(nilai);
}

function kolomWaktu(nama, baris, indeks) {
  if (NAMA_WAKTU.has(String(nama).toLowerCase())) return true;
  return baris.length > 0 && baris.every((r) => TAHUN_BULAN.test(String(r[indeks])));
}

/** Kolom metrik (quantity/money) menurut metadata; kolom waktu tidak pernah metrik. */
export function ukuranBlok(blok) {
  const meta = blok.column_metadata || {};
  return blok.columns
    .map((nama, indeks) => ({ nama, indeks, kind: meta[nama]?.kind, label: meta[nama]?.label, utama: Boolean(meta[nama]?.primary) }))
    .filter((k) => (k.kind === 'quantity' || k.kind === 'money') && !kolomWaktu(k.nama, blok.rows, k.indeks));
}

/** Banyak nilai berbeda pada satu kolom. */
function jumlahNilaiBeda(blok, indeks) {
  return new Set(blok.rows.map((r) => String(r[indeks]))).size;
}

/**
 * Kunci baris untuk sumbu grafik: kolom bukan-metrik yang nilainya bervariasi, mengutamakan bulan.
 * Kolom konstan (mis. tahun yang sama di setiap baris) bukan kunci yang berguna.
 */
export function kunciBlok(blok) {
  const ukuran = new Set(ukuranBlok(blok).map((u) => u.nama));
  const kandidat = blok.columns
    .map((nama, indeks) => ({ nama, indeks }))
    .filter((k) => !ukuran.has(k.nama));
  if (kandidat.length === 0) return null;
  const bervariasi = kandidat.filter((k) => jumlahNilaiBeda(blok, k.indeks) > 1);
  return bervariasi.find((k) => ['bulan', 'month'].includes(k.nama.toLowerCase())) || bervariasi[0] || kandidat[0];
}

/** Kolom bukan-metrik dengan nilai sama di semua baris (≥2 baris): dipindah ke judul, bukan tabel. */
export function kolomKonstan(blok) {
  if (blok.rows.length < 2) return new Set();
  const ukuran = new Set(ukuranBlok(blok).map((u) => u.nama));
  return new Set(blok.columns.filter((nama, indeks) => !ukuran.has(nama) && jumlahNilaiBeda(blok, indeks) === 1));
}

/** Metrik yang ditampilkan lebih dulu: yang bertanda utama, lalu yang pertama. */
export function ukuranAwal(ukuran) {
  return (ukuran.find((u) => u.utama) || ukuran[0] || null)?.nama ?? null;
}

/** Grafik hanya untuk ringkasan seukuran tabel kecil: 2 sampai 36 kelompok. */
export function layakGrafik(blok, ukuran, kunci) {
  return Boolean(kunci) && ukuran.length > 0 && blok.rows.length >= 2 && blok.rows.length <= 36;
}

export function dataGrafikHasil(blok, namaUkuran, kunci) {
  const u = ukuranBlok(blok).find((x) => x.nama === namaUkuran);
  if (!u || !kunci) return [];
  return blok.rows.map((r) => ({ k: labelKunci(r[kunci.indeks], kunci.nama), v: r[u.indeks] === null ? null : Number(r[u.indeks]) }));
}

/** Perbandingan: baris {k, kiri, kanan, selisih, persen} untuk satu metrik. */
export function dataPerbandingan(blok, namaUkuran) {
  const [la, lb] = blok.sides || [];
  const kolom = (nama) => blok.columns.indexOf(nama);
  const iKiri = kolom(`${namaUkuran}_${la}`);
  const iKanan = kolom(`${namaUkuran}_${lb}`);
  const iSelisih = kolom(`selisih_${namaUkuran}`);
  const iPersen = kolom(`persen_${namaUkuran}`);
  if ([iKiri, iKanan, iSelisih, iPersen].some((i) => i < 0)) return [];
  const kunci = blok.keys?.[0] ? { nama: blok.keys[0], indeks: kolom(blok.keys[0]) } : null;
  return blok.rows.map((r) => ({
    k: kunci ? labelKunci(r[kunci.indeks], kunci.nama) : 'Total',
    kiri: r[iKiri] === null ? null : Number(r[iKiri]),
    kanan: r[iKanan] === null ? null : Number(r[iKanan]),
    selisih: r[iSelisih] === null ? null : Number(r[iSelisih]),
    persen: r[iPersen] === null ? null : Number(r[iPersen]),
  }));
}

export function ukuranPerbandingan(blok) {
  const meta = blok.column_metadata || {};
  return (blok.measures || []).map((nama) => {
    const [la] = blok.sides || [];
    const info = meta[`${nama}_${la}`] || {};
    return { nama, kind: info.kind, label: (info.label || nama).replace(new RegExp(`\\s*${la}$`), ''), utama: Boolean(info.primary) };
  });
}
