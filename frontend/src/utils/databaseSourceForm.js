export const DATABASE_ENGINES = [
  { id: 'postgresql', name: 'PostgreSQL', port: 5432, schema: 'public' },
  { id: 'mysql', name: 'MySQL', port: 3306 },
  { id: 'mariadb', name: 'MariaDB', port: 3306 },
  { id: 'sqlserver', name: 'SQL Server', port: 1433, schema: 'dbo' },
  { id: 'clickhouse', name: 'ClickHouse', port: 8443 },
];

const decode = (value, fallback) => {
  if (!value) return fallback;
  if (typeof value !== 'string') return value;
  try { return JSON.parse(value); } catch { return fallback; }
};

export function databaseForm(editing) {
  const engine = DATABASE_ENGINES.find(e => e.id === editing?.db_engine) || DATABASE_ENGINES[0];
  const options = decode(editing?.connection_options, {});
  return {
    name: editing?.name || '', db_host: editing?.db_host || '',
    db_port: String(editing?.db_port || engine.port), db_name: editing?.db_name || '',
    db_username: editing?.db_username || '', db_password: '', db_engine: engine.id,
    schemas: decode(editing?.db_schemas, [engine.schema].filter(Boolean)).join(', '),
    tls_mode: options.tls_mode || (editing ? 'legacy' : 'verify'),
    ca_file: engine.id !== 'sqlserver' && options.tls_mode === 'verify' ? options.ca_file || '' : '',
    server_hostname: engine.id === 'sqlserver' && options.tls_mode === 'verify' ? options.server_hostname || '' : '',
  };
}

export function changeDatabaseEngine(form, next) {
  const previous = DATABASE_ENGINES.find(e => e.id === form.db_engine);
  const engine = DATABASE_ENGINES.find(e => e.id === next);
  if (!engine) return form;
  // Mesin sebelumnya tidak dikenal: port bawaannya tak diketahui, jadi port isian dibiarkan.
  const portBawaan = !previous ? [] : previous.id === 'clickhouse' ? [8123, 8443] : [previous.port];
  return { ...form, db_engine: next, schemas: engine.schema || '',
    db_port: String(portBawaan.includes(Number(form.db_port)) ? engine.port : form.db_port),
    tls_mode: 'verify', ca_file: '', server_hostname: '' };
}

export function changeDatabaseTls(form, mode) {
  const automatic = form.db_engine === 'clickhouse' && [8123, 8443].includes(Number(form.db_port));
  return { ...form, tls_mode: mode,
    ca_file: mode === 'verify' ? form.ca_file : '',
    server_hostname: mode === 'verify' ? form.server_hostname : '',
    db_port: automatic ? String(mode === 'disable' ? 8123 : 8443) : form.db_port };
}

export function databasePayload(form, id) {
  const { schemas, tls_mode, ca_file, server_hostname, ...base } = form;
  const engine = DATABASE_ENGINES.find(e => e.id === base.db_engine);
  return { ...base, id, db_port: Number(base.db_port),
    db_schemas: schemas.split(',').map(s => s.trim()).filter(Boolean).length
      ? schemas.split(',').map(s => s.trim()).filter(Boolean) : [engine?.schema || base.db_name],
    ...(tls_mode === 'legacy' ? {} : { connection_options: {
      tls_mode,
      ca_file: tls_mode === 'verify' && base.db_engine !== 'sqlserver' ? ca_file || null : null,
      server_hostname: tls_mode === 'verify' && base.db_engine === 'sqlserver' ? server_hostname || null : null,
    } }),
  };
}

export function databaseFormErrors(form,{step=1,isEdit=false}={}) {
  const errors={};
  for(const [key,label] of [['name','Nama koneksi'],['db_host','Host'],['db_name','Nama database']]){
    if(!String(form[key] || '').trim())errors[key]=`${label} wajib diisi.`;
  }
  const port=Number(form.db_port);
  if(!Number.isInteger(port) || port<1 || port>65535)errors.db_port='Gunakan port 1–65535.';
  if(step===1){
    if(!String(form.db_username || '').trim())errors.db_username='Username wajib diisi.';
    if(!isEdit && !form.db_password)errors.db_password='Password wajib diisi untuk koneksi baru.';
  }
  return errors;
}

// Fase 2.7: alasan akun ditandai "hak berlebih" pada hasil probe. PostgreSQL/MySQL/MariaDB mengirim daftar,
// SQL Server satu kode.
const ALASAN_SQLSERVER = {
  elevated_role: 'peran administrator (sysadmin/db_owner/db_securityadmin)',
  database_write_permission: 'izin tulis database',
  schema_write_permission: 'izin tulis skema',
  object_write_permission: 'izin tulis objek',
};

export function alasanHakAkun(status) {
  if (status?.account_requirement !== 'select_only') return [];
  const alasan = status.permission_reason;
  const butir = Array.isArray(alasan) ? alasan : alasan ? [alasan] : [];
  return butir.map((a) => ALASAN_SQLSERVER[a] || a);
}
