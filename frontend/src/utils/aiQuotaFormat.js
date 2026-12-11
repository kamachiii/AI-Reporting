// Angka biaya ditampilkan persis (tanpa pembulatan) dengan format Indonesia:
// titik ribuan, koma desimal. Dipakai Dashboard dan Kuota agar sama.
export function formatAngkaPersis(value, minDesimal = 0) {
  if (value === null || value === undefined || value === '') return null;
  const match = String(value).trim().match(/^([+-]?)(\d+)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/);
  if (!match) return null;

  const sign = match[1] === '-' ? '-' : '';
  const digits = `${match[2]}${match[3] || ''}`;
  const decimalPoint = match[2].length + Number(match[4] || 0);
  let integer;
  let fraction;
  if (decimalPoint <= 0) {
    integer = '0';
    fraction = `${'0'.repeat(-decimalPoint)}${digits}`;
  } else if (decimalPoint >= digits.length) {
    integer = `${digits}${'0'.repeat(decimalPoint - digits.length)}`;
    fraction = '';
  } else {
    integer = digits.slice(0, decimalPoint);
    fraction = digits.slice(decimalPoint);
  }

  integer = integer.replace(/^0+(?=\d)/, '') || '0';
  fraction = fraction.replace(/0+$/, '').padEnd(minDesimal, '0');
  const groupedInteger = new Intl.NumberFormat('id-ID').format(BigInt(integer));
  return `${sign}${groupedInteger}${fraction ? `,${fraction}` : ''}`;
}

export function formatBiaya(value, currency = 'USD') {
  const angka = formatAngkaPersis(value, currency === 'USD' ? 2 : 0);
  return angka === null ? null : `${currency} ${angka}`;
}

export function formatQuotaUSD(value) {
  return formatBiaya(value, 'USD') ?? 'Belum tersedia';
}

// Biaya untuk kartu ringkasan: 2 desimal untuk >= 1, sampai 4 desimal di bawah 1, dan
// "< USD 0,0001" untuk nilai positif yang lebih kecil. Angka persisnya dari formatBiaya,
// dipakai sebagai tooltip, supaya tidak ada nilai yang hilang.
export function formatBiayaRingkas(value, currency = 'USD') {
  if (value === null || value === undefined || value === '') return null;
  const angka = Number(value);
  if (!Number.isFinite(angka)) return null;
  const mutlak = Math.abs(angka);
  if (mutlak > 0 && mutlak < 0.0001) return `${angka < 0 ? '> -' : '< '}${currency} 0,0001`;
  const desimal = currency === 'USD' ? 2 : 0;
  const teks = new Intl.NumberFormat('id-ID', {
    minimumFractionDigits: desimal,
    maximumFractionDigits: mutlak >= 1 ? Math.max(desimal, 2) : 4,
  }).format(angka);
  return `${currency} ${teks}`;
}
