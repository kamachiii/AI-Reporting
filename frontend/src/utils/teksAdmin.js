// Pembantu teks tampilan admin (bukan gaya).

// Memecah pengenal teknis (nama database, host) setelah _ . - : / agar baris
// patah di batas kata, bukan di tengah kata.
export function segmenJeda(teks) {
  const nilai = String(teks ?? '');
  if (!nilai) return [];
  return nilai.split(/(?<=[_.\-:/])/);
}

const NAMA_ENGINE = { postgresql: 'PostgreSQL', mysql: 'MySQL', mariadb: 'MariaDB', sqlserver: 'SQL Server', clickhouse: 'ClickHouse' };

export function namaEngine(engine) {
  return NAMA_ENGINE[engine || 'postgresql'] || engine;
}
