"""SQL Guard (F2.3) + Verifier v2 (F2.3') — gerbang keamanan sebelum query
dieksekusi ke tenant DB.

Dua API dalam file ini:

1. `validate_readonly_query(sql, allowed_tables) -> str`  (F2.3, lama)
   Raise SqlGuardError (ValueError) pada setiap pelanggaran; bila lolos,
   KEMBALIKAN SQL final (dengan LIMIT dipaksa bila belum ada).
   API lama TIDAK diubah — perilaku & gerbangnya tetap persis seperti semula.

2. `verify_sql(sql, schema_config, kb_forbidden=None, budget=None) -> Verdict`
   (F2.3' Verifier v2, docs/PERANCANGAN-PIPELINE-AI-v2.md §2)
   Verifikasi TERSTRUKTUR gerbang offline #1–#4, mengembalikan dict Verdict
   `{ok, gate, reason, detail}` alih-alih raise — supaya query_verifier
   (gerbang #5 EXPLAIN) dan audit log bisa memakai keputusan per gerbang:
       gate: "bentuk" | "whitelist" | "profil" | "budget" | None (lolos)
       detail: konteks pelanggaran (mis. `objek`) atau, bila lolos,
               `final_sql` (LIMIT 500 dipaksa) + daftar tabel direferensikan.

Gerbang verify_sql (semua default-deny):
1. Parser & bentuk  — multi-statement, non-SELECT/UNION, INTO/COPY, lock
                      clause, SET, DML/DDL di posisi mana pun (termasuk di
                      dalam CTE), LIMIT > 500
2. Whitelist objek  — tabel & kolom di SEMUA node AST (subquery, CTE, join,
                      order by, dst.) dicocokkan ke `schema_config_json`
                      (bentuk: lihat schema_introspector) minus
                      `kb_forbidden` (tabel_dilarang dari knowledge base);
                      kolom tanpa kualifikasi divalidasi per-scope dengan
                      deteksi ambiguitas; identifier quoted dicek
                      case-sensitive (postgres), unquoted lowercase
3. Profil fitur     — SQL_FEATURE_PROFILE_V1: whitelist node AST + fungsi
                      (default-deny), RECURSIVE dilarang, hanya UNION ALL
                      (jumlah kolom sama), JOIN wajib ON dan terhubung
                      peta FK skema
4. Budget           — kedalaman AST, jumlah join, jumlah CTE, jumlah UNION

Catatan sqlglot: parse dilakukan dengan read=current_dialect() karena tenant DB
adalah PostgreSQL. Unparsable input tetap ditolak (fail-closed).
"""
import logging
from datetime import datetime
import math

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError
from sqlglot.optimizer.scope import Scope, build_scope
from app.services.database_source import current_dialect, current_source, schema_dialect, source_from_schema
from app.services.native_sql_dialect import parser_dialect, render_dialect
from app.services.batas_hasil import MAX_LIMIT

logger = logging.getLogger(__name__)

# Fungsi yang dipakai untuk DoS / manipulasi waktu eksekusi.
# pg_sleep & varianten; daftar kecil dan eksplisit (bukan blacklist luas).
_DANGEROUS_FUNCTIONS = {
    "pg_sleep",
    "pg_sleep_for",
    "pg_sleep_until",
    "pg_terminate_backend",
    "pg_cancel_backend",
}

MAX_EXPORT_LIMIT = 100_001  # 100.000 baris + satu baris sentinel untuk deteksi potong
DEFAULT_LIMIT = MAX_LIMIT


class SqlGuardError(ValueError):
    """Pelanggaran kebijakan query read-only. Subclass ValueError agar
    penanganan lama (wrap ValueError -> HTTP 400) tetap bekerja."""


def _extract_table_names(tree: exp.Expression) -> set[str]:
    """Kumpulkan semua nama tabel yang direferensikan AST (tanpa alias)."""
    names: set[str] = set()
    for table in tree.find_all(exp.Table):
        # table.name = nama tabel tanpa katalog/schema; jangan pakai str(table)
        # karena itu bisa "schema.table" atau "db.schema.table".
        names.add(table.name.lower())
    return names


def _has_dangerous_function(tree: exp.Expression) -> str | None:
    for func in tree.find_all(exp.Anonymous):
        if func.name.lower() in _DANGEROUS_FUNCTIONS:
            return func.name
    # sqlglot bisa memetakan beberapa fungsi ke kelas ekspresi khusus,
    # jadi cek juga semua Anonymous di atas sudah cukup untuk pg_sleep.
    return None


def validate_readonly_query(sql: str, allowed_tables: set[str]) -> str:
    """Validasi satu statement SELECT read-only terhadap whitelist tabel.

    Args:
        sql: teks query dari user/planner.
        allowed_tables: nama tabel (lowercase) yang boleh disentuh.

    Returns:
        SQL final yang siap dieksekusi — LIMIT dipaksa bila belum ada
        (query tanpa LIMIT diberi LIMIT DEFAULT_LIMIT).

    Raises:
        SqlGuardError (ValueError): bila query melanggar kebijakan.
    """
    if not sql or not sql.strip():
        raise SqlGuardError("Query kosong")

    # --- Gerbang 1: parse tunggal, fail-closed ---
    try:
        statements = sqlglot.parse(sql, read=parser_dialect())
    except ParseError as e:
        raise SqlGuardError(f"SQL tidak bisa diparse: {e}") from e

    # buang None (sqlglot bisa menghasilkan None untuk ';')
    statements = [s for s in statements if s is not None]
    if not statements:
        raise SqlGuardError("Tidak ada statement yang bisa dievaluasi")
    if len(statements) > 1:
        raise SqlGuardError("Multi-statement tidak diizinkan")

    tree = statements[0]

    # --- Gerbang 2: read-only, SELECT tunggal di root ---
    if not isinstance(tree, exp.Select):
        kind = type(tree).__name__
        raise SqlGuardError(
            f"Hanya SELECT yang diizinkan (ditemukan: {kind})")

    # SELECT INTO menulis tabel baru — masih exp.Select, blokir eksplisit
    if tree.args.get("into"):
        raise SqlGuardError("SELECT INTO tidak diizinkan")

    # --- Gerbang 4: fungsi berbahaya (cek sebelum whitelist agar pesan jelas) ---
    dangerous = _has_dangerous_function(tree)
    if dangerous:
        raise SqlGuardError(f"Fungsi tidak diizinkan: {dangerous}")

    # --- Gerbang 3: whitelist tabel ---
    referenced = _extract_table_names(tree)
    allowed_lower = {t.lower() for t in allowed_tables}
    unknown = sorted(referenced - allowed_lower)
    if unknown:
        raise SqlGuardError(
            f"Tabel di luar whitelist: {', '.join(unknown)}")

    # --- Gerbang 5: LIMIT wajib, cap 500 ---
    limit_arg = tree.args.get("limit")
    if limit_arg is not None:
        limit_expr = limit_arg.expression if hasattr(limit_arg, "expression") else limit_arg
        try:
            limit_value = int(limit_expr.sql(dialect=render_dialect()).strip())
        except (ValueError, AttributeError):
            raise SqlGuardError("LIMIT harus berupa angka tetap")
        if limit_value > MAX_LIMIT:
            raise SqlGuardError(f"LIMIT maksimal {MAX_LIMIT} (ditemukan: {limit_value})")
        final_sql = tree.sql(dialect=render_dialect())
    else:
        # tanpa LIMIT -> sisipkan default (builder bawaan sqlglot)
        tree = tree.limit(DEFAULT_LIMIT)
        final_sql = tree.sql(dialect=render_dialect())

    logger.debug("sql_guard: query lolos (%d tabel direferensikan)", len(referenced))
    return final_sql


# ============================================================================
# F2.3' Verifier v2 — gerbang offline #1–#4 (docs/PERANCANGAN-PIPELINE-AI-v2.md
# §2 dan §9). verify_sql() mengembalikan Verdict terstruktur; fungsi lama di
# atas tetap utuh demi kompatibilitas pemanggil existing.
# ============================================================================

# PROFILE_VERSION is derived from the active profile below.

# --- Gerbang 3: profil fitur SQL versioned (docs v2 §9) ---------------------
# Analogi: whitelist "kosakata" SQL reporting. DEFAULT-DENY: node AST yang
# tidak tercantum = tolak. Kosakata baru hanya lewat revisi profil versioned
# + uji katalog serangan + changelog (jangan dibuka diam-diam).
#
# SQL_FEATURE_PROFILE_V1: struktur dict publik (untuk introspeksi/audit);
# implementasi memakai frozenset turunannya di bawah agar cepat.
#
# CHANGELOG v1 -> v2 (2026-09-15, Fase B durable fix; bukti probe live TST_01):
# 1. Node "Window" diizinkan. Alasan: fungsi window (COUNT/SUM/ROW_NUMBER
#    OVER()) murni analitik read-only atas result set — tidak menambah
#    kemampuan eksfiltrasi di luar yang sudah diizinkan SELECT; dibatasi
#    LIMIT 500 + budget + EXPLAIN. Uji: katalog serangan Window dipindah ke
#    positif; CROSS JOIN / tanpa ON tetap ditolak.
# 2. Aturan "JOIN wajib lewat peta FK" menjadi FK-BILA-ADA: bila skema
#    mendeklarasikan NOL foreign key (ERP legacy tanpa constraint FK fisik —
#    kasus nyata TST_01: 0 FK di skema public), cek konektivitas dilewati
#    karena tidak punya sinyal (menolak semua = merusak availability tanpa
#    nilai keamanan). Perlindungan tersisa: ON/USING wajib + CROSS dilarang
#    + budget join + EXPLAIN cost. Bila skema PUNYA FK, aturan lama berlaku
#    penuh (katalog serangan no-FK-pair tetap ditolak).
# V1 dibekukan apa adanya untuk audit (test mengunci version == 1).
SQL_FEATURE_PROFILE_V1 = {
    # V1 DIBEKUKAN: "version" literal 1 (test mengunci). Jangan pakai
    # PROFILE_VERSION di sini agar revisi berikut tidak mengubah sejarah.
    "version": 1,
    # konstruksi struktur query yang boleh muncul di AST
    "node_types": [
        # kerangka statement
        "Select", "From", "Join", "Where", "Group", "Order", "Ordered",
        "Limit", "With", "CTE", "Union", "Subquery", "Sub", "Paren",
        "Alias", "Distinct", "Table", "TableAlias", "Column", "Identifier",
        "Star",
        # literal, tipe & predikat
        "Literal", "Boolean", "Null", "DataType", "Interval", "Var",
        "Cast", "Case", "If",   # If = cabang WHEN pada CASE (sqlglot 26)
        "In", "Is", "Between", "Like", "ILike", "Not", "And", "Or",
        # operator perbandingan & aritmetika
        "EQ", "NEQ", "GT", "GTE", "LT", "LTE",
        "Add", "Sub", "Mul", "Div", "Mod", "Neg", "DPipe",
    ],
    # fungsi (kelas ekspresi sqlglot) — reporting umum PostgreSQL
    "functions": [
        # agregasi
        "Count", "Sum", "Avg", "Min", "Max",
        # string
        "Lower", "Upper", "Length", "Concat", "Substring", "Trim",
        "Left", "Right", "Nullif", "Coalesce", "Greatest", "Least",
        # tanggal & numerik
        "Extract", "TimeToStr", "TimestampTrunc",  # to_char(), date_trunc()
        "CurrentDate", "CurrentTimestamp", "CurrentTime",
        "Abs", "Round", "Ceil", "Floor",
    ],
    # fungsi yang sqlglot TIDAK petakan ke kelas ekspresi (tetap exp.Anonymous)
    # tapi aman untuk reporting — wajib eksplisit, sisanya default-deny
    "anonymous_functions": ["replace"],
    # denylist eksplisit — dokumentasi kebijakan + pesan error yang jelas;
    # pencegahan aktual tetap default-deny (fungsi di luar daftar = tolak)
    "denylist_functions": [
        # DoS / manipulasi waktu
        "pg_sleep", "pg_sleep_for", "pg_sleep_until",
        # jaringan antar-DB
        "dblink", "dblink_exec",
        # akses file & large object server
        "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file",
        "lo_import", "lo_export", "lo_get", "lo_put",
        # administrasi sesi
        "pg_terminate_backend", "pg_cancel_backend", "pg_reload_conf",
    ],
    # konstruksi yang DILARANG eksplisit (v2 §9 awal dilarang)
    "denylist_constructions": [
        "DDL/DML apa pun", "WITH RECURSIVE", "UNION (dedup, non-ALL)",
        "CROSS JOIN", "JOIN tanpa ON", "JOIN di luar peta FK",
        "window function", "HAVING", "OFFSET", "EXISTS", "set-returning func",
    ],
}

# --- Profil v2: revisi terkontrol dari v1 (lihat CHANGELOG di atas) ---------
# V1 dibekukan; implementasi + test berjalan di atas V2.
SQL_FEATURE_PROFILE_V2 = {
    "version": 2,
    "node_types": SQL_FEATURE_PROFILE_V1["node_types"] + [
        # Analitik read-only atas result set. "Window" = COUNT/SUM/... OVER();
        # "RowNumber" = ROW_NUMBER() (kelas exp tersendiri di sqlglot, bukan
        # Anonymous). Fungsi window bernama lain (RANK/LAG/...) tetap deny
        # sampai ada kebutuhan terbukti — buka satu per satu, jangan borongan.
        # Dibatasi LIMIT 500 + budget + EXPLAIN; tanpa kemampuan eksfiltrasi
        # baru di luar SELECT yang sudah diizinkan.
        # "Filter" = klausa agregasi FILTER (WHERE ...) standar PostgreSQL
        "Window", "RowNumber", "Filter", "Having", "Exists",
    ],
    "functions": list(SQL_FEATURE_PROFILE_V1["functions"]),
    "anonymous_functions": list(SQL_FEATURE_PROFILE_V1["anonymous_functions"]),
    "denylist_functions": list(SQL_FEATURE_PROFILE_V1["denylist_functions"]),
    # v2: "JOIN di luar peta FK", window, HAVING, dan EXISTS dibuka setelah
    # whitelist tabel/kolom, budget kompleksitas, EXPLAIN, dan timeout tersedia;
    # JOIN tanpa FK ditangani aturan FK-BILA-ADA di _cek_join_fk.
    "denylist_constructions": [
        "DDL/DML apa pun", "WITH RECURSIVE", "UNION (dedup, non-ALL)",
        "CROSS JOIN", "JOIN tanpa ON",
        "OFFSET", "set-returning func",
    ],
    # Kebijakan JOIN v2: "fk-bila-ada" (lihat _cek_join_fk).
    "join_policy": "fk-bila-ada",
}

# V3: bounded calendars and UNION dedup are read-only reporting operations.
# Static series bounds prevent expansion before EXPLAIN. UNION retains the
# existing branch-count, AST-depth, EXPLAIN cost and execution limits.
SQL_FEATURE_PROFILE_V3 = {
    **SQL_FEATURE_PROFILE_V2,
    "version": 3,
    "functions": SQL_FEATURE_PROFILE_V2["functions"] + ["ExplodingGenerateSeries"],
    "denylist_constructions": [
        "DDL/DML apa pun", "WITH RECURSIVE", "unbounded CROSS JOIN", "JOIN tanpa ON",
        "OFFSET", "unbounded set-returning func",
    ],
    "series_max_rows": 500,
    "cross_join_policy": "single-row-sources-only",
    "max_independent_ctes": 8,
}
# V4: PostgreSQL ~ and ~* are read-only predicates, including numeric
# boundaries for service intervals. Table/column checks, EXPLAIN, budget and
# statement timeout still apply. Historical profiles remain unchanged.
SQL_FEATURE_PROFILE_V4 = {
    **SQL_FEATURE_PROFILE_V3,
    "version": 4,
    "node_types": SQL_FEATURE_PROFILE_V3["node_types"] + ["RegexpLike", "RegexpILike"],
}
# V5: BOOL_OR classifies a service package once per WO before aggregation.
# This read-only boolean aggregate replaces equivalent CASE/FILTER forms.
# Regex/table/column checks, AST budgets, EXPLAIN and execution limits remain.
SQL_FEATURE_PROFILE_V5 = {
    **SQL_FEATURE_PROFILE_V4,
    "version": 5,
    "functions": SQL_FEATURE_PROFILE_V4["functions"] + ["LogicalOr"],
}
# V6: literal VALUES provides a fixed package/calendar domain for LEFT JOIN.
# Only literal scalar cells are accepted, at most 500 rows and 64 columns.
# Column aliases are resolved per scope. Functions, subqueries and identifiers
# inside cells remain denied, alongside the existing attack catalog and budgets.
SQL_FEATURE_PROFILE_V6 = {
    **SQL_FEATURE_PROFILE_V5, 'version': 6,
    'node_types': SQL_FEATURE_PROFILE_V5['node_types'] + ['Values', 'Tuple'],
    'values_max_rows': 500, 'values_max_columns': 64,
}
# V7: resolve derived columns and UNION arity through sqlglot's lexical scopes.
# This enables approved CTE/subquery SELECT * projections without treating a
# same-named physical table as a CTE. Physical sources remain checked against
# the effective schema and KB denylist. Unknown expansions fail closed.
SQL_FEATURE_PROFILE_V7 = {
    **SQL_FEATURE_PROFILE_V6,
    'version': 7,
    'scope_resolution': 'lexical-derived-output-v1',
}
# V8: permit up to eight acyclic named stages with dependency depth at most
# five. This covers the audited top-N-per-period plus OTHER plan (6 CTEs,
# depth 5, AST depth 11, 3 joins); deeper chains remain rejected. EXPLAIN,
# statement timeout, read-only execution, and AST depth 32 remain in force.
SQL_FEATURE_PROFILE_V8 = {
    **SQL_FEATURE_PROFILE_V7,
    'version': 8,
    'max_cte_dependency_depth': 5,
}
# V9: final SQL expands physical-table wildcards to effective-schema columns.
# Derived CTE/subquery stars remain supported and inherit those bounded
# projections; a wildcard can no longer expose columns hidden from a role.
SQL_FEATURE_PROFILE_V9 = {
    **SQL_FEATURE_PROFILE_V8,
    'version': 9,
    'physical_star_policy': 'expand-to-effective-schema',
}
# V10: audited reporting queries use PostgreSQL RANK/DENSE_RANK and null-safe
# comparisons. Ranking calls must be zero-argument functions directly under
# OVER; no arbitrary overloads or function namespace is enabled. Null-safe
# operators retain their PostgreSQL semantics without rewriting NULL filters.
# Effective-schema/KB object checks, read-only, budgets, EXPLAIN and caps remain.
# Historical V9 is unchanged. See PROGRES for local source and attack tests.
SQL_FEATURE_PROFILE_V10 = {
    **SQL_FEATURE_PROFILE_V9,
    'version': 10,
    'node_types': SQL_FEATURE_PROFILE_V9['node_types'] + ['NullSafeEQ','NullSafeNEQ'],
    'anonymous_functions': SQL_FEATURE_PROFILE_V9['anonymous_functions'] + ['rank','dense_rank'],
}
# V11: derived column lists retain their lexical, positional output names,
# including bounded literal VALUES and partial reference aliases. Physical
# table column-list renaming cannot be proven against a role-filtered schema
# and must first project allowed columns in a derived SELECT. No ACL changes.
SQL_FEATURE_PROFILE_V11 = {
    **SQL_FEATURE_PROFILE_V10,
    'version': 11,
    'scope_resolution': 'lexical-derived-named-output-v2',
    'physical_column_alias_policy': 'project-approved-columns-first',
}
SQL_FEATURE_PROFILE_V12 = {
    **SQL_FEATURE_PROFILE_V11, 'version': 12,
    # Audits12340/7301: built-in string trimming and explicit public-qualified
    # references are the same permitted read sources; no arbitrary function,
    # database or schema access is granted. Physical column filters still apply.
    'anonymous_functions': SQL_FEATURE_PROFILE_V11['anonymous_functions'] + ['btrim'],
    'schema_policy': 'public-only-explicit-or-implicit',
    'node_types':SQL_FEATURE_PROFILE_V11['node_types'] + ['Offset'],
    'join_policy':'approved-sources-with-explain-budget',
}
SQL_FEATURE_PROFILE_V13 = {
    **SQL_FEATURE_PROFILE_V12, 'version': 13,
    # Native scalar date-part functions. No external access or side effects.
    'functions': SQL_FEATURE_PROFILE_V12['functions'] + [
        'Year', 'Month', 'Day', 'TsOrDsToDate', 'TimeStrToTime',
        'DateFromParts', 'DateAdd', 'DateSub', 'DateDiff', 'TryCast',
    ],
}

SQL_FEATURE_PROFILE_V14 = {
    **SQL_FEATURE_PROFILE_V13, 'version': 14,
    'qualified_column_policy':'match-physical-catalog-schema-and-lexical-source',
    'alias_case_policy':'source-identifier-rules',
    'having_alias_policy':'mysql-mariadb-current-select-only',
}

SQL_FEATURE_PROFILE_V15 = {
    **SQL_FEATURE_PROFILE_V14, 'version': 15,
    # Native constants only. No command/function or statement policy changes.
    'node_types': SQL_FEATURE_PROFILE_V14['node_types'] + ['National','HexString'],
    'native_literal_policy':'unicode-and-hex-constants-remain-data',
}

SQL_FEATURE_PROFILE_V16 = {
    **SQL_FEATURE_PROFILE_V15, 'version': 16,
    'clickhouse_policy': 'native-readonly-no-settings-format-or-external-sources',
}
SQL_FEATURE_PROFILE_V17 = {
    **SQL_FEATURE_PROFILE_V16, 'version': 17,
    # DATE(column) is a scalar date extraction, including native ClickHouse
    # daily grouping. Every column/subquery/function argument is still checked.
    'functions': SQL_FEATURE_PROFILE_V16['functions'] + ['Date'],
}
SQL_FEATURE_PROFILE_V18 = {
    **SQL_FEATURE_PROFILE_V17, 'version': 18,
    'mariadb_render_policy':'preserve-native-regexp-no-mysql-function-substitution',
}
SQL_FEATURE_PROFILE_V19 = {
    **SQL_FEATURE_PROFILE_V18, 'version': 19,
    # Native conditional counts only. All argument/source nodes still traverse
    # the same default-deny checks; this is not a generic combinator allowance.
    'engine_functions': {'clickhouse': ['CountIf']},
}
_ACTIVE_PROFILE = SQL_FEATURE_PROFILE_V19
PROFILE_VERSION = _ACTIVE_PROFILE['version']

_STRUKTUR_WHITELIST = frozenset(_ACTIVE_PROFILE["node_types"])
_FUNGSI_WHITELIST = frozenset(_ACTIVE_PROFILE["functions"])
_FUNGSI_ANONIM_WHITELIST = frozenset(_ACTIVE_PROFILE["anonymous_functions"])
_DENYLIST_FUNGSI = frozenset(_ACTIVE_PROFILE["denylist_functions"])


def _cek_series_terbatas(node) -> str | None:
    """Prove a literal series has <=500 rows before any database call.

    No variables, table columns, nested queries or arbitrary functions may
    define its bounds. Timestamp calendars use fixed literal intervals.
    """
    reason = "generate_series memerlukan batas literal dan maksimal 500 baris"
    def literal(value):
        while isinstance(value, exp.Cast):
            value = value.this
        return value if isinstance(value, exp.Literal) else None
    start, end = literal(node.args.get("start")), literal(node.args.get("end"))
    step = node.args.get("step")
    try:
        if start is None or end is None:
            return reason
        if not start.is_string and not end.is_string:
            amount = literal(step) if step is not None else exp.Literal.number(1)
            if amount is None or amount.is_string:
                return reason
            first, last, increment = int(start.this), int(end.this), int(amount.this)
            if increment == 0:
                return reason
            delta = (last - first) / increment
            count = math.floor(delta) + 1 if delta >= 0 else 0
        else:
            if not (start.is_string and end.is_string and isinstance(step, exp.Interval)):
                return reason
            for endpoint in (node.args.get("start"), node.args.get("end")):
                while isinstance(endpoint, exp.Cast):
                    if endpoint.args["to"].this not in {exp.DataType.Type.DATE, exp.DataType.Type.TIMESTAMP}:
                        return reason
                    endpoint = endpoint.this
            first, last = datetime.fromisoformat(start.this), datetime.fromisoformat(end.this)
            # Timestamp without time zone only: timezone/DST calendars need a
            # separate proof rather than assuming a fixed duration.
            if first.tzinfo or last.tzinfo:
                return reason
            amount = literal(step.this)
            if amount is None:
                return reason
            increment = int(amount.this)
            if increment == 0:
                return reason
            unit = str(step.args.get("unit") or "").lower().rstrip("s")
            if unit in {"month", "year"}:
                if first.day != 1 or last.day != 1 or first.time() != last.time():
                    return reason
                months = (last.year-first.year)*12 + last.month-first.month
                delta = months / (increment * (12 if unit == "year" else 1))
            else:
                seconds = {"day": 86400, "week": 604800, "hour": 3600,
                           "minute": 60, "second": 1}.get(unit)
                if not seconds:
                    return reason
                delta = (last-first).total_seconds() / (increment*seconds)
            count = math.floor(delta)+1 if delta >= 0 else 0
        return None if count <= SQL_FEATURE_PROFILE_V3["series_max_rows"] else reason
    except (ValueError, TypeError, OverflowError):
        return reason

# Node yang dilarang DI POSISI MANA PUN (gerbang #1, defense-in-depth untuk
# DML yang disembunyikan di dalam CTE, mis. WITH x AS (DELETE ...) SELECT ...).
# Dicek per nama tipe (string) agar aman terhadap perbedaan versi sqlglot.
_NODE_TERLARANG_DI_MANA_PUN = frozenset({
    "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter",
    "Truncate", "Copy", "Set", "Command", "Transaction", "Commit",
    "Rollback", "Grant", "Use", "Analyze", "Vacuum", "LoadData", "Call",
})

# --- Gerbang 4: budget kompleksitas (default; bisa dioverride per panggilan) -
SOFT_DEPTH_WARNING = 12
HARD_DEPTH_LIMIT = 32
DEFAULT_BUDGET = {
    # Depth 12 menghasilkan peringatan, bukan penolakan. Batas keras 32 tetap
    # melindungi parser/verifier dari nesting ekstrem dan tidak dapat dioverride.
    "kedalaman_ast": HARD_DEPTH_LIMIT,
    "jumlah_join": 6,
    "jumlah_cte": 4,
    "jumlah_union": 3,
}


def _verdict(ok: bool, gate: str | None, reason: str, *, failure_code=None, **detail) -> dict:
    """Bentuk Verdict seragam: {ok, gate, reason, detail}."""
    result={"ok": ok, "gate": gate, "reason": reason, "detail": detail}
    if not ok:
        from app.services.query_failure import failure
        code=failure_code or {'profil':'sql_parser_unsupported','budget':'query_complexity_exceeded',
                             'whitelist':'schema_reference_unresolved','bentuk':'sql_parser_unsupported'}.get(gate,'query_check_failed')
        result['failure']=failure(code,'application_check','sql_guard',sql_executed=False,
            admin_detail={'gate':gate,'reason':reason,**detail})
    return result


def _norm_identifier(node) -> str:
    """Normalisasi identifier postgres: unquoted -> lowercase (case-insensitive),
    quoted -> dipertahankan persis (case-sensitive)."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node if current_source().db_engine == 'clickhouse' else node.lower()
    nama = node.name
    if current_source().db_engine in {'sqlserver','clickhouse'} and current_source().exact_columns:return nama
    return nama if getattr(node, "quoted", False) else nama.lower()


def _nama_cte(cte) -> str:
    alias = cte.args.get("alias")
    return _norm_identifier(alias.this) if alias is not None else cte.alias_or_name.lower()


def _punya_kolom(sets: tuple, nama: str) -> bool:
    """sets = (kolom asli, kolom lowercase). Nama sudah dinormalisasi
    (quoted = exact, unquoted = lowercase)."""
    asli, kecil = sets
    return nama in asli or nama.lower() in kecil


def _dua_set(nama_list) -> tuple:
    daftar = [n for n in nama_list if n]
    return (set(daftar), set() if current_source().exact_columns else {n.lower() for n in daftar})


def _kedalaman_ast(node) -> int:
    """Kedalaman = jumlah node terdalam dari root (root dihitung 1)."""
    anak = list(node.iter_expressions())
    if not anak:
        return 1
    return 1 + max(_kedalaman_ast(a) for a in anak)


def _daun_union(union):
    """Kumpulkan Select daun dari pohon UNION (kiri dulu)."""
    if isinstance(union, exp.Union):
        return _daun_union(union.this) + _daun_union(union.expression)
    return [union]


class _KonteksSkema:
    """Resolusi tabel/kolom terhadap schema_config_json untuk gerbang #2.

    Bentuk schema_config mengikuti schema_introspector.introspect_schema():
        {"tables": {nama: {"columns": [{"name", ...}],
                           "foreign_keys": [{"column", "references_table",
                                             "references_column"}], ...}}}
    """

    def __init__(self, tree, schema_config, tabel_dilarang):
        self.source = source_from_schema(schema_config)
        self._key=lambda value:value if self.source.exact_tables else value.lower()
        tabels = (schema_config or {}).get("tables", {}) or {}
        self.kolom_tabel: dict[str, tuple] = {}
        self._kolom_tabel_urut: dict[str, tuple[str, ...]] = {}
        for nama, info in tabels.items():
            columns = tuple(c.get("name", "") for c in info.get("columns", [])
                            if c.get("name"))
            self._kolom_tabel_urut[self._key(nama)] = columns
            self.kolom_tabel[self._key(nama)] = _dua_set(columns)
        # peta FK: nama tabel -> set tabel yang dirujuk FK-nya
        self.fk_tabel: dict[str, set] = {}
        for nama, info in tabels.items():
            rujukan = {
                self._key(fk.get("references_table", ""))
                for fk in info.get("foreign_keys", []) if fk.get("references_table")
            }
            if rujukan:
                self.fk_tabel[self._key(nama)] = rujukan
        self.dilarang = {t.lower() for t in (tabel_dilarang or [])}

        # CTE: nama -> body AST (Select/Union); nama CTE = referensi lokal
        self.tree = tree
        self.cte_body: dict[str, object] = {}
        for w in tree.find_all(exp.With):
            for cte in w.expressions:
                self.cte_body[_nama_cte(cte)] = cte.this
        # semua node Table di query (untuk daftar tabel direferensikan)
        self.tree_sumber: list = list(tree.find_all(exp.Table))

        # Bind each Table AST node to the source selected in its lexical SQL
        # scope. A global CTE-name map is not sufficient: a CTE can shadow a
        # physical table name while its own body still refers to that table.
        self._scope_by_expression: dict[int, Scope] = {}
        self._table_source: dict[int, object] = {}
        self._table_outer_columns: dict[int, tuple[str, ...]] = {}
        self._table_reference_columns: dict[int, tuple[str, ...]] = {}
        root_scope = build_scope(tree)
        if root_scope is None:
            raise ValueError("SQL scope tidak dapat diresolusikan")
        for scope in root_scope.traverse():
            self._scope_by_expression[id(scope.expression)] = scope
            for _, (source_node, source) in scope.selected_sources.items():
                self._table_source[id(source_node)] = source
                if isinstance(source, Scope) and source.outer_columns:
                    self._table_outer_columns[id(source_node)] = tuple(source.outer_columns)
                alias=source_node.args.get('alias')
                if isinstance(source,Scope) and alias and alias.args.get('columns'):
                    self._table_reference_columns[id(source_node)]=tuple(_norm_identifier(c) for c in alias.args['columns'])

        self._cte_output: dict[str, tuple | None] = {}
        self._cte_fallback: dict[str, frozenset] = {}
        self._sub_output: dict[int, tuple | None] = {}
        self._sub_fallback: dict[int, frozenset] = {}
        self._scope_sumber: dict[int, list] = {}
        self._scope_alias: dict[int, dict] = {}

    # -- gerbang 2a: tabel ----------------------------------------------------
    def _alias_key(self,node):
        return _norm_identifier(node) if self.source.db_engine=='postgresql' else self._key(node.name)

    def _table_key(self, tb):
        name = _norm_identifier(tb.this) if self.source.db_engine=='postgresql' else self._key(tb.name)
        schema = (tb.db if self.source.db_engine!='postgresql' else _norm_identifier(tb.args.get('db'))) or self.source.db_schemas[0]
        qualified = f'{schema}.{name}'
        if self._key(qualified) in self.kolom_tabel:return self._key(qualified)
        # Legacy snapshots contain bare names only, within the default schema.
        if self._key(schema) == self._key(self.source.db_schemas[0]):return name
        return self._key(qualified)

    def _outside_source(self, tb):
        return bool((tb.catalog and self._key(tb.catalog) != self._key(self.source.db_name))
                    or (tb.db and self._key(tb.db) not in {self._key(s) for s in self.source.db_schemas}))

    def cek_tabel(self, tb) -> str | None:
        """Pesan pelanggaran bila referensi tabel tidak valid, None bila OK."""
        if self._outside_source(tb):
            return (f"referensi katalog/skema di luar cakupan tidak diizinkan: "
                    f"{tb.sql(dialect=render_dialect())}")
        if isinstance(tb.this, exp.ExplodingGenerateSeries):
            return _cek_series_terbatas(tb.this)
        nama = self._table_key(tb)
        source = self._table_source.get(id(tb))
        if isinstance(source, Scope):
            return None  # derived source; physical tables in its scope are checked separately
        alias=tb.args.get('alias')
        if alias and alias.args.get('columns'):
            return 'Daftar alias kolom tabel fisik tidak dapat dibuktikan terhadap skema efektif. Proyeksikan kolom yang diizinkan ke CTE/subquery sebelum mengganti namanya.'
        if nama in self.cte_body and source is None:
            return f"referensi CTE '{nama}' tidak dapat diresolusikan per scope"
        if nama.lower() in self.dilarang or tb.name.lower() in self.dilarang:
            return (f"tabel '{nama}' ada di daftar tabel_dilarang "
                    f"(knowledge base)")
        if nama not in self.kolom_tabel:
            return f"tabel di luar whitelist: {nama}"
        return None

    # -- sumber scope: ("tabel", nama) | ("cte", Select/Union) | ... --------
    def _sumber_dari_node(self, node):
        if isinstance(node, exp.Values):
            return ('values', node)
        if isinstance(node, exp.Table):
            if isinstance(node.this, exp.ExplodingGenerateSeries):
                return ("series", node)
            nama = self._table_key(node)
            source = self._table_source.get(id(node))
            if isinstance(source, Scope):
                if self._table_outer_columns.get(id(node)) or self._table_reference_columns.get(id(node)):
                    return ('named', (node,source))
                return ("cte", source.expression)
            return ("tabel", nama)
        if isinstance(node, exp.Subquery):
            source = self._table_source.get(id(node))
            if isinstance(source,Scope) and (self._table_outer_columns.get(id(node)) or self._table_reference_columns.get(id(node))):
                return ('named',(node,source))
            return ("sub", source.expression if isinstance(source, Scope) else node)
        return None

    def _tabel_dalam(self, body, visiting=None) -> frozenset:
        """Tabel fisik dalam body, mengikuti binding scope dan menghindari siklus."""
        visiting = set() if visiting is None else visiting
        if id(body) in visiting:
            return frozenset()
        visiting.add(id(body))
        hasil = set()
        for tb in body.find_all(exp.Table):
            if isinstance(tb.this, exp.ExplodingGenerateSeries):
                continue
            nama = self._table_key(tb)
            source = self._table_source.get(id(tb))
            if isinstance(source, Scope):
                hasil.update(self._tabel_dalam(source.expression, visiting))
            elif nama in self.kolom_tabel:
                hasil.add(nama)
        return frozenset(hasil)

    def _infer_output(self, body):
        """Set nama output; `*` dikembangkan dari sumber terikat per scope."""
        names = self._infer_output_ordered(body, set())
        return _dua_set(names) if names is not None else None

    def _source_output(self, source_node, source, visiting):
        if isinstance(source, Scope):
            names=self._infer_output_ordered(source.expression,set(visiting))
            if names is None:return None
            for declared in (self._table_outer_columns.get(id(source_node),()),
                             self._table_reference_columns.get(id(source_node),())):
                if len(declared)>len(names):return None
                if declared:names=list(declared)+names[len(declared):]
            return names or None
        if isinstance(source, exp.Table):
            name = self._table_key(source)
            return list(self._kolom_tabel_urut.get(name, ())) or None
        return None

    def _infer_output_ordered(self, body, visiting=None):
        """Ordered output names, expanding stars only from approved sources."""
        visiting = set() if visiting is None else visiting
        if id(body) in visiting:
            return None
        visiting.add(id(body))
        if isinstance(body, exp.Select):
            hasil = []
            scope = self._scope_by_expression.get(id(body))
            for e in body.expressions:
                # COUNT(*) is a projection expression, not SELECT *.
                star = (isinstance(e, exp.Star)
                        or isinstance(e, exp.Column) and isinstance(e.this, exp.Star))
                if star:
                    if scope is None:
                        return None
                    qualifier = None
                    if isinstance(e, exp.Column) and e.args.get("table") is not None:
                        qualifier = _norm_identifier(e.args["table"])
                    selected = scope.sources.items()
                    if qualifier is not None:
                        if qualifier not in scope.sources:
                            return None
                        selected = [(qualifier, scope.sources[qualifier])]
                    for alias, source in selected:
                        node_source = scope.selected_sources.get(alias)
                        source_node = node_source[0] if node_source else None
                        names = self._source_output(source_node, source, visiting)
                        if names is None:
                            return None
                        hasil.extend(names)
                    continue
                if not e.output_name:
                    return None
                hasil.append(e.output_name)
            return hasil
        if isinstance(body, exp.Union):
            return self._infer_output_ordered(body.this, visiting)
        if isinstance(body,exp.Values) and body.expressions:
            return [f'column{i+1}' for i in range(len(body.expressions[0].expressions))]
        return None

    def _kolom_sumber(self, sumber) -> tuple:
        """(kolom_pasti, kolom_fallback) dari satu sumber scope.
        Fallback dipakai bila output sumber (CTE/subquery ber-`*`) tidak bisa
        diinfer: gabungan kolom tabel basis di dalam body — resolusi pastinya
        diserahkan ke gerbang #5 (EXPLAIN) yang mengecek DB sungguhan."""
        jenis, kunci = sumber
        kosong = (set(), set())
        if jenis=='named':
            node,scope=kunci
            names=self._source_output(node,scope,set())
            return (_dua_set(names),kosong) if names is not None else (kosong,kosong)
        if jenis == 'values':
            alias = kunci.args.get('alias')
            named = [c.name for c in (alias.args.get('columns') or [])] if alias else []
            width = len(kunci.expressions[0].expressions) if kunci.expressions else 0
            return (_dua_set(named or [f'column{i+1}' for i in range(width)]), kosong)
        if jenis == "series":
            alias = kunci.args.get("alias")
            named = [c.name for c in (alias.args.get("columns") or [])] if alias else []
            return (_dua_set(named or ["generate_series", kunci.alias or "generate_series"]), kosong)
        if jenis == "tabel":
            return (self.kolom_tabel.get(kunci, kosong), kosong)
        if jenis == "cte":
            if id(kunci) not in self._cte_output:
                self._cte_output[id(kunci)] = self._infer_output(kunci)
                self._cte_fallback[id(kunci)] = self._tabel_dalam(kunci)
            pasti = self._cte_output[id(kunci)]
            if pasti is not None:
                return (pasti, kosong)
            fallback = set()
            for t in self._cte_fallback[id(kunci)]:
                gab = self.kolom_tabel.get(t)
                if gab:
                    fallback |= gab[0]
            return (kosong, _dua_set(fallback))
        # subquery di FROM/JOIN
        if id(kunci) not in self._sub_output:
            body = kunci.this
            self._sub_output[id(kunci)] = self._infer_output(body)
            self._sub_fallback[id(kunci)] = self._tabel_dalam(body)
        pasti = self._sub_output[id(kunci)]
        if pasti is not None:
            return (pasti, kosong)
        fallback = set()
        for t in self._sub_fallback[id(kunci)]:
            gab = self.kolom_tabel.get(t)
            if gab:
                fallback |= gab[0]
        return (kosong, _dua_set(fallback))

    def expand_physical_stars(self) -> str | None:
        """Expand physical-table stars using only columns in the effective schema.

        Wildcards are useful for derived CTEs. At physical tables they would
        otherwise bypass column-level role filtering, because PostgreSQL
        expands them using the full live table rather than schema_config_json.
        """
        for select_node in self.tree.find_all(exp.Select):
            frm = select_node.args.get("from_")
            nodes = ([frm.this] if frm is not None and frm.this is not None else [])
            nodes.extend(join.this for join in select_node.args.get("joins") or [])
            source_nodes = [(node, self._sumber_dari_node(node)) for node in nodes]
            expanded = []
            changed = False
            for projection in select_node.expressions:
                is_star = (isinstance(projection, exp.Star)
                           or isinstance(projection, exp.Column)
                           and isinstance(projection.this, exp.Star))
                if not is_star:
                    expanded.append(projection)
                    continue
                qualifier = None
                if isinstance(projection, exp.Column) and projection.args.get("table"):
                    qualifier = self._alias_key(projection.args["table"])
                physical_qualifier=None
                if isinstance(projection,exp.Column) and (projection.db or projection.catalog):
                    physical_qualifier=self._resolve_qualifier(projection,qualifier)
                    if physical_qualifier is None:return 'Kualifikasi katalog/skema SELECT * tidak sesuai sumber pada scope ini'
                targets = []
                for node, source in source_nodes:
                    if source is None:
                        continue
                    alias = self._alias_key(node.args.get("alias").this) if node.args.get("alias") else None
                    if alias is None and isinstance(node, exp.Table):
                        alias = self._alias_key(node.this)
                    if (source==physical_qualifier if physical_qualifier is not None else qualifier is None or qualifier == alias):
                        targets.append((node, source, alias))
                if qualifier is not None and not targets:
                    return f"kualifikasi SELECT * '{qualifier}' tidak ditemukan"
                physical = [(node, source, alias) for node, source, alias in targets
                            if source[0] == "tabel"]
                if not physical:
                    expanded.append(projection)
                    continue
                changed = True
                # For an unqualified star spanning derived/virtual sources,
                # keep those sources qualified while expanding physical ones.
                for node, source, alias in targets:
                    if source[0] == "tabel":
                        columns = self._kolom_tabel_urut.get(source[1], ())
                        if not columns:
                            return (f"SELECT * pada tabel '{source[1]}' tidak dapat "
                                    "dibatasi ke kolom skema efektif")
                        for name in columns:
                            expanded.append(exp.Column(
                                this=exp.to_identifier(name, quoted=True),
                                table=exp.to_identifier(alias, quoted=True),
                            ))
                    elif qualifier is None and alias:
                        expanded.append(exp.Column(
                            this=exp.Star(), table=exp.to_identifier(alias, quoted=True)))
                if not changed:
                    expanded.append(projection)
            if changed:
                select_node.set("expressions", expanded)
        return None

    def _sumber_scope(self, select_node) -> list:
        key = id(select_node)
        if key not in self._scope_sumber:
            sumber = []
            frm = select_node.args.get("from_")
            if frm is not None and frm.this is not None:
                s = self._sumber_dari_node(frm.this)
                if s:
                    sumber.append(s)
            for j in select_node.args.get("joins") or []:
                s = self._sumber_dari_node(j.this)
                if s:
                    sumber.append(s)
            self._scope_sumber[key] = sumber
        return self._scope_sumber[key]

    def _alias_scope(self, select_node) -> dict:
        """Alias -> sumber untuk satu scope (kualifikasi resolved per-scope,
        bukan global, supaya alias sama di scope berbeda tidak tertukar)."""
        key = id(select_node)
        if key not in self._scope_alias:
            hasil: dict[str, tuple] = {}
            frm = select_node.args.get("from_")
            node_sumber = []
            if frm is not None and frm.this is not None:
                node_sumber.append(frm.this)
            for j in select_node.args.get("joins") or []:
                node_sumber.append(j.this)
            for node in node_sumber:
                s = self._sumber_dari_node(node)
                if s is None:
                    continue
                alias = self._alias_key(node.args['alias'].this) if node.args.get('alias') else ''
                if alias:
                    hasil[alias] = s
                elif isinstance(node, exp.Table):
                    # tanpa alias: tabel bisa dikualifikasi pakai namanya sendiri
                    nama = ("generate_series" if s[0] == "series"
                            else self._alias_key(node.this))
                    hasil[nama] = s
            self._scope_alias[key] = hasil
        return self._scope_alias[key]

    def _select_di_atas(self, select_node):
        node = select_node.parent
        while node is not None and not isinstance(node, exp.Select):
            node = node.parent
        return node

    def _resolve_qualifier(self, col, kual: str):
        """Cari sumber untuk kualifikasi alias/tabel, per-scope + korrelasi
        ke scope luar. Berhenti di batas CTE (body CTE tidak melihat FROM
        query luarnya)."""
        scope = col.find_ancestor(exp.Select)
        if col.db or col.catalog:
            physical=exp.Table(this=col.args['table'],db=col.args.get('db'),catalog=col.args.get('catalog'))
            if self._outside_source(physical):return None
            target=self._table_key(physical)
            while scope is not None:
                lexical=self._scope_by_expression.get(id(scope))
                candidates=[]
                for node,source in (lexical.selected_sources.values() if lexical else []):
                    if (isinstance(node,exp.Table) and not isinstance(source,Scope)
                            and not node.alias and self._table_key(node)==target):
                        candidates.append(self._sumber_dari_node(node))
                if candidates:return candidates[0] if len(candidates)==1 else None
                if isinstance(scope.parent,exp.CTE):return None
                scope=self._select_di_atas(scope)
            return None
        while scope is not None:
            amap = self._alias_scope(scope)
            if kual in amap:
                return amap[kual]
            if isinstance(scope.parent, exp.CTE):
                return None
            scope = self._select_di_atas(scope)
        # fallback longgar: kualifikasi = nama tabel yang dipakai di query
        if kual in {s[1] for s in self._semua_sumber() if s[0] == "tabel"}:
            return ("tabel", kual)
        return None

    def _semua_sumber(self) -> list:
        hasil = []
        for s in self.tree_sumber:
            m = self._sumber_dari_node(s)
            if m:
                hasil.append(m)
        return hasil

    def cek_kolom(self, col) -> str | None:
        """Pesan pelanggaran bila referensi kolom tidak valid, None bila OK."""
        if isinstance(col.this, exp.Star):
            return None  # p.* — tabelnya sudah dicek di cek_tabel
        nama_kol = _norm_identifier(col.this)
        if not nama_kol:
            return None
        kual_node = col.args.get("table")
        if kual_node is not None:
            kual = self._alias_key(kual_node)
            return self._cek_qualified(col, kual, nama_kol)
        return self._cek_unqualified(col, nama_kol)

    def _cek_qualified(self, col, kual: str, nama_kol: str) -> str | None:
        sumber = self._resolve_qualifier(col, kual)
        if sumber is None:
            return f"kualifikasi '{kual}' tidak dikenal (kolom '{nama_kol}')"
        pasti, fallback = self._kolom_sumber(sumber)
        if _punya_kolom(pasti, nama_kol) or _punya_kolom(fallback, nama_kol):
            return None
        return (f"kolom '{kual}.{nama_kol}' tidak ada di objek "
                f"yang diizinkan")

    def _cek_unqualified(self, col, nama_kol: str) -> str | None:
        # (1) ORDER BY dan GROUP BY boleh merujuk alias proyeksi SELECT yang sama
        targets=(exp.Order,exp.Group,exp.Having) if self.source.db_engine in {'mysql','mariadb','clickhouse'} else (exp.Order,exp.Group)
        target_node = col.find_ancestor(*targets)
        if target_node is not None:
            pemilik = target_node.parent
            if isinstance(pemilik, exp.Select) and col.find_ancestor(exp.Select) is pemilik:
                alias_proyeksi = {
                    e.output_name.lower()
                    for e in pemilik.expressions if e.output_name
                }
                if nama_kol.lower() in alias_proyeksi:
                    return None
            elif isinstance(pemilik, exp.Union) and col.find_ancestor(exp.Select) is None:
                daun = _daun_union(pemilik)
                nama_out = self._infer_output(daun[0])
                if nama_out is not None and _punya_kolom(nama_out, nama_kol):
                    return None
        # (2) resolusi per-scope dengan deteksi ambiguitas + korrelasi
        scope = col.find_ancestor(exp.Select)
        while scope is not None:
            cocok = []
            ada_fallback = False
            for s in self._sumber_scope(scope):
                pasti, fallback = self._kolom_sumber(s)
                if _punya_kolom(pasti, nama_kol):
                    cocok.append(s)
                elif _punya_kolom(fallback, nama_kol):
                    ada_fallback = True
            if len(cocok) > 1:
                kandidat = sorted({s[1] for s in cocok})
                return (f"kolom '{nama_kol}' ambigu (muncul di: "
                        f"{', '.join(map(str, kandidat))}); kualifikasi "
                        f"dengan alias/tabel")
            if len(cocok) == 1:
                return None
            if ada_fallback:
                return None  # tak pasti — gerbang #5 (EXPLAIN) yang memutuskan
            if isinstance(scope.parent, exp.CTE):
                break  # body CTE tidak berkorelasi ke scope luar
            scope = self._select_di_atas(scope)
        return f"kolom '{nama_kol}' tidak ada di tabel yang diizinkan"

    # -- peta FK untuk gerbang 3 ----------------------------------------------
    def fk_terhubung(self, a: str, b: str) -> bool:
        """Dua tabel terhubung bila salah satunya punya FK ke yang lain."""
        return b in self.fk_tabel.get(a, set()) or a in self.fk_tabel.get(b, set())


@schema_dialect
def verify_sql(sql: str, schema_config: dict,
               kb_forbidden=None, budget: dict | None = None,
               max_rows: int = MAX_LIMIT) -> dict:
    """Verifikasi offline gerbang #1–#4 (F2.3' Verifier v2) — TANPA DB.

    Args:
        sql: teks query dari user/planner (harus satu statement SELECT).
        schema_config: bentuk `tenants.schema_config_json` (lihat
            schema_introspector.introspect_schema).
        kb_forbidden: `tabel_dilarang` dari knowledge base tenant (opsional).
        budget: override budget kompleksitas; kunci yang tidak diisi memakai
            DEFAULT_BUDGET (kedalaman_ast=32; peringatan lunak di 12,
            jumlah_join=6, jumlah_cte=4,
            jumlah_union=3).

    Returns:
        Verdict dict {ok, gate, reason, detail}:
        - ok=True  : gate=None, detail["final_sql"] SIAP DIEKSEKUSI (LIMIT
          500 dipaksa bila belum ada), detail["tabel_direferensikan"] untuk
          audit/fingerprint SQL Memory.
        - ok=False : gate = "bentuk"|"whitelist"|"profil"|"budget", reason
          siap ditampilkan/diaudit/umpan-balik self-repair.

    Catatan pemanggil (F2.4): verdict WAJIB dicatat ke audit log (ok/gate/
    reason); eksekusi tetap harus dalam gerbang #6 (transaksi READ ONLY +
    statement_timeout + user DB read-only). EXPLAIN pre-flight (gerbang #5)
    dijalankan oleh app.services.query_verifier.verify_query, bukan di sini.
    """
    if type(max_rows) is not int or not 1 <= max_rows <= MAX_EXPORT_LIMIT:
        return _verdict(False, "bentuk", f"Batas baris verifier harus 1..{MAX_EXPORT_LIMIT}")
    anggaran = {**DEFAULT_BUDGET, **(budget or {})}

    # --- Gerbang 1: parser & bentuk ------------------------------------------
    if not sql or not sql.strip():
        return _verdict(False, "bentuk", "Query kosong")
    try:
        statements = sqlglot.parse(sql, read=parser_dialect())
    except ParseError as e:
        return _verdict(False, "bentuk", f"SQL tidak bisa diparse: {e}")

    statements = [s for s in statements if s is not None]
    if not statements:
        return _verdict(False, "bentuk", "Tidak ada statement yang bisa dievaluasi")
    if len(statements) > 1:
        return _verdict(False, "bentuk", "Multi-statement tidak diizinkan",failure_code='access_denied')

    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        kind = type(tree).__name__
        return _verdict(False, "bentuk", f"Hanya SELECT yang diizinkan (ditemukan: {kind})",failure_code='access_denied' if type(tree).__name__ in _NODE_TERLARANG_DI_MANA_PUN else 'sql_parser_unsupported')

    for values in tree.find_all(exp.Values):
        rows = values.expressions
        widths = {len(row.expressions) for row in rows}
        aliases = (values.args.get('alias') or exp.TableAlias()).args.get('columns') or []
        if (not rows or len(rows) > SQL_FEATURE_PROFILE_V6['values_max_rows']
                or len(widths) != 1 or not 1 <= next(iter(widths)) <= SQL_FEATURE_PROFILE_V6['values_max_columns']
                or aliases and len(aliases) != next(iter(widths))):
            return _verdict(False, 'profil', 'VALUES memerlukan ukuran dan alias kolom konsisten, maksimal 500 baris dan 64 kolom')
        for row in rows:
            for cell in row.expressions:
                if isinstance(cell, exp.Neg):
                    cell = cell.this
                if not isinstance(cell, (exp.Literal, exp.Boolean, exp.Null)):
                    return _verdict(False, 'profil', 'VALUES hanya menerima literal skalar, bukan fungsi, subquery, atau kolom')

    for n in tree.walk():
        if type(n).__name__ in _NODE_TERLARANG_DI_MANA_PUN:
            return _verdict(False, "bentuk",
                            f"konstruksi dilarang di posisi mana pun: {type(n).__name__}",failure_code='access_denied')
    for s in tree.find_all(exp.Select):
        if s.args.get("into"):
            return _verdict(False, "bentuk", "SELECT INTO tidak diizinkan",failure_code='access_denied')
        if s.args.get("locks"):
            return _verdict(False, "bentuk",
                            "lock clause (FOR UPDATE/SHARE) tidak diizinkan",failure_code='access_denied')

    # Batas normal tetap 500; pemanggil ekspor terautentikasi dapat meminta
    # batas khusus yang dibatasi keras oleh MAX_EXPORT_LIMIT.
    for lim in tree.find_all(exp.Limit):
        e = lim.expression
        if not isinstance(e, exp.Literal) or not e.is_int:
            return _verdict(False, "bentuk", "LIMIT harus berupa angka tetap")
        if int(e.this) > max_rows:
            return _verdict(False, "bentuk",
                            f"LIMIT maksimal {max_rows} (ditemukan: {int(e.this)})",failure_code='query_row_limit_exceeded',limit=max_rows,requested_rows=int(e.this))

    # --- Gerbang 2: whitelist objek menyeluruh (tabel & kolom) ---------------
    try:
        ctx = _KonteksSkema(tree, schema_config, kb_forbidden)
    except (ValueError,RecursionError) as error:
        return _verdict(False,'profil','Resolusi scope SQL belum didukung.',exception_type=type(error).__name__)
    for tb in tree.find_all(exp.Table):
        if current_source().db_engine == 'clickhouse':
            if not isinstance(tb.this, exp.Identifier):
                return _verdict(False, 'whitelist', 'Fungsi sumber tabel ClickHouse tidak diizinkan', failure_code='access_denied')
            source_info = (schema_config.get('tables') or {}).get(tb.name, {})
            if source_info.get('access_ready') is False:
                return _verdict(False, 'whitelist', 'Dependensi objek ClickHouse belum diverifikasi', failure_code='access_denied')
        pesan = ctx.cek_tabel(tb)
        if pesan:
            nama=_norm_identifier(tb.this)
            denied=bool(ctx._outside_source(tb) or nama.lower() in ctx.dilarang or ctx._table_key(tb) not in ctx.kolom_tabel and not isinstance(ctx._table_source.get(id(tb)),Scope) and nama not in ctx.cte_body)
            return _verdict(False, "whitelist", pesan, objek=tb.sql(dialect=render_dialect()),
                            failure_code='access_denied' if denied else 'sql_parser_unsupported')
    for col in tree.find_all(exp.Column):
        pesan = ctx.cek_kolom(col)
        if pesan:
            return _verdict(False, "whitelist", pesan, objek=nama_objek(col))

    # --- Gerbang 3: profil fitur SQL versi aktif -----------------------------
    if current_source().db_engine == 'clickhouse' and any(
            node.args.get('settings') or isinstance(node, exp.Query) and node.args.get('format') for node in tree.walk()):
        return _verdict(False, 'profil', 'SETTINGS/FORMAT tidak diizinkan pada SQL AI')
    denied_function=next((n.name.lower() for n in tree.find_all(exp.Anonymous) if n.name.lower() in _DENYLIST_FUNGSI),None) or _has_dangerous_function(tree)
    if denied_function:
        return _verdict(False,'profil',f'fungsi dilarang: {denied_function}',failure_code='access_denied',objek=denied_function)
    pesan = _verifikasi_profil(tree, ctx)
    if pesan:
        return _verdict(False, "profil", pesan)

    # --- Gerbang 4: budget kompleksitas --------------------------------------
    pesan = _verifikasi_budget(tree, anggaran)
    if pesan:
        return _verdict(False, "budget", pesan)

    pesan = ctx.expand_physical_stars()
    if pesan:
        return _verdict(False, "whitelist", pesan)

    # --- LIMIT wajib pada akar (500 normal; batas ekspor terkontrol) ----------
    if tree.args.get("limit") is None:
        tree = tree.limit(max_rows)
    final_sql = tree.sql(dialect=render_dialect())

    tabel_ref = sorted({_norm_identifier(tb.this)
                        for tb in ctx.tree_sumber
                        if not isinstance(tb.this, exp.ExplodingGenerateSeries)
                        if _norm_identifier(tb.this) not in ctx.cte_body})
    logger.debug("verifier: query lolos gerbang #1-#4 (%d tabel)", len(tabel_ref))
    detail = {
        "final_sql": final_sql,
        "tabel_direferensikan": tabel_ref,
        "profil": f"SQL_FEATURE_PROFILE_V{PROFILE_VERSION}",
    }
    kedalaman = _kedalaman_ast(tree)
    if kedalaman > SOFT_DEPTH_WARNING:
        detail["warnings"] = [
            f"kedalaman AST {kedalaman} melewati ambang peringatan "
            f"{SOFT_DEPTH_WARNING}; batas keras {HARD_DEPTH_LIMIT}"
        ]
    return _verdict(True, None, "lolos semua gerbang offline", **detail)


def nama_objek(col) -> str:
    """Nama kolom yang ramah audit, mis. 'p.harga_deal' atau 'merek'."""
    kual = _norm_identifier(col.args.get("table"))
    nama = _norm_identifier(col.this)
    return f"{kual}.{nama}" if kual else nama


def _verifikasi_profil(tree, ctx: _KonteksSkema) -> str | None:
    """Gerbang 3 — profil fitur SQL aktif, default-deny. None = lolos."""
    # CTE rekursif dilarang (v2 §9: RECURSIVE tanpa batas kedalaman)
    for w in tree.find_all(exp.With):
        if w.args.get("recursive"):
            return "WITH RECURSIVE tidak diizinkan pada profil v1"

    # UNION/UNION ALL: compare expanded output arity when stars are resolvable.
    for u in tree.find_all(exp.Union):
        output = [ctx._infer_output_ordered(leaf, set()) for leaf in _daun_union(u)]
        if any(columns is None for columns in output):
            return "kolom hasil UNION ALL tidak dapat dibuktikan dari skema yang diizinkan"
        hitungan = {len(columns) for columns in output}
        if len(hitungan) > 1:
            return "kolom hasil UNION ALL harus sama jumlahnya antar cabang"

    # JOIN: wajib ON/USING, tanpa CROSS, dan terhubung lewat peta FK skema
    for j in tree.find_all(exp.Join):
        if j.kind == "CROSS":
            # A calendar × approved dimension is valid reporting SQL. Access
            # is checked on every source/column; EXPLAIN/caps/timeout bound work.
            # Multiplication of values is an answer-semantic concern, not ACL.
            continue
        if j.args.get("on") is None and j.args.get("using") is None:
            return "JOIN wajib punya kondisi ON/USING"
        # Legacy ERP relations need not have declared FK constraints. A FK map
        # does not authorize data and does not prove JOIN cardinality/meaning.

    # whitelist node: apa pun yang tidak tercantum di profil = tolak
    for n in tree.walk():
        tipe = type(n).__name__
        if isinstance(n, exp.ExplodingGenerateSeries):
            reason = _cek_series_terbatas(n)
            if reason:
                return reason
        if tipe in _STRUKTUR_WHITELIST or tipe in _FUNGSI_WHITELIST:
            continue
        if tipe in _ACTIVE_PROFILE.get('engine_functions',{}).get(current_source().db_engine,[]):
            continue
        # sqlglot 30 memberi kelas tersendiri pada beberapa fungsi yang di sqlglot 26 masih Anonymous
        # (RANK, DENSE_RANK, REPLACE). Kelas itu diperlakukan sebagai fungsi anonim bernama sama, jadi profil
        # tetap menilai nama yang sama dan aturannya (mis. RANK tanpa argumen) tetap berlaku. Fungsi bernama
        # di luar daftar anonim tetap ditolak.
        if (isinstance(n, exp.Func) and not isinstance(n, exp.Anonymous)
                and _nama_fungsi_bertipe(n) in _FUNGSI_ANONIM_WHITELIST):
            nama = _nama_fungsi_bertipe(n)
            if nama in {'rank', 'dense_rank'} and (n.expressions
                    or not isinstance(n.parent, exp.Window) or n.parent.this is not n):
                return f'{nama} harus tanpa argumen dan langsung memakai OVER (profil v{PROFILE_VERSION})'
            continue
        if isinstance(n, exp.Anonymous):
            nama = n.name.lower()
            if current_source().db_engine == 'clickhouse' and nama in {
                'toyear', 'tomonth', 'todate', 'tostartofmonth', 'formatdatetime',
            }:
                continue
            if nama in _FUNGSI_ANONIM_WHITELIST:
                if nama in {'rank','dense_rank'} and (n.expressions
                        or not isinstance(n.parent,exp.Window) or n.parent.this is not n):
                    return f'{nama} harus tanpa argumen dan langsung memakai OVER (profil v{PROFILE_VERSION})'
                continue
            if nama in _DENYLIST_FUNGSI:
                return f"fungsi dilarang (profil v{PROFILE_VERSION}): {nama}"
            return f"fungsi di luar profil (v{PROFILE_VERSION}): {nama}"
        return f"konstruksi di luar profil (v{PROFILE_VERSION}): {tipe}"
    return None


_FUNGSI_BERTIPE_SQLGLOT30 = frozenset({"Rank", "DenseRank", "Replace"})


def _nama_fungsi_bertipe(node) -> str | None:
    """Nama SQL fungsi bertipe yang dulu Anonymous; None untuk kelas lain (tetap dinilai lewat nama kelas)."""
    if type(node).__name__ not in _FUNGSI_BERTIPE_SQLGLOT30:
        return None
    return node.sql_name().lower()


def _sumber_maksimal_satu_baris(node, ctx) -> bool:
    if isinstance(node, exp.Subquery):
        body = node.this
    elif isinstance(node, exp.Table):
        name = _norm_identifier(node.this)
        definitions = [cte for cte in ctx.tree.find_all(exp.CTE)
                       if _nama_cte(cte) == name]
        if len(definitions) != 1:
            return False
        body = definitions[0].this
    else:
        return False
    if not isinstance(body, exp.Select):
        return False
    limit = body.args.get("limit")
    if limit and isinstance(limit.expression, exp.Literal) and str(limit.expression.this) in {"0", "1"}:
        return True
    if body.args.get("group") or body.args.get("having"):
        return False
    if any(p.find(exp.Window) or p.find(exp.ExplodingGenerateSeries) for p in body.expressions):
        return False
    return any(a.find_ancestor(exp.Select) is body
               for p in body.expressions for a in p.find_all(exp.AggFunc))


def _sisi_join(j):
    """(node_kiri, node_kanan) untuk satu Join — kiri = sumber tepat sebelum
    join ini dalam scope yang sama."""
    sel = j.find_ancestor(exp.Select)
    joins = sel.args.get("joins") or []
    idx = next((i for i, jj in enumerate(joins) if jj is j), None)
    if idx is None or sel.args.get("from_") is None:
        return None, j.this
    kiri = sel.args["from_"].this if idx == 0 else joins[idx - 1].this
    return kiri, j.this


def _basis_tabel(node, ctx: _KonteksSkema) -> str | None:
    """Nama tabel basis dari sisi join; None bila CTE/subquery (tidak bisa
    dicek FK — biayanya ditangani gerbang #4/#5)."""
    if isinstance(node, exp.Table):
        nama = _norm_identifier(node.this)
        if nama in ctx.cte_body or nama not in ctx.kolom_tabel:
            return None
        return nama
    return None


def _cek_join_fk(j, ctx: _KonteksSkema) -> str | None:
    kiri, kanan = _sisi_join(j)
    a = _basis_tabel(kiri, ctx)
    b = _basis_tabel(kanan, ctx)
    if a is None or b is None:
        return None
    if a == b:  # self-join diizinkan
        return None
    if not ctx.fk_tabel:
        # Profil v2 FK-BILA-ADA: skema tanpa constraint FK fisik (ERP legacy)
        # membuat cek konektivitas tak bersinyal — menolak semua JOIN hanya
        # merusak availability tanpa nilai keamanan. Perlindungan tersisa:
        # ON/USING wajib + CROSS dilarang (dicek terpisah) + budget + EXPLAIN.
        return None
    if not ctx.fk_terhubung(a, b):
        return (f"JOIN antara '{a}' dan '{b}' tidak terhubung foreign key "
                f"(JOIN wajib lewat peta FK skema)")
    return None


def _verifikasi_budget(tree, anggaran: dict) -> str | None:
    """Gerbang 4 — budget kompleksitas (nalar-DoS). None = lolos."""
    kedalaman = _kedalaman_ast(tree)
    batas_kedalaman = min(anggaran["kedalaman_ast"], HARD_DEPTH_LIMIT)
    if kedalaman > batas_kedalaman:
        return (f"kedalaman AST {kedalaman} melebihi budget "
                f"{batas_kedalaman}")
    jumlah_join = len(list(tree.find_all(exp.Join)))
    if jumlah_join > anggaran["jumlah_join"]:
        return (f"jumlah join {jumlah_join} melebihi budget "
                f"{anggaran['jumlah_join']}")
    jumlah_cte = sum(len(w.expressions) for w in tree.find_all(exp.With))
    if jumlah_cte > anggaran["jumlah_cte"]:
        # Bound named CTE plans by count and dependency depth. Versioned profile
        # limits permit the audited shallow ranking/OTHER DAG while rejecting
        # deeper linear chains; strict caller budgets still take precedence.
        ctes = list(tree.find_all(exp.CTE))
        names = [cte.alias_or_name.lower() for cte in ctes]
        graph = {cte.alias_or_name.lower(): {
            tb.name.lower() for tb in cte.this.find_all(exp.Table) if tb.name.lower() in names
        } for cte in ctes}
        dependents = {name: sum(name in refs for refs in graph.values()) for name in names}
        def depth(name, path):
            if name in path:
                return jumlah_cte + 1
            return 1 + max((depth(dep, path | {name}) for dep in graph[name]), default=0)
        max_depth = max((depth(name, set()) for name in names), default=0)
        has_fork_and_merge = (any(count > 1 for count in dependents.values())
                              and any(len(refs) > 1 for refs in graph.values()))
        bounded_plan = (
            anggaran["jumlah_cte"] == DEFAULT_BUDGET["jumlah_cte"]
            and jumlah_cte <= SQL_FEATURE_PROFILE_V8["max_independent_ctes"]
            and len(names) == len(set(names))
            and (
                max_depth <= anggaran["jumlah_cte"]
                or has_fork_and_merge
                and max_depth <= SQL_FEATURE_PROFILE_V8["max_cte_dependency_depth"]
            )
        )
        if not bounded_plan:
            return (f"jumlah CTE {jumlah_cte} melebihi budget "
                    f"{anggaran['jumlah_cte']}")
    jumlah_union = len(list(tree.find_all(exp.Union)))
    if jumlah_union > anggaran["jumlah_union"]:
        return (f"jumlah UNION {jumlah_union} melebihi budget "
                f"{anggaran['jumlah_union']}")
    return None
