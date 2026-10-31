// Canonical database numeric text must not be rounded through JavaScript Number.
function parts(value) {
  const text = String(value).trim();
  const match = /^([+-]?)(\d+)(?:\.(\d+))?$/.exec(text);
  if (!match) return null;
  const fraction = match[3] || '';
  return { text, coefficient: BigInt(`${match[1] === '-' ? '-' : ''}${match[2]}${fraction}`), scale: fraction.length };
}

export function precisionSensitive(value) {
  if (typeof value !== 'string') return false;
  const text=value.trim();
  if (!/^[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$/.test(text)) return false;
  const coefficient=text.split(/[eE]/)[0];
  const digits=coefficient.replace(/^[+-]/, '').replace('.', '').replace(/^0+|0+$/g, '');
  const approximate=Number(text);
  if (!Number.isFinite(approximate) || approximate===0 && /[1-9]/.test(coefficient)) return true;
  return digits.length > 15 || Number.isInteger(approximate) && !Number.isSafeInteger(approximate);
}

export function formatExactNumber(value) {
  const parsed = parts(value);
  if (!parsed) return String(value);
  const [integer, fraction] = parsed.text.split('.');
  return integer.replace(/\B(?=(\d{3})+(?!\d))/g, '.') + (fraction === undefined ? '' : `,${fraction}`);
}

// Full result cells are evidence, not compact KPI/axis labels. Never round
// routine Decimal values to two places merely because they fit in Number.
export function formatNumericCell(value, { money = false, percent = false } = {}) {
  if (value === null || value === undefined) return '—';
  const text = String(value).trim();
  const sign = text.startsWith('-') ? '-' : '';
  const formatted = formatExactNumber(text.replace(/^[+-]/, ''));
  if (money) return `${sign}Rp ${formatted}`;
  return `${sign}${formatted}${percent ? '%' : ''}`;
}

export function compareExactNumbers(left, right) {
  const a = parts(left), b = parts(right);
  if (!a || !b) return null;
  const scale = Math.max(a.scale, b.scale);
  const av = a.coefficient * 10n ** BigInt(scale - a.scale);
  const bv = b.coefficient * 10n ** BigInt(scale - b.scale);
  return av < bv ? -1 : av > bv ? 1 : 0;
}
