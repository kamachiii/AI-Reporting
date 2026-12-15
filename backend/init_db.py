import asyncio
import hashlib
import os
import re
import subprocess
from datetime import datetime

import asyncpg
import bcrypt
from dotenv import load_dotenv

load_dotenv()

MIGRATIONS_DIR = os.path.join(os.path.dirname(__file__), "sql", "migrations")


def _is_comment_only(stmt: str) -> bool:
    """True jika statement hanya berisi komentar SQL (tanpa perintah).

    asyncpg 0.30 mem-bug AttributeError saat mengeksekusi statement
    yang hasilnya kosong (komentar murni) — kita lewati saja.
    """
    no_strings = re.sub(r"'[^']*'", "''", stmt)
    lines = [line.strip() for line in no_strings.splitlines()]
    return all(line == "" or line.startswith("--") for line in lines)


def pecah_sql(sql: str) -> list[str]:
    """Pecah skrip SQL per titik koma di tingkat atas.

    Titik koma di dalam literal '...', identifier "...", komentar -- dan /* */, serta dollar-quote
    ($$...$$ atau $tag$...$tag$) tidak memecah statement. Dulu split(";") biasa memotong literal komentar
    migrasi 036 sehingga instalasi baru dari nol gagal.
    """
    hasil, awal, i, n = [], 0, 0, len(sql)
    while i < n:
        c = sql[i]
        if c == "'" or c == '"':
            i += 1
            while i < n:
                if sql[i] == c:
                    if i + 1 < n and sql[i + 1] == c:  # kutip ganda = escape
                        i += 2
                        continue
                    break
                i += 1
        elif sql.startswith("--", i):
            akhir = sql.find("\n", i)
            i = n if akhir < 0 else akhir
        elif sql.startswith("/*", i):
            akhir = sql.find("*/", i + 2)
            i = n if akhir < 0 else akhir + 1
        elif c == "$":
            m = re.match(r"\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$", sql[i:])
            if m:
                tag = m.group(0)
                akhir = sql.find(tag, i + len(tag))
                i = n if akhir < 0 else akhir + len(tag) - 1
        elif c == ";":
            hasil.append(sql[awal:i].strip())
            awal = i + 1
        i += 1
    hasil.append(sql[awal:].strip())
    return [stmt for stmt in hasil if stmt and not _is_comment_only(stmt)]


def _read_sql_file(path: str, *, normalize_newlines: bool = False) -> str:
    with open(path, "r", encoding="utf-8") as file:
        contents = file.read()
    return contents.replace("\r\n", "\n") if normalize_newlines else contents


def _write_database_backup(dump_cmd: list[str], dump_path: str, env: dict[str, str]) -> tuple[bool, int, int]:
    succeeded = False
    try:
        with open(dump_path, "wb") as backup_file:
            result = subprocess.run(
                dump_cmd,
                stdout=backup_file,
                stderr=subprocess.DEVNULL,
                timeout=900,
                env=env,
                check=False,
            )
        size = os.path.getsize(dump_path)
        succeeded = result.returncode == 0 and size > 0
        return succeeded, result.returncode, size
    finally:
        if not succeeded:
            try:
                os.remove(dump_path)
            except OSError:
                pass


def _berkas_migrasi() -> list[str]:
    """Nama berkas migrasi yang dijalankan runner (urut); `*_rollback.sql` hanya dokumentasi rollback manual."""
    if not os.path.isdir(MIGRATIONS_DIR):
        return []
    return [f for f in sorted(os.listdir(MIGRATIONS_DIR))
            if f.endswith(".sql") and not f.endswith("_rollback.sql")]


async def ada_migrasi_tertunda(conn) -> bool:
    """True bila ada migrasi yang belum tercatat, atau keadaannya tak bisa dipastikan (tabel `_migrations` belum ada).

    Backup hanya berguna sebelum skema berubah; menjalankan ulang init_db.py tanpa migrasi baru tidak perlu
    membuang ratusan MB ke disk."""
    ada = await conn.fetchval("SELECT to_regclass('public._migrations') IS NOT NULL")
    if not ada:
        return True
    tercatat = {r["filename"] for r in await conn.fetch("SELECT filename FROM _migrations")}
    return any(f not in tercatat for f in _berkas_migrasi())


class MigrasiBerubah(RuntimeError):
    """Migrasi yang sudah diterapkan isinya berubah di repo."""


def checksum_migrasi(sql: str) -> str:
    """SHA-256 isi migrasi dengan akhir baris dinormalkan (checkout Windows CRLF = Linux LF)."""
    teks = sql.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(teks.encode("utf-8")).hexdigest()


async def run_migrations(conn):
    """
    Jalankan semua file .sql di sql/migrations/ secara terurut.
    Idempotent: file dengan nama yang sama tidak dijalankan dua kali
    (dilacak lewat tabel _migrations).

    Review 3.1: setiap migrasi menyimpan checksum isinya. Migrasi yang sudah diterapkan lalu
    diubah di repo ditolak (MigrasiBerubah) sebelum migrasi apa pun dijalankan: perubahan skema
    wajib lewat migrasi baru. Catatan lama tanpa checksum diisi dengan isi berkas saat ini.
    """
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS _migrations (
            filename VARCHAR(255) PRIMARY KEY,
            applied_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        )
    """)
    await conn.execute("ALTER TABLE _migrations ADD COLUMN IF NOT EXISTS checksum VARCHAR(64)")
    applied = {r["filename"]: r["checksum"]
               for r in await conn.fetch("SELECT filename, checksum FROM _migrations")}

    if not os.path.isdir(MIGRATIONS_DIR):
        return

    # File *_rollback.sql hanya dokumentasi rollback manual — TIDAK boleh
    # ter-apply otomatis, isinya justru membatalkan migration induknya
    # (mis. 005_knowledge_base_rollback.sql drop kolom buatan 005).
    berkas = _berkas_migrasi()
    isi = {}
    for fname in berkas:
        isi[fname] = await asyncio.to_thread(
            _read_sql_file, os.path.join(MIGRATIONS_DIR, fname), normalize_newlines=True)

    berubah = [f for f in berkas if applied.get(f) and applied[f] != checksum_migrasi(isi[f])]
    if berubah:
        raise MigrasiBerubah(
            "Migrasi yang sudah diterapkan berubah isinya: " + ", ".join(berubah)
            + ". Kembalikan isi berkasnya dan buat migrasi baru untuk perubahan skema.")
    tanpa_checksum = [f for f in berkas if f in applied and applied[f] is None]
    for fname in tanpa_checksum:
        await conn.execute("UPDATE _migrations SET checksum = $2 WHERE filename = $1",
                           fname, checksum_migrasi(isi[fname]))
    if tanpa_checksum:
        print(f"  [INFO] checksum dicatat untuk {len(tanpa_checksum)} migrasi lama.")

    for fname in berkas:
        if fname in applied:
            continue
        print(f"  applying migration: {fname} ...")
        try:
            async with conn.transaction():
                for stmt in pecah_sql(isi[fname]):
                    await conn.execute(stmt)
                await conn.execute(
                    "INSERT INTO _migrations (filename, checksum) VALUES ($1, $2)",
                    fname, checksum_migrasi(isi[fname]))
        except asyncpg.PostgresError as error:
            print(f"  [ERROR] migration {fname} gagal: {error}")
            raise


def _rotate_backups(backup_dir: str, max_keep: int = 3) -> None:
    """Simpan maksimal `max_keep` file backup terbaru, hapus sisanya."""
    if not os.path.exists(backup_dir):
        return
    existing_backups = sorted(
        [os.path.join(backup_dir, f) for f in os.listdir(backup_dir) if f.endswith((".dump", ".sql"))],
        key=os.path.getmtime
    )
    if len(existing_backups) > max_keep:
        for old_backup in existing_backups[:-max_keep]:
            try:
                os.remove(old_backup)
            except OSError as e_del:
                print(f"[WARN] Gagal rotasi backup {old_backup}: {e_del}")


def _allow_migration_without_backup() -> bool:
    return os.getenv("ALLOW_DB_MIGRATION_WITHOUT_BACKUP", "").strip().lower() in {
        "1", "true", "yes", "on"
    }


def _allow_backup_rotation() -> bool:
    """Rotasi menyala secara bawaan; `ROTATE_DB_BACKUPS=false` mematikannya (backup menumpuk tanpa batas)."""
    return os.getenv("ROTATE_DB_BACKUPS", "").strip().lower() not in {"0", "false", "no", "off"}


def _backup_keep() -> int:
    """Jumlah backup terbaru yang disimpan (`BACKUP_KEEP`, bawaan 3, minimal 1)."""
    try:
        return max(1, int(os.getenv("BACKUP_KEEP", "3")))
    except ValueError:
        return 3


def perintah_dump(db_name: str) -> list[str]:
    """pg_dump lewat kontainer dms_pg (lokal) atau langsung ke CORE_DB_HOST (image backend, BACKUP_PG_DUMP=langsung).

    Format custom (`-Fc`): terkompresi (sekitar sepersepuluh ukuran SQL polos), bisa dipulihkan sebagian, dan
    bisa diperiksa dengan `pg_restore --list`."""
    user = os.getenv('CORE_DB_USER', 'postgres')
    if os.getenv("BACKUP_PG_DUMP", "docker").strip().lower() == "langsung":
        return ["pg_dump", "-h", os.getenv('CORE_DB_HOST', 'localhost'), "-p", os.getenv('CORE_DB_PORT', '5432'),
                "-Fc", "-U", user, "-d", db_name]
    return ["docker", "exec", "dms_pg", "pg_dump", "-Fc", "-U", user, "-d", db_name]


def verifikasi_backup(dump_path: str, env: dict[str, str]) -> bool:
    """Backup baru dianggap sah hanya bila `pg_restore --list` bisa membaca daftar isinya (bukan sekadar tidak kosong)."""
    if os.getenv("BACKUP_PG_DUMP", "docker").strip().lower() == "langsung":
        perintah, stdin_path = ["pg_restore", "--list", dump_path], None
    else:
        perintah, stdin_path = ["docker", "exec", "-i", "dms_pg", "pg_restore", "--list"], dump_path
    try:
        with open(dump_path, "rb") if stdin_path else open(os.devnull, "rb") as masukan:
            hasil = subprocess.run(perintah, stdin=masukan, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   timeout=300, env=env, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return hasil.returncode == 0 and b"TABLE" in hasil.stdout


async def _backup_sebelum_migrasi(conn, db_name: str) -> None:
    """Dump database SEBELUM menyentuh apa pun, bila ada migrasi tertunda. Gagal -> `_enforce_backup_policy` memutuskan."""
    # Insiden 2026-08-31: DDL lama DROP-CREATE semua tabel di DB live tanpa backup.
    backup_dir = os.path.join(os.path.dirname(__file__), "backups")
    if not await ada_migrasi_tertunda(conn):
        print("[BACKUP] Dilewati: tidak ada migrasi tertunda.")
        return
    os.makedirs(backup_dir, exist_ok=True)
    dump_path = os.path.join(backup_dir, f"{db_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.dump")
    env = os.environ.copy()
    env["PGPASSWORD"] = os.getenv('CORE_DB_PASSWORD', '')
    backup_succeeded = False
    try:
        backup_succeeded, return_code, backup_size = await asyncio.to_thread(
            _write_database_backup, perintah_dump(db_name), dump_path, env
        )
        if backup_succeeded and not await asyncio.to_thread(verifikasi_backup, dump_path, env):
            backup_succeeded = False
            print("[WARN] Backup tidak lolos pemeriksaan pg_restore --list; dibuang.")
            try:
                os.remove(dump_path)
            except OSError:
                pass
        elif backup_succeeded:
            print(f"[BACKUP] Backup tersimpan dan terverifikasi: {dump_path} ({backup_size // 1024} KB)")
        else:
            print(f"[WARN] Backup gagal (rc={return_code}).")
    except FileNotFoundError:
        print("[WARN] pg_dump atau Docker CLI tidak tersedia untuk membuat backup.")
    _enforce_backup_policy(backup_succeeded, backup_dir)


def _enforce_backup_policy(backup_succeeded: bool, backup_dir: str) -> None:
    if backup_succeeded:
        if _allow_backup_rotation():
            _rotate_backups(backup_dir, max_keep=_backup_keep())
    elif _allow_migration_without_backup():
        print("[WARN] Melanjutkan tanpa backup karena opt-out eksplisit; gunakan hanya DB disposable.")
    else:
        raise RuntimeError(
            "Backup database gagal; migrasi dibatalkan. Untuk database disposable saja, "
            "set ALLOW_DB_MIGRATION_WITHOUT_BACKUP=true."
        )


def _bootstrap_passwords() -> tuple[str, str]:
    admin_password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
    user_password = os.getenv("BOOTSTRAP_USER_PASSWORD", "")
    missing = [
        name for name, value in (
            ("BOOTSTRAP_ADMIN_PASSWORD", admin_password),
            ("BOOTSTRAP_USER_PASSWORD", user_password),
        ) if not value
    ]
    if missing:
        raise RuntimeError(
            "Users table is empty. Set explicit bootstrap password(s): "
            + ", ".join(missing)
        )
    if min(len(admin_password), len(user_password)) < 16:
        raise RuntimeError("Bootstrap passwords must each be at least 16 characters")
    if max(len(admin_password.encode("utf-8")), len(user_password.encode("utf-8"))) > 72:
        raise RuntimeError("Bootstrap passwords must not exceed 72 UTF-8 bytes")
    if admin_password == user_password:
        raise RuntimeError("Bootstrap admin and user passwords must be different")
    return admin_password, user_password


async def init_db():
    # Kata kunci, bukan DSN: password ber-@ / % / : tetap tersambung.
    opsi_koneksi = {"host": os.getenv('CORE_DB_HOST'), "port": int(os.getenv('CORE_DB_PORT', '5432')),
                    "user": os.getenv('CORE_DB_USER'), "password": os.getenv('CORE_DB_PASSWORD'),
                    "database": os.getenv('CORE_DB_NAME'), "timeout": 10}

    db_name = os.getenv('CORE_DB_NAME', 'ai-dms')
    conn = await asyncpg.connect(**opsi_koneksi)
    try:
        # 0. Auto-backup (jaring penyelamat), hanya bila ada migrasi tertunda.
        await _backup_sebelum_migrasi(conn, db_name)

        # 1. Baca file DDL dasar (hapus karakter CR agar kompatibel Windows)
        ddl_path = os.path.join(os.path.dirname(__file__), "sql", "1_SCHEMA_BASE.sql")
        if os.path.exists(ddl_path):
            ddl = (await asyncio.to_thread(_read_sql_file, ddl_path)).replace("\r", "")
            statements = pecah_sql(ddl)
            # Review 3.1: skema dasar atomik, gagal di tengah tidak meninggalkan skema setengah jadi.
            async with conn.transaction():
                for stmt in statements:
                    await conn.execute(stmt)
            print("[OK] Database schema created/ensured (tanpa menghapus data).")
        else:
            print("[ERROR] 1_SCHEMA_BASE.sql tidak ditemukan di backend/sql/")
            return

        # 1b. Jaga invarian "tercatat = benar-benar diterapkan":
        #     buang record migration yang tabel targetnya tidak ada (sisa DDL lama),
        #     sehingga migration relevan dijalankan ulang, bukan di-skip.
        #     (Insiden 2026-08-31: migration 003 tercatat applied sejak 26 Agu
        #      padahal tabel di-rebuild DDL lama → fitur registry tidak pernah aktif.)
        migrations_table_exists = await conn.fetchval("""
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables WHERE table_name = '_migrations'
            )
        """)
        stale = 0
        if migrations_table_exists:
            stale = await conn.fetchval("""
                SELECT COUNT(*) FROM _migrations m
                WHERE m.filename IN ('003_db_connection_registry.sql')
                  AND NOT EXISTS (
                      SELECT 1 FROM information_schema.columns
                      WHERE table_name = 'tenants' AND column_name = 'db_connection_id'
                  )
            """)
        if stale:
            await conn.execute("DELETE FROM _migrations WHERE filename = '003_db_connection_registry.sql'")
            print("[INFO] Record migration 003 basi dibuang — akan dijalankan ulang.")

        # 2. Migrasi inkremental (terlacak & idempotent)
        print("[INFO] Menjalankan migrasi...")
        await run_migrations(conn)
        print("[OK] Migrasi selesai.")

        # 3. Cek apakah users sudah ada
        count = await conn.fetchval("SELECT COUNT(*) FROM users")
        if count == 0:
            admin_password, user_password = _bootstrap_passwords()
            print("[INFO] Seeding initial data...")

            await conn.execute("""
                INSERT INTO companies (code, name) VALUES ($1, $2)
                ON CONFLICT (code) DO NOTHING
            """, "CMP_01", "AutoDealer Corp")

            await conn.execute("""
                INSERT INTO branches (code, name, company_code) VALUES ($1, $2, $3)
                ON CONFLICT (code) DO NOTHING
            """, "JKT_01", "Jakarta", "CMP_01")
            await conn.execute("""
                INSERT INTO branches (code, name, company_code) VALUES ($1, $2, $3)
                ON CONFLICT (code) DO NOTHING
            """, "SBY_02", "Surabaya", "CMP_01")

            admin_hash = bcrypt.hashpw(admin_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
            admin_id = await conn.fetchval("""
                INSERT INTO users (username, password_hash, email, role) VALUES ($1, $2, $3, $4)
                ON CONFLICT (username) DO NOTHING
                RETURNING id
            """, "admin", admin_hash, "admin@dms.com", "admin")
            if admin_id is None:
                admin_id = await conn.fetchval("SELECT id FROM users WHERE username = $1", "admin")

            user_hash = bcrypt.hashpw(user_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
            user_id = await conn.fetchval("""
                INSERT INTO users (username, password_hash, email, role) VALUES ($1, $2, $3, $4)
                ON CONFLICT (username) DO NOTHING
                RETURNING id
            """, "user_jkt", user_hash, "user.jkt@dms.com", "user")
            if user_id is None:
                user_id = await conn.fetchval("SELECT id FROM users WHERE username = $1", "user_jkt")

            # Keputusan domain (2026-08-31): admin = pengatur sistem (orang FBS),
            # TIDAK punya penugasan cabang. Cabang hanya untuk role user.
            await conn.execute("""
                INSERT INTO user_branches (user_id, branches_code) VALUES ($1, $2)
                ON CONFLICT (user_id, branches_code) DO NOTHING
            """, user_id, "JKT_01")

            print("[OK] Seeding complete! Users: admin, user_jkt")
        else:
            print("[OK] Database already seeded. Skipping.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(init_db())
