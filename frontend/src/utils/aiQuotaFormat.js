export function formatQuotaUSD(value) {
  if (value === null || value === undefined || value === '') return 'Belum tersedia';
  const match = String(value).trim().match(/^([+-]?)(\d+)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/);
  if (!match) return 'Belum tersedia';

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
  fraction = fraction.replace(/0+$/, '').padEnd(2, '0');
  const groupedInteger = new Intl.NumberFormat('en-US').format(BigInt(integer));
  return `${sign}$${groupedInteger}.${fraction}`;
}
