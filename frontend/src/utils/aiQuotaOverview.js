// Agregasi untuk halaman Kuota & Langganan AI. Fungsi murni supaya aturan
// cakupan dan penjumlahan bisa diuji tanpa DOM.
//
// Hanya besaran yang memang aditif yang dijumlahkan: token dan biaya USD.
// Persentase pemakaian tidak pernah dijumlahkan; selalu dihitung ulang dari
// total terpakai dan total kuota milik cabang yang punya kuota.

const SKALA_USD = 8;

function keBigint(nilai) {
  if (nilai === null || nilai === undefined || nilai === '') return null;
  const teks = String(nilai).trim();
  if (/^-?\d+$/.test(teks)) return BigInt(teks);
  const angka = Number(teks);
  return Number.isFinite(angka) ? BigInt(Math.trunc(angka)) : null;
}

// USD disimpan sebagai bilangan bulat berskala 1e-8 supaya penjumlahan antar
// cabang tidak menumpuk galat pecahan.
function usdSkala(nilai) {
  if (nilai === null || nilai === undefined || nilai === '') return null;
  const teks = String(nilai).trim();
  const cocok = teks.match(/^([+-]?)(\d+)(?:\.(\d+))?$/);
  if (cocok) {
    const pecahan = (cocok[3] || '').padEnd(SKALA_USD, '0').slice(0, SKALA_USD);
    const hasil = BigInt(`${cocok[2]}${pecahan}`);
    return cocok[1] === '-' ? -hasil : hasil;
  }
  const angka = Number(teks);
  return Number.isFinite(angka) ? BigInt(Math.round(angka * 10 ** SKALA_USD)) : null;
}

export function usdTeks(skala) {
  const negatif = skala < 0n;
  const mutlak = (negatif ? -skala : skala).toString().padStart(SKALA_USD + 1, '0');
  const bulat = mutlak.slice(0, -SKALA_USD);
  const pecahan = mutlak.slice(-SKALA_USD);
  return `${negatif ? '-' : ''}${bulat}.${pecahan}`;
}

export function kunciPerusahaan(tenant) {
  return tenant?.company_name || 'Tanpa perusahaan';
}

// Kosong berarti "semua". Perusahaan dan cabang saling mempersempit.
/** @param {any[]|null|undefined} tenants
 * @param {{ perusahaan?: string[], cabang?: string[] }} [filter] */
export function saringTenant(tenants, { perusahaan = [], cabang = [] } = {}) {
  const setPerusahaan = new Set(perusahaan);
  const setCabang = new Set(cabang);
  return (tenants || []).filter((tenant) => (
    (!setPerusahaan.size || setPerusahaan.has(kunciPerusahaan(tenant)))
    && (!setCabang.size || setCabang.has(tenant.branch_code))
  ));
}

export function opsiPerusahaan(tenants) {
  const hitung = new Map();
  for (const tenant of tenants || []) {
    const kunci = kunciPerusahaan(tenant);
    hitung.set(kunci, (hitung.get(kunci) || 0) + 1);
  }
  return [...hitung.entries()]
    .sort((a, b) => a[0].localeCompare(b[0], 'id'))
    .map(([nama, jumlah]) => ({ value: nama, label: nama, hint: `${jumlah} cabang` }));
}

// Cabang yang ditawarkan mengikuti perusahaan terpilih.
/** @param {any[]|null|undefined} tenants
 * @param {string[]} [perusahaan] */
export function opsiCabang(tenants, perusahaan = []) {
  return saringTenant(tenants, { perusahaan })
    .slice()
    .sort((a, b) => String(a.branch_name || a.branch_code)
      .localeCompare(String(b.branch_name || b.branch_code), 'id'))
    .map((tenant) => ({
      value: tenant.branch_code,
      label: tenant.branch_name || tenant.branch_code,
      hint: tenant.branch_code,
      keterangan: kunciPerusahaan(tenant),
    }));
}

// Mengganti perusahaan tidak boleh meninggalkan cabang yang sudah di luar
// perusahaan terpilih: filter diam-diam akan menghasilkan daftar kosong.
export function rapikanCabang(cabang, tenants, perusahaan) {
  const sah = new Set(opsiCabang(tenants, perusahaan).map((opsi) => opsi.value));
  return (cabang || []).filter((kode) => sah.has(kode));
}

export function persenPakai(terpakai, batas) {
  const pakai = Number(terpakai);
  const limit = Number(batas);
  if (batas === null || batas === undefined || batas === '') return null;
  if (!Number.isFinite(limit) || limit <= 0 || !Number.isFinite(pakai)) return null;
  return Math.max(0, pakai / limit * 100);
}

export function tingkatPakai(persen) {
  if (persen === null) return 'tanpa-batas';
  if (persen >= 100) return 'penuh';
  if (persen >= 95) return 'kritis';
  if (persen >= 80) return 'waspada';
  return 'aman';
}

export function sisaHari(akhir, sekarang = new Date()) {
  if (!akhir) return null;
  const tanggal = new Date(akhir);
  if (!Number.isFinite(tanggal.getTime())) return null;
  return Math.ceil((tanggal.getTime() - sekarang.getTime()) / 86_400_000);
}

export const URUTAN_STATUS = ['active', 'grace', 'scheduled', 'expired', 'suspended'];

export function ringkasTenant(tenants) {
  const daftar = tenants || [];
  const status = Object.fromEntries(URUTAN_STATUS.map((kunci) => [kunci, 0]));
  let tokenTerpakai = 0n;
  let tokenKuota = 0n;
  let tokenTerpakaiBerkuota = 0n;
  let cabangBerkuotaToken = 0;
  let biayaSiklus = 0n;
  let biayaBulan = 0n;
  let tanpaBiayaSiklus = 0;
  let tanpaBiayaBulan = 0;
  let mendekatiBatas = 0;

  for (const tenant of daftar) {
    const kunci = tenant.subscription_state || 'active';
    status[kunci] = (status[kunci] || 0) + 1;

    const pakai = keBigint(tenant.tokens_used) ?? 0n;
    tokenTerpakai += pakai;
    const kuota = keBigint(tenant.daily_token_quota);
    if (kuota !== null && kuota > 0n) {
      tokenKuota += kuota;
      tokenTerpakaiBerkuota += pakai;
      cabangBerkuotaToken += 1;
    }
    biayaSiklus += usdSkala(tenant.cycle_cost_usd) ?? 0n;
    biayaBulan += usdSkala(tenant.monthly_cost_usd) ?? 0n;
    tanpaBiayaSiklus += Number(tenant.cycle_unknown_cost_calls || 0);
    tanpaBiayaBulan += Number(tenant.monthly_unknown_cost_calls || 0);

    const tingkat = [
      tingkatPakai(persenPakai(tenant.tokens_used, tenant.daily_token_quota)),
      tingkatPakai(persenPakai(tenant.cycle_cost_usd, tenant.daily_cost_quota_usd)),
      tingkatPakai(persenPakai(tenant.monthly_cost_usd, tenant.monthly_cost_quota_usd)),
    ];
    if (tingkat.some((nilai) => ['waspada', 'kritis', 'penuh'].includes(nilai))) mendekatiBatas += 1;
  }

  return {
    jumlah: daftar.length,
    status,
    bermasalah: daftar.length - status.active,
    tokenTerpakai: tokenTerpakai.toString(),
    tokenKuota: tokenKuota.toString(),
    tokenTerpakaiBerkuota: tokenTerpakaiBerkuota.toString(),
    cabangBerkuotaToken,
    persenToken: tokenKuota > 0n
      ? Number(tokenTerpakaiBerkuota) / Number(tokenKuota) * 100
      : null,
    biayaSiklusUsd: usdTeks(biayaSiklus),
    biayaBulanUsd: usdTeks(biayaBulan),
    tanpaBiayaSiklus,
    tanpaBiayaBulan,
    mendekatiBatas,
  };
}
