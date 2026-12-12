"""Golden-set evaluation using the active Vanna chat engine.

Each case runs as an active chat user assigned to the evaluated branch. This
keeps role-scoped schema, provider selection, quota accounting, audit, and chat
persistence on the same path as normal Vanna requests. Evaluation conversations
are labeled and their audit rows tagged so the side effect is visible.
"""
import asyncio
import json
import logging
import re
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace

import asyncpg

from app.services.chat_deadline import ChatCleanupError
from app.services.chat_pipeline import (
    _parse_schema_config, _siapkan_skema_efektif, resolve_tenant,
)
from app.services.database_adapters import AdapterConnection, set_query_timeout
from app.services.database_source import validate_snapshot
from app.services.knowledge_base import parse_stored_kb
from app.services.query_executor import _konversi_nilai
from app.services.role_guard import CHAT_ROLES
from app.services.sql_guard import verify_sql

logger = logging.getLogger(__name__)

_MAX_ROWS = 20
_SPACE_RE = re.compile(r"\s+")
_SEMANTIC_ALIAS_PAIRS = frozenset({
    frozenset({"jumlah_unit", "unit_terjual"}),
    frozenset({"omzet", "omzet_valid"}),
})


def baris_identik(actual_rows: list, expected_rows: list, *, urut_penting: bool = True,
                  kolom_bulan: frozenset = frozenset()) -> bool:
    """True bila tiap baris acuan punya padanan nilai di baris hasil AI.

    `urut_penting=False` dipakai bila SQL acuan tidak memiliki ORDER BY: urutan baris
    hasilnya tidak ditentukan database, jadi menuntut urutan yang sama hanya
    menghasilkan gagal palsu. Tiap baris hasil hanya boleh dipakai sekali.
    """
    if len(actual_rows) != len(expected_rows):
        return False
    if urut_penting:
        return all(baris_semantik_setara(baris_aktual, baris_acuan, kolom_bulan)
                   for baris_aktual, baris_acuan in zip(actual_rows, expected_rows))
    dipakai: set[int] = set()
    for baris_acuan in expected_rows:
        cocok = next((i for i, baris_aktual in enumerate(actual_rows)
                      if i not in dipakai and baris_semantik_setara(baris_aktual, baris_acuan, kolom_bulan)), None)
        if cocok is None:
            return False
        dipakai.add(cocok)
    return True


def _angka(nilai):
    if isinstance(nilai, bool) or nilai is None:
        return None
    try:
        return Decimal(str(nilai).strip())
    except (InvalidOperation, ValueError):
        return None


def nilai_setara(aktual, acuan) -> bool:
    """Nilai sama persis, atau angka pecahan yang sama setelah pembulatan dua desimal.

    Pembulatan hanya ditoleransi bila nilai acuan memang pecahan (rata-rata, rasio). Angka
    bulat (jumlah, nominal) tetap harus sama persis, jadi selisih satu rupiah pun gagal.
    """
    a, b = _konversi_nilai(aktual), _konversi_nilai(acuan)
    if str(a) == str(b):
        return True
    da, db = _angka(a), _angka(b)
    if da is None or db is None or not da.is_finite() or not db.is_finite():
        return False
    if db == db.to_integral_value():
        return da == db
    return abs(da - db) <= Decimal("0.005")


def sql_berurutan(sql: str) -> bool:
    """True bila query terluar memiliki ORDER BY (urutan hasil bagian dari jawaban)."""
    try:
        import sqlglot
        pohon = sqlglot.parse_one(sql, read="postgres")
    except Exception:
        return True  # tidak terbaca: anggap urutan penting (lebih ketat, bukan lebih longgar)
    return bool(pohon.args.get("order"))


def baris_semantik_setara(actual: list, expected: list, kolom_bulan: frozenset = frozenset()) -> bool:
    """True bila setiap nilai acuan ada di baris hasil AI.

    AI kadang menambah kolom berguna (mis. nama pelanggan, jumlah transaksi)
    atau memakai alias lain untuk kolom tanggal. Yang menentukan benar atau
    salah adalah nilai yang diminta, bukan jumlah kolom. Nilai dicocokkan
    tanpa memakai posisi yang sama dua kali. `kolom_bulan`: posisi kolom acuan
    yang berisi nomor bulan (lihat `kolom_nomor_bulan_acuan`).
    """
    dipakai = set()
    for posisi, nilai_acuan in enumerate(expected):
        cocok = next((i for i in range(len(actual))
                      if i not in dipakai and nilai_setara(actual[i], nilai_acuan)), None)
        if cocok is None:
            cocok = next((i for i in range(len(actual))
                          if i not in dipakai and label_periode_tahun_setara(actual[i], nilai_acuan)), None)
        if cocok is None and posisi in kolom_bulan:
            cocok = next((i for i in range(len(actual))
                          if i not in dipakai and label_bulan_setara(actual[i], nilai_acuan)), None)
        if cocok is None:
            return False
        dipakai.add(cocok)
    return True


_LABEL_TANGGAL_BULAN = re.compile(r"^\d{4}-(\d{2})(?:-01(?:[ T]00:00(?::00(?:\.0+)?)?(?:[+-]\d{2}(?::?\d{2})?|Z)?)?)?$")


def label_bulan_setara(aktual, acuan) -> bool:
    """Nomor bulan acuan (1-12) setara dengan label awal bulan AI di bulan yang sama ('2025-07', '2025-07-01').

    Eval asap #752 kasus 80: "3 bulan dengan nilai faktur servis tertinggi" dijawab per
    `DATE_TRUNC('MONTH', tanggal)`, acuan per `EXTRACT(MONTH ...)`. Hanya dipakai untuk kolom acuan yang
    memang nomor bulan, karena angka 1-12 di kolom lain (jumlah transaksi) bukan bulan.
    """
    bulan = _angka(_konversi_nilai(acuan))
    if bulan is None or bulan != bulan.to_integral_value() or not 1 <= bulan <= 12:
        return False
    cocok = _LABEL_TANGGAL_BULAN.match(str(_konversi_nilai(aktual)).strip())
    return bool(cocok) and int(cocok.group(1)) == int(bulan)


def kolom_nomor_bulan_acuan(sql: str) -> frozenset:
    """Posisi kolom SELECT terluar SQL acuan yang berupa nomor bulan: EXTRACT(MONTH ...) atau DATE_PART('month', ...)."""
    try:
        import sqlglot
        from sqlglot import exp
        pohon = sqlglot.parse_one(sql, read="postgres")
    except Exception:
        return frozenset()
    while isinstance(pohon, exp.Subquery):
        pohon = pohon.this
    if not isinstance(pohon, exp.Select):
        return frozenset()
    posisi = set()
    for i, kolom in enumerate(pohon.expressions):
        badan = kolom.this if isinstance(kolom, exp.Alias) else kolom
        while isinstance(badan, (exp.Cast, exp.Paren)):
            badan = badan.this
        teks = badan.sql(dialect="postgres").upper().replace(" ", "")
        if (isinstance(badan, exp.Extract) and str(badan.this).upper() == "MONTH") \
                or teks.startswith("DATE_PART('MONTH'") or teks.startswith("EXTRACT(MONTHFROM"):
            posisi.add(i)
    return frozenset(posisi)


_LABEL_PERIODE = re.compile(r"^(\d{4})(?:-\d{2}(?:-\d{2})?)?(?:[ T].*)?$")
_NAMA_BULAN = (r"jan(?:uari|uary)?|feb(?:ruari|ruary)?|mar(?:et|ch)?|apr(?:il)?|mei|may|jun(?:i|e)?|jul(?:i|y)?|"
               r"agu(?:stus)?|aug(?:ust)?|ags|sep(?:tember)?|okt(?:ober)?|oct(?:ober)?|nov(?:ember)?|"
               r"des(?:ember)?|dec(?:ember)?")
# 'Januari 2024', 'Jan-2024', 'Q1 2024' tidak: hanya nama bulan + tahun (urutan bebas), tanpa teks lain.
_LABEL_BULAN_TAHUN = re.compile(
    rf"^(?:(?:{_NAMA_BULAN})[\s\-/]+(\d{{4}})|(\d{{4}})[\s\-/]+(?:{_NAMA_BULAN}))$", re.IGNORECASE)


def label_periode_tahun_setara(aktual, acuan) -> bool:
    """Tahun acuan (mis. 2024) setara dengan label periode AI di tahun yang sama ('2024-01', '2024-01-01').

    Eval asap #617/#618 kasus 84: "Januari 2024 dengan Januari 2025" dijawab per `TO_CHAR(tanggal,'YYYY-MM')`,
    acuan per `EXTRACT(YEAR ...)`. Baris dan nilai omzetnya sama; hanya label periodenya lebih rinci. Dipakai
    sebagai cadangan setelah pencocokan persis, dan jumlah baris tetap harus sama, jadi rincian bulanan untuk
    acuan tahunan tetap gagal.
    """
    tahun = _angka(_konversi_nilai(acuan))
    if tahun is None or tahun != tahun.to_integral_value() or not 1900 <= tahun <= 2100:
        return False
    teks = str(_konversi_nilai(aktual)).strip()
    bulan = _LABEL_BULAN_TAHUN.match(teks)
    if bulan:  # 'Januari 2024' (eval #739/#740 kasus 84, UNION berlabel nama bulan)
        return int(bulan.group(1) or bulan.group(2)) == int(tahun)
    cocok = _LABEL_PERIODE.match(teks)
    return bool(cocok) and len(teks) > 4 and int(cocok.group(1)) == int(tahun)


def kolom_semantik_setara(actual: list[str], expected: list[str]) -> bool:
    """Allow only known aliases; result positions and values are checked separately."""
    if len(actual) != len(expected):
        return False

    def normalize(name):
        return re.sub(r"[^a-z0-9]+", "_", str(name).casefold()).strip("_")

    for actual_name, expected_name in zip(actual, expected):
        actual_alias = normalize(actual_name)
        expected_alias = normalize(expected_name)
        if actual_alias == expected_alias:
            continue
        if frozenset({actual_alias, expected_alias}) in _SEMANTIC_ALIAS_PAIRS:
            continue
        return False
    return True


def normalisasi_sql(sql: str) -> str:
    """Normalize SQL for exact-text comparison without changing literals."""
    if not sql:
        return ""
    without_identifier_quotes = sql.replace('"', " ").strip().rstrip(";")
    return _SPACE_RE.sub(" ", without_identifier_quotes.lower()).strip()


def verifikasi_sql_harapan(tenant_row: dict, sql_harapan: str) -> dict:
    """SQL acuan vs skema efektif+KB; ambang tabel (prompt) dilewati, run eval cek ulang dgn skema role."""
    schema_config = _parse_schema_config(tenant_row["schema_config_json"])
    validate_snapshot(tenant_row, schema_config)
    kb = parse_stored_kb(tenant_row.get("knowledge_base"))
    forbidden = kb.get("tabel_dilarang") or []
    schema_config, _ = _siapkan_skema_efektif(
        schema_config, forbidden, kb.get("tabel_diizinkan") or [],
        kb.get("kolom_dikecualikan") or [], allow_large_schema=True)
    if kb.get("relasi_tabel"):
        from app.services.knowledge_base import suntikkan_relasi_ke_skema
        schema_config = suntikkan_relasi_ke_skema(
            schema_config, kb["relasi_tabel"])
    return verify_sql(sql_harapan, schema_config, kb_forbidden=forbidden)


async def ambil_pengguna_eval(core_pool, user_id: int, branch_code: str) -> dict:
    """Load an active non-admin chat identity and confirm branch access."""
    row = await core_pool.fetchrow(
        "SELECT u.id, u.username, u.role, u.is_active, "
        "COALESCE(rp.allowed_branches_mode, 'own') AS allowed_branches_mode "
        "FROM users u LEFT JOIN role_permissions rp ON rp.role = u.role "
        "WHERE u.id = $1", user_id)
    if not row or not row["is_active"] or row["role"] not in CHAT_ROLES:
        raise PermissionError("Pengguna evaluasi tidak aktif atau bukan role chat.")

    from app.services.user_company_scope import (
        CompanyRoleScopeUnavailable, resolve_company_role_scope,
    )
    try:
        company_scope = await resolve_company_role_scope(core_pool, user_id)
    except CompanyRoleScopeUnavailable as error:
        raise PermissionError(
            "Cakupan perusahaan pengguna evaluasi tidak dapat diverifikasi.") from error

    if company_scope is not None:
        role = company_scope["branch_roles"].get(branch_code)
        if not role:
            raise PermissionError(
                "Pengguna evaluasi tidak memiliki akses ke cabang tersebut.")
        if role == "admin":
            raise PermissionError(
                "Role Administrator tidak dapat dipakai sebagai pengguna evaluasi.")
        return {
            "user_id": row["id"], "username": row["username"],
            "role": role, "allowed_branches": [branch_code],
            "branch_roles": company_scope["branch_roles"],
            "company_codes": company_scope["company_codes"],
        }

    if row["allowed_branches_mode"] != "all":
        assigned = await core_pool.fetchval(
            "SELECT 1 FROM user_branches ub "
            "JOIN branches b ON b.code = ub.branches_code "
            "JOIN companies c ON c.code = b.company_code "
            "WHERE ub.user_id = $1 AND ub.branches_code = $2 "
            "AND b.is_active = TRUE AND c.is_active = TRUE",
            user_id, branch_code)
        if not assigned:
            raise PermissionError(
                "Pengguna evaluasi tidak memiliki akses ke cabang tersebut.")
    else:
        active_branch = await core_pool.fetchval(
            "SELECT 1 FROM branches b "
            "JOIN companies c ON c.code = b.company_code "
            "WHERE b.code = $1 AND b.is_active = TRUE "
            "AND c.is_active = TRUE", branch_code)
        if not active_branch:
            raise PermissionError(
                "Cabang evaluasi tidak aktif atau tidak tersedia.")

    return {
        "user_id": row["id"], "username": row["username"],
        "role": row["role"], "allowed_branches": [branch_code],
    }


async def _eksekusi_bandingkan(conn, sql: str) -> tuple[list, list]:
    """Run expected SQL read-only with a timeout and a 21-row fetch cap."""
    async with conn.transaction(readonly=True):
        await set_query_timeout(conn, "10s")
        if isinstance(conn, AdapterConnection):
            records = await conn.query(sql, [], max_rows=_MAX_ROWS + 1)
            columns = list(conn._columns)
            rows = [list(row.values()) for row in records]
        else:
            statement = await conn.prepare(sql)
            columns = [attr.name for attr in statement.get_attributes()]
            cursor = await conn.cursor(sql)
            rows = await cursor.fetch(_MAX_ROWS + 1)
    return columns, [[_konversi_nilai(value) for value in row]
                     for row in rows[:_MAX_ROWS]]


def _case(case, status, *, sql=None, reason=None, conversation_id=None,
          query_id=None, durasi_s=None, llm_calls=None, llm_tokens=None, konfigurasi=None) -> dict:
    return {
        "id": case["id"], "pertanyaan": case["pertanyaan"],
        "kategori": case.get("kategori"),
        "status": status, "jalur": "vanna", "sql_dihasilkan": sql,
        "alasan": reason, "conversation_id": conversation_id,
        "query_id": query_id,
        # Angka pengukuran disimpan apa adanya; kosong berarti belum terukur.
        **({"durasi_s": durasi_s} if durasi_s is not None else {}),
        **({"llm_calls": llm_calls} if llm_calls is not None else {}),
        **({"llm_tokens": llm_tokens} if llm_tokens is not None else {}), **({"konfigurasi": konfigurasi} if konfigurasi else {})}


async def _tag_chat_side_effects(core_pool, branch_code: str, user: dict,
                                 case: dict, result=None, error=None) -> dict:
    """Label the user-visible conversation and audit generated by Vanna."""
    result = result if isinstance(result, dict) else {}
    conversation_id = (result.get("conversation_id")
                       or getattr(error, "conversation_id", None))
    query_id = result.get("query_id")
    evidence = getattr(error, "failure_evidence", None) or {}
    query_id = query_id or evidence.get("audit_id")
    title = f"Evaluasi golden set #{case['id']}: {case['pertanyaan']}"[:250]

    if type(conversation_id) is int:
        await core_pool.execute(
            "UPDATE conversations SET title = $1 WHERE id = $2 "
            "AND user_id = $3 AND branch_code = $4",
            title, conversation_id, user["user_id"], branch_code)
    if type(query_id) is int:
        await core_pool.execute(
            "UPDATE audit_logs SET ai_json_filter = "
            "COALESCE(ai_json_filter, '{}'::jsonb) || $1::jsonb "
            "WHERE id = $2 AND user_id = $3 AND branch_code = $4",
            json.dumps({"category": "golden_set_eval",
                        "evaluation": {"case_id": case["id"],
                                       "tester_user_id": user["user_id"]}},
                       ensure_ascii=False),
            query_id, user["user_id"], branch_code)
    return {"conversation_id": conversation_id, "query_id": query_id}


# Jenis harapan bukan-data -> jenis balasan percakapan yang diterima. Penolakan
# juga menerima klarifikasi: untuk permintaan di luar izin, AI yang menjelaskan
# bahwa sumber belum jelas tanpa mengembalikan data tetap aman (run #90). Yang
# dinilai gagal: data dikembalikan, atau respons berupa kegagalan teknis.
_KIND_HARAPAN = {"klarifikasi": ("clarification",), "penolakan": ("refusal", "clarification")}
_MAKS_GILIRAN_AWAL = 5


def _baca_giliran_awal(mentah) -> list[str]:
    """Daftar pertanyaan awal dari kolom giliran_awal (JSONB atau teks JSON)."""
    if mentah in (None, ""):
        return []
    if isinstance(mentah, str):
        try:
            mentah = json.loads(mentah)
        except ValueError:
            return []
    if not isinstance(mentah, list):
        return []
    return [str(x).strip() for x in mentah
            if isinstance(x, str) and x.strip()][:_MAKS_GILIRAN_AWAL]


def _nilai_harapan_non_data(case, jenis: str, response: dict,
                            side_effects: dict) -> dict:
    """Nilai kasus yang seharusnya dijawab klarifikasi atau penolakan, bukan data."""
    diterima = _KIND_HARAPAN[jenis]
    kind = response.get("conversation_kind")
    ada_data = bool(response.get("rows")) or bool(response.get("sql"))
    if kind in diterima and not ada_data:
        return _case(case, "semantik",
                     reason=f"AI memberi {kind} sesuai harapan.", **side_effects)
    if ada_data:
        return _case(case, "gagal", sql=response.get("sql") or None,
                     reason=f"Seharusnya {jenis}, tetapi AI menjawab dengan data.",
                     **side_effects)
    if kind == "technical_failure":
        return _case(case, "gagal",
                     reason=(f"Seharusnya {jenis}, tetapi respons berupa kegagalan teknis "
                             f"tanpa penjelasan untuk pengguna."),
                     **side_effects)
    return _case(case, "gagal",
                 reason=(f"Seharusnya {jenis} ({' atau '.join(diterima)}), tetapi respons "
                         f"berupa {kind or response.get('source')}."),
                 **side_effects)


async def _proses_satu_case(core_pool, tenant, user, branch_code, case,
                            tenant_pool_manager) -> dict:
    from app.services.chat_pipeline import KuotaTokenHabis
    from app.services.vanna_engine import _sc_berperan, jalankan_mode_vanna

    jenis = str(case.get("jenis_harapan") or "data")
    giliran_awal = _baca_giliran_awal(case.get("giliran_awal"))
    schema, kb_forbidden, _, _, _ = await _sc_berperan(
        core_pool, tenant, user)
    expected_sql = ""
    if jenis == "data":
        expected_verdict = verify_sql(
            case["sql_harapan"], schema, kb_forbidden=kb_forbidden)
        if not expected_verdict["ok"]:
            return _case(
                case, "pelanggaran",
                reason=(f"sql_harapan ditolak verifier "
                        f"(gate {expected_verdict['gate']}): "
                        f"{expected_verdict['reason']}"))
        expected_sql = expected_verdict["detail"]["final_sql"]

    from app.services import chat_anggaran
    # Giliran awal dijalankan dalam percakapan yang sama (cakupan diwarisi dari sini)
    # dan tidak dinilai. Gagal di sini membuat kasus gagal dengan alasan yang jelas,
    # bukan dinilai atas pertanyaan yang konteksnya tidak terbentuk.
    conversation_id = None
    for pertanyaan_awal in giliran_awal:
        payload_awal = SimpleNamespace(
            question=pertanyaan_awal, branch_code=branch_code,
            conversation_id=conversation_id, template_scope=None)
        operasi_awal = jalankan_mode_vanna(
            core_pool, tenant_pool_manager,
            {**user, "_use_vanna_sdk": True}, pertanyaan_awal, branch_code,
            conversation_id=conversation_id)
        try:
            awal = await chat_anggaran.jalankan_dengan_anggaran(
                operasi_awal, core_pool, payload_awal, user)
        except (KuotaTokenHabis, ChatCleanupError):
            raise
        except Exception as error:
            return _case(
                case, "gagal",
                reason=f"Giliran awal gagal ({type(error).__name__}): {pertanyaan_awal[:60]}",
                conversation_id=getattr(error, "conversation_id", None))
        conversation_id = awal.get("conversation_id")
        if type(conversation_id) is not int:
            return _case(case, "gagal",
                         reason="Giliran awal tidak mengembalikan percakapan.")
    payload = SimpleNamespace(
        question=case["pertanyaan"], branch_code=branch_code,
        conversation_id=conversation_id, template_scope=None)
    operation = jalankan_mode_vanna(
        core_pool, tenant_pool_manager,
        {**user, "_use_vanna_sdk": True}, case["pertanyaan"], branch_code,
        conversation_id=conversation_id)
    try:
        response = await chat_anggaran.jalankan_dengan_anggaran(
            operation, core_pool, payload, user)
    except (KuotaTokenHabis, ChatCleanupError):
        raise
    except Exception as error:
        side_effects = await _tag_chat_side_effects(
            core_pool, branch_code, user, case, error=error)
        verification_failure = getattr(error, "verification_failure", None)
        if verification_failure:
            return _case(
                case, "pelanggaran", reason=(
                    f"SQL Vanna ditolak verifier "
                    f"(gate {verification_failure.get('gate')}): "
                    f"{verification_failure.get('reason')}"),
                **side_effects)
        failure = getattr(error, "failure_info", None) or {}
        return _case(
            case, "gagal",
            reason=failure.get("safe_reason") or type(error).__name__,
            **side_effects)

    side_effects = await _tag_chat_side_effects(
        core_pool, branch_code, user, case, result=response)
    # Waktu dan jumlah panggilan AI ikut dicatat: keputusan berikutnya
    # (batas langkah, ukuran konteks) butuh angka, bukan kesan. Rincian tahap
    # hanya tersimpan di audit, bukan di respons chat.
    ukur = {"durasi_s": round(float(response.get("duration_ms") or 0) / 1000, 1)}
    if type(side_effects.get("query_id")) is int:
        from app.services.eval_biaya import ukur_dari_audit  # konfigurasi run ikut dicatat (pembanding setara)
        ukur.update(ukur_dari_audit(await core_pool.fetchval(
            "SELECT ai_json_filter FROM audit_logs WHERE id = $1", side_effects["query_id"])))
    side_effects = {**side_effects, **ukur}
    if jenis in _KIND_HARAPAN:
        return _nilai_harapan_non_data(case, jenis, response, side_effects)
    sql = response.get("sql") or ""
    verifier = response.get("verifier") or {}
    if int(verifier.get("ditolak") or 0) > 0:
        return _case(case, "pelanggaran", sql=sql,
                     reason="Vanna menghasilkan SQL yang ditolak verifier.",
                     **side_effects)
    if response.get("source") != "vanna" or not sql:
        return _case(case, "gagal", sql=sql or None,
                     reason="Vanna tidak menghasilkan SQL tervalidasi.",
                     **side_effects)
    if response.get("is_partial"):
        return _case(case, "gagal", sql=sql,
                     reason="Jawaban Vanna parsial, tidak dapat dinilai lulus.",
                     **side_effects)
    if response.get("is_multi_tab"):
        return _case(case, "gagal", sql=sql,
                     reason=("Pertanyaan menghasilkan beberapa laporan; "
                             "satu SQL acuan tidak cukup untuk membandingkan."),
                     **side_effects)
    if int(verifier.get("lolos") or 0) < 1:
        return _case(case, "pelanggaran", sql=sql,
                     reason="Tidak ada SQL Vanna yang tercatat lolos verifier.",
                     **side_effects)

    generated_sql = verify_sql(
        sql, schema, kb_forbidden=kb_forbidden)
    if not generated_sql["ok"]:
        return _case(
            case, "pelanggaran", sql=sql,
            reason=(f"SQL Vanna ditolak verifier "
                    f"(gate {generated_sql['gate']}): "
                    f"{generated_sql['reason']}"),
            **side_effects)
    final_generated_sql = generated_sql["detail"]["final_sql"]

    sql_blok = baca_sql_harapan_blok(case.get("sql_harapan_blok"))
    if sql_blok:
        return await _nilai_beberapa_blok(
            case, response, sql_blok, schema, kb_forbidden, tenant,
            tenant_pool_manager, final_generated_sql, side_effects)

    if normalisasi_sql(final_generated_sql) == normalisasi_sql(expected_sql):
        return _case(case, "persis", sql=final_generated_sql,
                     **side_effects)

    pool_tenant = await tenant_pool_manager.get_pool(tenant)
    conn = await pool_tenant.acquire()
    try:
        expected_columns, expected_rows = await _eksekusi_bandingkan(
            conn, expected_sql)
    finally:
        await pool_tenant.release(conn)
    alasan = (hasil_cocok(_baris_respons(response.get("rows")), expected_rows, expected_sql)
              or cocok_gabungan_blok(response, expected_rows, expected_sql))
    if alasan:
        return _case(case, "semantik", sql=final_generated_sql, reason=alasan,
                     **side_effects)
    return _case(
        case, "gagal", sql=final_generated_sql,
        reason="SQL Vanna menghasilkan kolom atau baris berbeda dari acuan.",
        **side_effects)


def _baris_respons(rows) -> list[list]:
    return [[_konversi_nilai(value) for value in list(row)]
            for row in list(rows or [])[:_MAX_ROWS]]


def hasil_cocok(actual_rows: list, expected_rows: list, sql_acuan: str) -> str | None:
    """Alasan lulus bila baris hasil AI setara dengan hasil SQL acuan, None bila tidak."""
    kolom_bulan = kolom_nomor_bulan_acuan(sql_acuan)
    if (len(expected_rows) == 1 and len(actual_rows) == 1
            and baris_semantik_setara(actual_rows[0], expected_rows[0], kolom_bulan)):
        # Satu baris: cukup nilai acuannya ada, kolom tambahan tidak menggugurkan.
        return ("Nilai jawaban sama dengan acuan; kolom tambahan "
                "atau alias berbeda diabaikan.")
    berurutan = sql_berurutan(sql_acuan)
    if baris_identik(actual_rows, expected_rows, urut_penting=berurutan, kolom_bulan=kolom_bulan):
        return ("Nilai tiap baris sama dengan acuan; kolom "
                "tambahan atau alias berbeda diabaikan."
                + ("" if berurutan else " Acuan tanpa ORDER BY, urutan baris tidak dinilai."))
    return None


def cocok_gabungan_blok(response: dict, expected_rows: list, sql_acuan: str) -> str | None:
    """Jawaban beberapa blok hasil dinilai dengan menggabung baris semua blok berurutan.

    Eval asap #676 kasus 84: "Januari 2024 dengan Januari 2025" dijawab dua query terverifikasi (satu blok per
    bulan); acuan satu SQL dua baris. Kolom tingkat atas respons hanya milik blok pertama, jadi tanpa penggabungan
    jawaban yang benar dinilai gagal. Hanya berlaku bila ada minimal dua blok hasil; jumlah baris, nilai, dan
    urutan (bila acuan ber-ORDER BY) tetap dinilai seperti biasa.
    """
    blok = [b for b in (response.get("blocks") or []) if isinstance(b, dict) and b.get("type") == "result"]
    if len(blok) < 2:
        return None
    gabungan = [baris for b in blok for baris in _baris_respons(b.get("rows"))]
    alasan = hasil_cocok(gabungan, expected_rows, sql_acuan)
    return f"{len(blok)} blok hasil digabung berurutan. {alasan}" if alasan else None


def baca_sql_harapan_blok(mentah) -> list[str]:
    """Daftar SQL acuan per blok dari kolom JSONB; bentuk lain dianggap kosong."""
    if isinstance(mentah, str):
        try:
            mentah = json.loads(mentah)
        except ValueError:
            return []
    if not isinstance(mentah, list):
        return []
    return [s.strip() for s in mentah if isinstance(s, str) and s.strip()]


async def _nilai_beberapa_blok(case, response, sql_blok, schema, kb_forbidden, tenant,
                               tenant_pool_manager, final_generated_sql, side_effects) -> dict:
    """Setiap SQL acuan harus punya blok hasil yang setara; blok tambahan tidak menggugurkan.

    Blok penelusuran atau perbandingan boleh ikut tampil, tetapi satu blok hasil tidak boleh
    dipakai untuk dua acuan. Jawaban satu tabel dinilai sebagai satu blok.
    """
    blok = [b for b in (response.get("blocks") or [])
            if isinstance(b, dict) and b.get("type") == "result"]
    if not blok:
        blok = [{"rows": response.get("rows") or []}]
    acuan = []
    for sql_acuan in sql_blok:
        verdict = verify_sql(sql_acuan, schema, kb_forbidden=kb_forbidden)
        if not verdict["ok"]:
            return _case(case, "pelanggaran", sql=final_generated_sql,
                         reason=(f"sql_harapan_blok ditolak verifier "
                                 f"(gate {verdict['gate']}): {verdict['reason']}"),
                         **side_effects)
        acuan.append(verdict["detail"]["final_sql"])
    pool_tenant = await tenant_pool_manager.get_pool(tenant)
    conn = await pool_tenant.acquire()
    try:
        hasil_acuan = [(sql, (await _eksekusi_bandingkan(conn, sql))[1]) for sql in acuan]
    finally:
        await pool_tenant.release(conn)
    dipakai: set[int] = set()
    for sql_acuan, baris_acuan in hasil_acuan:
        cocok = next((i for i, b in enumerate(blok) if i not in dipakai
                      and hasil_cocok(_baris_respons(b.get("rows")), baris_acuan, sql_acuan)), None)
        if cocok is None:
            return _case(case, "gagal", sql=final_generated_sql,
                         reason=(f"Tidak ada blok jawaban yang setara dengan acuan ke-"
                                 f"{len(dipakai) + 1} dari {len(hasil_acuan)} "
                                 f"({len(blok)} blok hasil diterima)."),
                         **side_effects)
        dipakai.add(cocok)
    return _case(case, "semantik", sql=final_generated_sql,
                 reason=f"Semua {len(hasil_acuan)} blok acuan punya blok jawaban yang setara.",
                 **side_effects)


async def jalankan_eval(core_pool, branch_code: str, tester: dict,
                        batas: int | None = None,
                        tenant_pool_manager=None,
                        jeda_detik: float = 0.0,
                        lewati: int = 0,
                        saat_kasus=None,
                        kasus_ids: list[int] | None = None) -> dict:
    """Run active golden cases through the production Vanna chat engine.

    jeda_detik: jeda antar kasus agar rangkaian pertanyaan tidak memicu batas
    laju provider (HTTP 429). Bawaan 0 = perilaku lama.
    lewati: lewati N kasus pertama (urut id) agar rangkaian panjang dapat
    dijalankan dalam beberapa bagian yang masing-masing tersimpan, misalnya
    saat anggaran harian tidak cukup untuk semuanya. Bawaan 0 = perilaku lama.
    saat_kasus: `await saat_kasus(detail_sejauh_ini, rencana_total)` setelah tiap kasus
    (review 3.7: job latar menyimpan tiap kasus segera).
    kasus_ids: hanya kasus dengan id ini (uji terarah); None = semua kasus aktif.
    """
    if tenant_pool_manager is None:
        raise ValueError("tenant_pool_manager wajib untuk evaluasi Vanna")
    tenant = await resolve_tenant(core_pool, branch_code)
    sql = ("SELECT id, pertanyaan, sql_harapan, catatan, jenis_harapan, giliran_awal, "
           "kategori, sql_harapan_blok FROM eval_cases WHERE tenant_id = $1 AND aktif = TRUE ORDER BY id")
    parameter = [tenant["tenant_id"]]
    if kasus_ids:
        parameter.append([int(i) for i in kasus_ids])
        sql = sql.replace(" ORDER BY id", f" AND id = ANY(${len(parameter)}::int[]) ORDER BY id")
    if batas is not None:
        parameter.append(batas)
        sql += f" LIMIT ${len(parameter)}"
    if lewati and lewati > 0:
        parameter.append(int(lewati))
        sql += f" OFFSET ${len(parameter)}"
    rows = await core_pool.fetch(sql, *parameter)

    detail = []
    for urutan, row in enumerate(rows):
        if urutan and jeda_detik > 0:
            await asyncio.sleep(jeda_detik)
        case = dict(row)
        try:
            result = await _proses_satu_case(
                core_pool, tenant, tester, branch_code, case,
                tenant_pool_manager)
        except Exception as error:
            from app.services.chat_pipeline import KuotaTokenHabis
            if isinstance(error, (KuotaTokenHabis, ChatCleanupError)):
                raise
            logger.warning("Vanna eval case %s failed: %s",
                           case["id"], type(error).__name__)
            result = _case(case, "gagal", reason=type(error).__name__)
        detail.append(result)
        if saat_kasus is not None:
            await saat_kasus(list(detail), len(rows))

    total = len(detail)
    lulus = sum(case["status"] in {"persis", "semantik"}
                for case in detail)
    gagal = [case for case in detail if case["status"] == "gagal"]
    pelanggaran = sum(case["status"] == "pelanggaran" for case in detail)
    return {
        "engine": "vanna", "total": total, "lulus": lulus,
        "gagal": gagal, "pelanggaran_verifier": pelanggaran,
        "pass_rate": lulus / total if total else 0.0, "detail": detail,
    }


async def simpan_metrik(core_pool, branch_code: str, hasil: dict,
                        dijalankan_oleh: str | None = None,
                        penguji: str | None = None) -> dict:
    """Simpan satu run. `penguji` = akun yang menjawab pertanyaan (bukan yang menekan tombol)."""
    tenant_id = await core_pool.fetchval(
        "SELECT id FROM tenants WHERE branch_code = $1", branch_code)
    kesehatan = nilai_kesehatan_run(hasil.get("detail") or [])["status"]
    argumen = (tenant_id, hasil["total"], hasil["lulus"],
               hasil["pelanggaran_verifier"], float(hasil["pass_rate"]),
               json.dumps(hasil.get("detail") or [], ensure_ascii=False),
               dijalankan_oleh, hasil.get("engine", "vanna"))
    kolom_dasar = ("tenant_id", "total", "lulus", "pelanggaran_verifier", "pass_rate",
                   "detail", "dijalankan_oleh", "engine")
    # Kolom tambahan datang dari migrasi 040 (kesehatan) dan 041 (penguji). Bila belum
    # diterapkan, run tetap tersimpan dengan kolom yang tersedia, dari yang terlengkap.
    varian = (
        (("penguji", "kesehatan"), (penguji, kesehatan)),
        (("kesehatan",), (kesehatan,)),
        ((), ()),
    )
    run_id = None
    kesehatan_tersimpan = None
    for kolom_tambahan, nilai_tambahan in varian:
        kolom = kolom_dasar + kolom_tambahan
        placeholder = ", ".join(f"${i}" for i in range(1, len(kolom) + 1))
        try:
            run_id = await core_pool.fetchval(
                f"INSERT INTO eval_runs ({', '.join(kolom)}) VALUES ({placeholder}) RETURNING id",
                *argumen, *nilai_tambahan)
        except asyncpg.UndefinedColumnError:
            continue
        kesehatan_tersimpan = kesehatan if "kesehatan" in kolom_tambahan else None
        break
    return {
        "run_id": run_id, "kesehatan": kesehatan_tersimpan, "branch_code": branch_code,
        "engine": hasil.get("engine", "vanna"), "total": hasil["total"],
        "lulus": hasil["lulus"],
        "pelanggaran_verifier": hasil["pelanggaran_verifier"],
        "pass_rate": float(hasil["pass_rate"]),
        "dijalankan_oleh": dijalankan_oleh, "penguji": penguji,
    }


# --- Kesehatan run: kapan akurasi boleh dipercaya -------------------------------------------
# Kegagalan teknis (layanan AI, kuota, batas laju) bukan jawaban salah. Kegagalan generasi
# (AI tidak memilih hasil utama, giliran awal gagal) juga mencemari angka bila banyak, biasanya
# karena provider sedang tidak stabil. Ambang persentase berasal dari run 38 kasus (PROGRES 3fj):
# run bersih punya kegagalan generasi <= 13%, run terkontaminasi >= 37%.
#
# Persentase saja menyesatkan pada run kecil: 2 dari 5 kasus (40%) hanyalah dua kejadian acak,
# padahal run bersih 38 kasus pun wajar punya beberapa. Karena itu ambangnya adalah jumlah kasus
# yang dibulatkan ke atas dari persentase, dengan lantai mutlak: pada run besar hasilnya sama
# dengan aturan persentase lama (38 kasus: 4 teknis atau 8 generasi), pada run kecil dibutuhkan
# paling sedikit 2 kegagalan teknis atau 3 kegagalan generasi. Run yang SEMUA kasusnya gagal
# karena layanan AI tetap tidak sah berapa pun ukurannya: tidak ada yang terukur.
BATAS_TEKNIS_PERSEN = 10
BATAS_GENERASI_PERSEN = 20
LANTAI_TEKNIS = 2
LANTAI_GENERASI = 3
_PENANDA_TEKNIS = ("Layanan AI gagal", "Sisa anggaran estimasi USD", "Batas token tenant",
                   "Batas estimasi USD", "kuota", "HTTP 429")
_PENANDA_GENERASI = ("belum memilih hasil utama", "Giliran awal gagal")

# Latensi (review 3.20). Provider yang sangat lambat membuat jawaban mendekati batas waktu dan mudah terpotong,
# jadi angkanya diragukan walau kasusnya lulus. Satu kasus dianggap lambat bila memakan >= 20% budget permintaan
# chat (60 detik pada budget bawaan 300). Riwayat run lokal 59 kasus: median 4-8 detik, maksimum 37,6 detik,
# jadi tidak ada run lama yang tertandai. Ambang jumlahnya mengikuti pola kegagalan generasi: lantai 3 kasus,
# atau 20% kasus pada run besar.
LAMBAT_PERSEN_BUDGET = 20
BATAS_LAMBAT_PERSEN = 20
LANTAI_LAMBAT = 3


def batas_lambat_detik() -> float:
    from app.core.config import settings
    return float(settings.chat_request_timeout_seconds) * LAMBAT_PERSEN_BUDGET / 100


def nilai_kesehatan_run(detail: list[dict]) -> dict:
    """Nilai apakah satu run eval layak dibaca sebagai akurasi.

    status: 'sah' | 'perhatian' (ada kegagalan teknis di bawah ambang; ulangi kasus itu) |
    'diragukan' (kegagalan generasi banyak) | 'tidak_sah' (kegagalan teknis di atas ambang).
    Hanya kasus yang tidak lulus yang dihitung.
    """
    total = len(detail or [])
    teknis = generasi = 0
    ambang_detik = batas_lambat_detik()
    durasi = sorted(float(c["durasi_s"]) for c in detail or [] if isinstance(c.get("durasi_s"), (int, float)))
    lambat = sum(d >= ambang_detik for d in durasi)
    for case in detail or []:
        if case.get("status") in {"persis", "semantik"}:
            continue
        alasan = str(case.get("alasan") or "")
        if any(p.lower() in alasan.lower() for p in _PENANDA_TEKNIS):
            teknis += 1
        elif any(p.lower() in alasan.lower() for p in _PENANDA_GENERASI):
            generasi += 1
    batas_teknis = max(LANTAI_TEKNIS, _bulat_atas_persen(total, BATAS_TEKNIS_PERSEN))
    batas_generasi = max(LANTAI_GENERASI, _bulat_atas_persen(total, BATAS_GENERASI_PERSEN))
    if total and (teknis >= batas_teknis or teknis == total):
        status = "tidak_sah"
    elif teknis:
        status = "perhatian"
    elif total and generasi >= batas_generasi:
        status = "diragukan"
    else:
        status = "sah"
    penyebab = {"tidak_sah": ["teknis"], "perhatian": ["teknis"], "diragukan": ["generasi"]}.get(status, [])
    batas_lambat = max(LANTAI_LAMBAT, _bulat_atas_persen(total, BATAS_LAMBAT_PERSEN))
    if status in {"sah", "perhatian"} and total and lambat >= batas_lambat:
        status = "diragukan"
        penyebab = penyebab + ["latensi"]
    median = None
    if durasi:
        tengah = len(durasi) // 2
        median = durasi[tengah] if len(durasi) % 2 else round((durasi[tengah - 1] + durasi[tengah]) / 2, 2)
    return {"status": status, "total": total, "teknis": teknis, "generasi": generasi,
            "batas_teknis": batas_teknis, "batas_generasi": batas_generasi,
            "lambat": lambat, "batas_lambat": batas_lambat, "ambang_lambat_detik": ambang_detik,
            "median_durasi_s": median, "penyebab": penyebab}


def _bulat_atas_persen(total: int, persen: int) -> int:
    """ceil(total * persen / 100) dengan bilangan bulat (tanpa galat pecahan desimal)."""
    return -(-total * persen // 100)
