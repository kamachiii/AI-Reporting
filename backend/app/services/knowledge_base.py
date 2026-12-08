"""Knowledge Base tenant (F2.0) — lapisan semantik untuk Context Builder AI.

Bentuk data mengikuti docs/PERANCANGAN-PIPELINE-AI.md §3 (satu kolom JSONB
`tenants.knowledge_base`). Kolom ditambahkan oleh migrations/005_knowledge_base.sql.

Modul ini murni load/validate/normalize — TIDAK ada eksekusi SQL dinamis;
semua query memakai parameter asyncpg ($1, $2, ...).

CATATAN `tabel_dilarang` / `tabel_diizinkan` / `kolom_dikecualikan`: isinya
dipakai pipeline chat (chat_pipeline) — `tabel_dilarang` masuk whitelist
verifier (kb_forbidden), `tabel_diizinkan` menyaring skema efektif yang
dilihat planner/composer/verifier (tenant skema raksasa tetap terpakai),
`kolom_dikecualikan` membuang kolom tak relevan (api key, token, logo, ...)
dari skema efektif itu. Modul ini sendiri tetap murni
load/validate/normalize — TIDAK ada eksekusi SQL dinamis; semua query memakai
parameter asyncpg ($1, $2, ...).
"""
import json
import logging
import re

logger = logging.getLogger(__name__)


class KnowledgeBaseUnavailable(RuntimeError):
    """KB metadata or access policy cannot be loaded safely."""


def access_policy_from_kb(raw) -> dict:
    """Access policy remains authoritative when knowledge retrieval fails."""
    try:
        data = json.loads(raw) if isinstance(raw, str) else ({} if raw is None else raw)
    except (ValueError, TypeError) as error:
        raise KnowledgeBaseUnavailable('Metadata kebijakan akses cabang tidak valid.') from error
    if not isinstance(data, dict):
        raise KnowledgeBaseUnavailable('Metadata kebijakan akses cabang harus berupa objek.')
    policy = {}
    for key in ('tabel_dilarang', 'tabel_diizinkan', 'kolom_dikecualikan'):
        values = data.get(key, [])
        if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
            raise KnowledgeBaseUnavailable('Metadata kebijakan akses cabang tidak valid.')
        policy[key] = list(values)
    return policy

# Field tingkat atas yang dikenal — field lain = error (validasi ketat).
KNOWN_KEYS = ("glossary", "catatan_kolom", "nilai_map", "contoh_tanya",
              "tabel_dilarang", "tabel_diizinkan", "kolom_dikecualikan",
              "relasi_tabel", "knowledge_items")

# Struktur kosong default: dipakai saat kolom NULL / tenant belum mengisi KB.
EMPTY_KB = {
    "glossary": [],
    "catatan_kolom": {},
    "nilai_map": {},
    "contoh_tanya": [],
    "tabel_dilarang": [],
    "tabel_diizinkan": [],
    "kolom_dikecualikan": [],
    "relasi_tabel": [],
    "knowledge_items": [],
}

# Pola ident aman untuk nama tabel pada tabel_diizinkan (allowlist). Allowlist
# HANYA menyaring nama tabel hasil introspeksi (tidak pernah membuat entri
# baru), jadi pola ini lapisan kebersihan data — bukan garis keamanan SQL.
_IDENT_TABEL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Pola `tabel.kolom` untuk kolom_dikecualikan — lapisan kebersihan data yang
# sama (pemakaian di pipeline hanya membuang kolom dari skema efektif).
_IDENT_KOLOM_RE = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$")

# Field yang boleh ada di satu entri glossary / contoh_tanya / relasi_tabel.
GLOSSARY_FIELDS = ("istilah", "arti")
CONTOH_TANYA_FIELDS = ("tanya", "tabel", "agg", "time_range")
RELASI_TABEL_FIELDS = ("tabel", "kolom", "merujuk_tabel", "merujuk_kolom")


def _is_nonempty_str(value) -> bool:
    """True bila value adalah string non-kosong (setelah strip)."""
    return isinstance(value, str) and value.strip() != ""


def _empty_kb() -> dict:
    """Salinan segar struktur kosong (hindari state global terbagi)."""
    return {k: ({} if isinstance(EMPTY_KB[k], dict) else []) for k in KNOWN_KEYS}


def parse_stored_kb(raw) -> dict:
    """Konversi nilai kolom JSONB dari DB menjadi struktur KB normal.

    asyncpg mengembalikan JSONB sebagai string (pool inti tak memasang codec
    JSON), tapi tetap terima dict (mis. dari stub test / codec masa depan).
    NULL / rusak -> struktur kosong default (KB bersifat pelengkap: kegagalan
    membaca tidak boleh menjatuhkan pemanggilnya).
    """
    if raw is None:
        return _empty_kb()
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError) as e:
        logger.warning(f"knowledge_base tersimpan bukan JSON valid, pakai default: {e}")
        return _empty_kb()
    if not isinstance(data, dict):
        logger.warning("knowledge_base tersimpan bukan objek JSON, pakai default")
        return _empty_kb()
    # Isi field yang hilang dengan default kosong (normalisasi bentuk).
    clean = _empty_kb()
    for key in KNOWN_KEYS:
        if key in data and isinstance(data[key], type(EMPTY_KB[key])):
            clean[key] = data[key]
    return clean


async def load_kb(pool, branch_code: str) -> dict:
    """Baca KB satu tenant dari kolom tenants.knowledge_base.

    NULL / baris tidak ada -> struktur kosong default (bukan error):
    pemanggil (router/chat) cukup memakai hasilnya apa adanya.
    """
    row = await pool.fetchrow(
        "SELECT knowledge_base FROM tenants WHERE branch_code = $1", branch_code)
    if not row:
        return _empty_kb()
    return parse_stored_kb(row["knowledge_base"])


def _validate_glossary(glossary, errors: list[str]) -> list | None:
    """Validasi bagian glossary; return versi bersih bila bagian ini valid."""
    if not isinstance(glossary, list):
        errors.append("glossary: harus berupa array (list) of objek")
        return None
    ok = True
    for i, entry in enumerate(glossary):
        if not isinstance(entry, dict):
            errors.append(f"glossary[{i}]: entri harus berupa objek {{istilah, arti}}")
            ok = False
            continue
        for field in entry:
            if field not in GLOSSARY_FIELDS:
                errors.append(f"glossary[{i}]: field '{field}' tidak dikenal "
                              "(field yang valid: istilah, arti)")
                ok = False
        for field in GLOSSARY_FIELDS:
            if not _is_nonempty_str(entry.get(field)):
                errors.append(f"glossary[{i}]: field '{field}' wajib diisi "
                              "(string non-kosong)")
                ok = False
    if not ok:
        return None
    return [{"istilah": e["istilah"].strip(), "arti": e["arti"].strip()} for e in glossary]


def validasi_glosarium(glossary) -> tuple[list | None, list[str]]:
    """Validator glosarium untuk pemakai lain (mis. lapisan perusahaan).

    Satu validator untuk semua lapisan: kalau lapisan perusahaan punya aturan
    sendiri, istilah yang sah di satu layar akan ditolak di layar lain.
    """
    errors: list[str] = []
    bersih = _validate_glossary(glossary, errors)
    return bersih, errors


def _validate_catatan_kolom(catatan, errors: list[str]) -> dict | None:
    """Validasi bagian catatan_kolom ({\"tabel.kolom\": \"catatan\"})."""
    if not isinstance(catatan, dict):
        errors.append('catatan_kolom: harus berupa objek {"tabel.kolom": "catatan"}')
        return None
    ok = True
    for key, value in catatan.items():
        if not _is_nonempty_str(key):
            errors.append("catatan_kolom: nama kolom wajib diisi (string non-kosong)")
            ok = False
        elif not _is_nonempty_str(value):
            errors.append(f"catatan_kolom['{key}']: nilai harus string non-kosong")
            ok = False
    if not ok:
        return None
    return {k.strip(): v.strip() for k, v in catatan.items()}


def _validate_knowledge_items(items, errors):
    """Owned tenant documents; never executable/replayed by this validator."""
    if not isinstance(items,list):
        errors.append('knowledge_items: harus array');return None
    seen=set()
    for i,item in enumerate(items):
        if not isinstance(item,dict):errors.append(f'knowledge_items[{i}]: harus objek');continue
        if set(item)-{'id','kind','content','question','sql_example','metadata'}:
            errors.append(f'knowledge_items[{i}]: field tidak dikenal')
        key=item.get('id')
        if not isinstance(key,str) or not key or key in seen:errors.append(f'knowledge_items[{i}]: id wajib unik')
        seen.add(str(key))
        if item.get('kind') not in {'text','example'} or not _is_nonempty_str(item.get('content')):
            errors.append(f'knowledge_items[{i}]: kind/content tidak valid')
        for field in ['question','sql_example']:
            if item.get(field) is not None and not _is_nonempty_str(item[field]):errors.append(f'knowledge_items[{i}]: {field} tidak valid')
        meta=item.get('metadata')
        if not isinstance(meta,dict) or meta.get('kb_scope')!='tenant' or not _is_nonempty_str(meta.get('branch_code')):
            errors.append(f'knowledge_items[{i}]: scope tenant/cabang wajib')
    return items


def _validate_nilai_map(nilai_map, errors: list[str]) -> dict | None:
    """Validasi bagian nilai_map ({\"tabel.kolom\": {\"nilai_asli\": \"makna\"}})."""
    if not isinstance(nilai_map, dict):
        errors.append('nilai_map: harus berupa objek {"tabel.kolom": {"nilai": "makna"}}')
        return None
    ok = True
    for key, mapping in nilai_map.items():
        if not _is_nonempty_str(key):
            errors.append("nilai_map: nama kolom wajib diisi (string non-kosong)")
            ok = False
        elif not isinstance(mapping, dict):
            errors.append(f"nilai_map['{key}']: harus berupa objek {{nilai_asli: makna}}")
            ok = False
        else:
            for val, meaning in mapping.items():
                if not _is_nonempty_str(val) or not _is_nonempty_str(meaning):
                    errors.append(f"nilai_map['{key}']['{val}']: "
                                  "kunci & nilai harus string non-kosong")
                    ok = False
    if not ok:
        return None
    return {
        k.strip(): {val: meaning for val, meaning in mapping.items()}
        for k, mapping in nilai_map.items() if isinstance(mapping, dict)
    }


def _validate_contoh_tanya(contoh, errors: list[str]) -> list | None:
    """Validasi bagian contoh_tanya (minimal field 'tanya' wajib)."""
    if not isinstance(contoh, list):
        errors.append("contoh_tanya: harus berupa array (list) of objek")
        return None
    ok = True
    for i, entry in enumerate(contoh):
        if not isinstance(entry, dict):
            errors.append(f"contoh_tanya[{i}]: entri harus berupa objek "
                          "(minimal punya field 'tanya')")
            ok = False
            continue
        for field in entry:
            if field not in CONTOH_TANYA_FIELDS:
                errors.append(f"contoh_tanya[{i}]: field '{field}' tidak dikenal "
                              "(field yang valid: tanya, tabel, agg, time_range)")
                ok = False
        if not _is_nonempty_str(entry.get("tanya")):
            errors.append(f"contoh_tanya[{i}]: field 'tanya' wajib diisi (string non-kosong)")
            ok = False
        tabel = entry.get("tabel")
        if tabel is not None and (
                not isinstance(tabel, list) or not all(_is_nonempty_str(t) for t in tabel)):
            errors.append(f"contoh_tanya[{i}]: 'tabel' harus array of string")
            ok = False
        for field in ("agg", "time_range"):
            if field in entry and not _is_nonempty_str(entry[field]):
                errors.append(f"contoh_tanya[{i}]: '{field}' harus string non-kosong")
                ok = False
    if not ok:
        return None
    # Normalisasi: 'tanya' di-strip; field opsional hanya diikutkan bila ada.
    return [
        {"tanya": e["tanya"].strip(),
         **({"tabel": e["tabel"]} if "tabel" in e else {}),
         **({"agg": e["agg"]} if "agg" in e else {}),
         **({"time_range": e["time_range"]} if "time_range" in e else {})}
        for e in contoh if isinstance(e, dict)
    ]


def _validate_tabel_dilarang(dilarang, errors: list[str]) -> list | None:
    """Validasi bagian tabel_dilarang (array of string, hanya disimpan)."""
    if not isinstance(dilarang, list) or not all(isinstance(t, str) for t in dilarang):
        errors.append("tabel_dilarang: harus berupa array of string")
        return None
    if any(not t.strip() for t in dilarang):
        errors.append("tabel_dilarang: nama tabel tidak boleh kosong")
        return None
    return [t.strip() for t in dilarang]


def _validate_tabel_diizinkan(diizinkan, errors: list[str]) -> list | None:
    """Validasi bagian tabel_diizinkan (allowlist skema efektif per tenant).

    Wajib array of string non-kosong berpola ident aman
    ([A-Za-z_][A-Za-z0-9_]*) — error dilaporkan per indeks agar form admin
    menunjuk entri yang salah. Nama yang tidak ada di skema tenant TIDAK
    dianggap error di sini (skema bisa berubah; di pipeline nama tsb. cukup
    diabaikan dengan catatan).
    """
    if not isinstance(diizinkan, list) or not all(
            isinstance(t, str) for t in diizinkan):
        errors.append("tabel_diizinkan: harus berupa array of string")
        return None
    ok = True
    for i, nama in enumerate(diizinkan):
        bersih = nama.strip()
        if not bersih:
            errors.append(f"tabel_diizinkan[{i}]: nama tabel tidak boleh kosong")
            ok = False
        elif not _IDENT_TABEL_RE.match(bersih):
            errors.append(
                f"tabel_diizinkan[{i}]: '{bersih}' bukan nama tabel yang valid "
                "(hanya huruf, angka, underscore; tidak boleh diawali angka)")
            ok = False
    if not ok:
        return None
    return [t.strip() for t in diizinkan]


def _validate_kolom_dikecualikan(dikecualikan, errors: list[str]) -> list | None:
    """Validasi bagian kolom_dikecualikan (buang kolom dari skema efektif).

    Wajib array of string berpola ident aman 'tabel.kolom'
    ([A-Za-z_][A-Za-z0-9_]* di kedua sisi titik) — error dilaporkan per
    indeks agar form admin menunjuk entri yang salah. Entri yang tidak ada
    di skema tenant TIDAK dianggap error di sini (skema bisa berubah; di
    pipeline entri tsb. cukup diabaikan).
    """
    if not isinstance(dikecualikan, list) or not all(
            isinstance(t, str) for t in dikecualikan):
        errors.append("kolom_dikecualikan: harus berupa array of string")
        return None
    ok = True
    for i, entri in enumerate(dikecualikan):
        bersih = entri.strip()
        if not bersih:
            errors.append(f"kolom_dikecualikan[{i}]: entri tidak boleh kosong")
            ok = False
        elif not _IDENT_KOLOM_RE.match(bersih):
            errors.append(
                f"kolom_dikecualikan[{i}]: '{bersih}' bukan format "
                "'tabel.kolom' yang valid (hanya huruf, angka, underscore; "
                "dipisah tepat satu titik)")
            ok = False
    if not ok:
        return None
    return [t.strip() for t in dikecualikan]


def _validate_relasi_tabel(relasi, errors: list[str]) -> list | None:
    """Validasi bagian relasi_tabel (virtual foreign keys antar tabel).

    Bentuk: [{"tabel": "untt_pembelian", "kolom": "norangka",
             "merujuk_tabel": "untt_datakendaraan", "merujuk_kolom": "norangka"}]
    """
    if not isinstance(relasi, list):
        errors.append("relasi_tabel: harus berupa array (list) of objek")
        return None
    ok = True
    for i, entry in enumerate(relasi):
        if not isinstance(entry, dict):
            errors.append(f"relasi_tabel[{i}]: entri harus berupa objek {{tabel, kolom, merujuk_tabel, merujuk_kolom}}")
            ok = False
            continue
        for field in entry:
            if field not in RELASI_TABEL_FIELDS:
                errors.append(f"relasi_tabel[{i}]: field '{field}' tidak dikenal "
                              "(field yang valid: tabel, kolom, merujuk_tabel, merujuk_kolom)")
                ok = False
        for field in RELASI_TABEL_FIELDS:
            val = entry.get(field)
            if not _is_nonempty_str(val):
                errors.append(f"relasi_tabel[{i}]: field '{field}' wajib diisi (string non-kosong)")
                ok = False
            elif not _IDENT_TABEL_RE.match(val.strip()):
                errors.append(f"relasi_tabel[{i}]: '{val}' bukan identifier yang valid pada field '{field}'")
                ok = False
    if not ok:
        return None
    return [
        {
            "tabel": e["tabel"].strip(),
            "kolom": e["kolom"].strip(),
            "merujuk_tabel": e["merujuk_tabel"].strip(),
            "merujuk_kolom": e["merujuk_kolom"].strip(),
        }
        for e in relasi if isinstance(e, dict)
    ]


# Peta field -> validator bagian; mengembalikan versi bersih bila bagian valid.
_SECTION_VALIDATORS = {
    "glossary": _validate_glossary,
    "catatan_kolom": _validate_catatan_kolom,
    "nilai_map": _validate_nilai_map,
    "contoh_tanya": _validate_contoh_tanya,
    "tabel_dilarang": _validate_tabel_dilarang,
    "tabel_diizinkan": _validate_tabel_diizinkan,
    "kolom_dikecualikan": _validate_kolom_dikecualikan,
    "relasi_tabel": _validate_relasi_tabel,
    "knowledge_items": _validate_knowledge_items,
}


def validate_kb(payload) -> tuple[dict, list[str]]:
    """Validasi ketat payload KB (dari PUT admin / tombol Validasi).

    Returns:
        (clean, errors) — clean = KB ternormalisasi penuh (7 field selalu ada)
        dan layak disimpan HANYA bila errors == []. Setiap pelanggaran
        dilaporkan per indeks/field agar mudah ditampilkan di form admin.
    """
    errors: list[str] = []
    clean = _empty_kb()

    if not isinstance(payload, dict):
        return clean, [f"Payload harus berupa objek JSON (dict), bukan {type(payload).__name__}"]

    # Field tingkat atas tidak dikenal = error.
    valid_keys_txt = ", ".join(KNOWN_KEYS)
    for key in payload:
        if key not in KNOWN_KEYS:
            errors.append(f"Field '{key}' tidak dikenal (field yang valid: {valid_keys_txt})")

    for key, validator in _SECTION_VALIDATORS.items():
        if key in payload:
            section_clean = validator(payload[key], errors)
            if section_clean is not None:
                clean[key] = section_clean

    return clean, errors


async def muat_kb_gabungan(core_pool, tenant_kb_raw, schema_tables: set,
                          branch_code: str | None = None, *, source_identity: dict | None = None,
                          company_code: str | None = None) -> dict:
    """Gabungkan KB global + KB per-tenant (F3).

    Aturan merge (yang lebih sempit menang jika konflik):
    - glossary: global + perusahaan + tenant (tenant menang, lalu perusahaan)
    - catatan_kolom: global + tenant (tenant menang jika key sama)
    - nilai_map: global + tenant (tenant menang jika key sama)
    - contoh_tanya: tenant di depan + global di belakang (semua digabung)
    - tabel_dilarang/diizinkan/kolom_dikecualikan: HANYA dari tenant
      (kontrol akses per-DB, tidak boleh di-override global)

    KB global text bertipe 'Table X columns: ...' disaring berdasarkan
    schema_tables — hanya entri yang tabel-nya ada di skema tenant yang
    dikonversi menjadi catatan_kolom.

    Jika tabel global_knowledge_base belum ada (migration belum jalan),
    kembalikan KB tenant saja (graceful degradation).
    """
    tenant_kb = parse_stored_kb(tenant_kb_raw)
    policy = access_policy_from_kb(tenant_kb_raw)
    health = {'status': 'ok', 'quarantined_ids': []}

    try:
        global_rows = await core_pool.fetch(
            "SELECT id, kind, content, question, sql_example, metadata FROM global_knowledge_base"
        )
    except Exception as e:
        logger.warning(f"Gagal memuat KB global (mungkin tabel belum ada): {e}")
        global_rows = []
        health['status'] = 'degraded'
        health['global_available'] = False

    global_glossary = {}
    global_provenance = {}
    global_catatan = {}
    global_contoh = []
    mandatory_policies = []

    owned=[]
    from app.services.kb_scope import example_engine_applies
    for item in tenant_kb.get('knowledge_items',[]):
        if not isinstance(item,dict):continue
        meta=item.get('metadata') or {}
        if not isinstance(meta, dict):continue
        if meta.get('kb_scope')!='tenant' or (branch_code and meta.get('branch_code')!=branch_code):continue
        binding = meta.get('source_binding')
        if binding is not None:
            # Curated physical evidence belongs to the verified connection,
            # not merely a branch name. Old unbound KB remains compatible.
            if (not isinstance(binding, dict) or not binding.get('fingerprint')
                    or not source_identity or any(binding.get(k) != source_identity.get(k)
                        for k in ('fingerprint', 'db_engine', 'database', 'schemas', 'revision'))):
                health.setdefault('source_mismatch_ids', []).append(item.get('id'))
                continue
        if (item.get('kind')=='example' or item.get('sql_example')) and not example_engine_applies(item):continue
        owned.append(item)
    for row in list(global_rows)+owned:
        metadata = row.get('metadata') or {}
        try:
            if isinstance(metadata, str):metadata = json.loads(metadata)
            if not isinstance(metadata, dict):raise ValueError('metadata must be an object')
            review = metadata.get('kb_review', {})
            if not isinstance(review, dict):raise ValueError('review must be an object')
            if row.get('kind') == 'text' and not isinstance(row.get('content'), str):
                raise ValueError('text content must be a string')
            if row.get('kind') not in {'text','example'}:
                raise ValueError('unknown knowledge kind')
            if row.get('kind') == 'example' and not isinstance(row.get('question'),str):
                raise ValueError('example question must be a string')
        except (ValueError, TypeError):
            health['status'] = 'degraded'
            health['quarantined_ids'].append(row.get('id'))
            logger.warning('KB document quarantined, id=%s', row.get('id'))
            continue
        if review.get('category') == 'archived':
            continue
        from app.services.kb_scope import GLOBAL_POLICIES, global_scope_error
        policy_key = metadata.get('policy_key')
        portable_policy = (metadata.get('kb_scope') == 'global'
                           and policy_key in GLOBAL_POLICIES
                           and row.get('kind') == 'text'
                           and global_scope_error(dict(row, metadata=metadata)) is None)
        if portable_policy:
            source_id = row.get('id', row.get('external_id', policy_key))
            mandatory_policies.append({
                'id': f'policy:{source_id}', 'policy_key': policy_key,
                'kb_scope': 'global', 'scope_version': metadata.get('scope_version'),
                'sumber': f'global_knowledge_base:{source_id}',
                'kb_review': dict(review), 'isi': row['content'].strip(),
            })
        kind = row["kind"]
        if kind == "text":
            content = row["content"].strip()
            # Legacy core KB entry 9657 inferred GR/BP from bodypaint. That
            # mapping is unverified, so keep both engines on the same safe rule.
            if row.get("id") == 9657:
                content = (
                    "Pemetaan GR vs BP belum terverifikasi. Jangan menyimpulkan "
                    "kategori dari srvt_wo.jenisservice maupun srvt_wo.bodypaint "
                    "sampai mapping disahkan. Jika diminta komparasi, jelaskan "
                    "keterbatasan ini."
                )
            table_match = re.match(r"^Table\s+(.+?)\s+columns:", content, re.IGNORECASE)
            if table_match:
                tabel = table_match.group(1)
                if tabel in schema_tables:
                    global_catatan[tabel] = content
            else:
                maps_to_match = re.search(r"^(.*?)\s+maps to\s+(.*?)$", content, re.IGNORECASE)
                if maps_to_match:
                    istilah = maps_to_match.group(1).strip()
                    global_glossary[istilah] = content
                else:
                    istilah = (content[:30] + "...") if len(content) > 30 else content
                    if istilah in global_glossary and global_glossary[istilah] != content:
                        import hashlib
                        identity = row.get('id') or row.get('external_id') or hashlib.sha256(content.encode()).hexdigest()[:16]
                        istilah += f' [{identity}]'
                    global_glossary[istilah] = content
                if row.get('id') is not None or portable_policy:
                    identity = row.get('id', row.get('external_id', policy_key))
                    source=(f'tenant_knowledge_base:{metadata.get("branch_code")}:{row["id"]}'
                            if metadata.get('kb_scope')=='tenant' else f'global_knowledge_base:{identity}')
                    global_provenance[istilah] = {'sumber': source,
                                                 '_kb_review': review,
                                                 '_kb_scope': metadata.get('kb_scope'),
                                                 '_scope_version': metadata.get('scope_version'),
                                                 '_policy_key': policy_key if portable_policy else None}
        elif kind == "example":
            from app.services.database_source import current_source
            example_engine=metadata.get('db_engine','postgresql')
            if example_engine!=current_source().db_engine:continue
            if row.get("question"):
                contoh = {"tanya": row["question"]}
                if row.get("sql_example"):
                    # Beberapa field mungkin mengharapkan 'sql', disesuaikan
                    contoh["sql_example"] = row["sql_example"]
                global_contoh.append(contoh)

    # Gabungkan (tenant menang jika konflik)
    merged_kb = {
        **policy,
        '_kb_health': health,
        '_mandatory_policies': mandatory_policies,
        "nilai_map": dict(tenant_kb.get("nilai_map", {})),
        "knowledge_items": owned,
    }

    # Merge glossary: global < perusahaan < cabang.
    merged_glossary = {k: {"istilah": k, "arti": v, **global_provenance.get(k, {})}
                       for k, v in global_glossary.items()}
    if company_code is None and branch_code:
        try:
            company_code = await core_pool.fetchval(
                "SELECT company_code FROM branches WHERE code = $1", branch_code)
        except Exception as error:
            logger.warning("Perusahaan cabang gagal dibaca (%s)", type(error).__name__)
    from app.services.glosarium_perusahaan import muat_glosarium
    for istilah, arti in (await muat_glosarium(core_pool, company_code)).items():
        merged_glossary[istilah] = {
            "istilah": istilah, "arti": arti,
            "sumber": f"glosarium_perusahaan:{company_code}"}
    for entry in tenant_kb.get("glossary", []):
        if not isinstance(entry, dict):continue
        istilah = entry.get("istilah")
        if istilah:
            merged_glossary[istilah] = entry
    merged_kb["glossary"] = list(merged_glossary.values())

    # Merge catatan_kolom
    merged_catatan = dict(global_catatan)
    merged_catatan.update(tenant_kb.get("catatan_kolom", {}))
    merged_kb["catatan_kolom"] = merged_catatan

    # Merge contoh_tanya
    merged_kb["contoh_tanya"] = [item for item in tenant_kb.get('contoh_tanya',[]) if not item.get('sql_example') or example_engine_applies(item)] + global_contoh

    # Merge relasi_tabel (tenant diutamakan, global melengkapi)
    seen_relasi = set()
    merged_relasi = []
    for r in tenant_kb.get("relasi_tabel", []):
        if not isinstance(r, dict):continue
        key = (r.get("tabel"), r.get("kolom"), r.get("merujuk_tabel"), r.get("merujuk_kolom"))
        if key not in seen_relasi and all(key):
            seen_relasi.add(key)
            merged_relasi.append(r)
    merged_kb["relasi_tabel"] = merged_relasi

    return merged_kb


def suntikkan_relasi_ke_skema(schema_config: dict, relasi_tabel: list[dict]) -> dict:
    """Suntikkan relasi foreign keys virtual dari KB ke schema_config['tables'].

    Menambahkan entri ke tabels[tabel]['foreign_keys'] secara non-mutatif
    (mengembalikan salinan baru) agar penyusun join (verifier dan prompt) melihat relasi
    bahkan saat database fisik tidak memiliki constraint FOREIGN KEY DDL.
    """
    if not schema_config or not isinstance(schema_config, dict):
        return schema_config
    tabels = schema_config.get("tables")
    if not tabels or not isinstance(tabels, dict):
        return schema_config

    tables_copy = {}
    for tname, tinfo in tabels.items():
        tinfo_copy = dict(tinfo)
        tinfo_copy["foreign_keys"] = list(tinfo.get("foreign_keys", []))
        tables_copy[tname] = tinfo_copy

    for r in (relasi_tabel or []):
        t1 = r.get("tabel")
        c1 = r.get("kolom")
        t2 = r.get("merujuk_tabel")
        c2 = r.get("merujuk_kolom")
        if not (t1 and c1 and t2 and c2):
            continue
        if t1 in tables_copy and t2 in tables_copy:
            fks1 = tables_copy[t1]["foreign_keys"]
            if not any(fk.get("column") == c1 and fk.get("references_table") == t2 and fk.get("references_column") == c2 for fk in fks1):
                fks1.append({
                    "column": c1,
                    "references_table": t2,
                    "references_column": c2,
                })

    return {**schema_config, "tables": tables_copy}


def teks_glosarium_untuk_prompt(kb: dict | None, question: str,
                                maks_entri: int = 30,
                                maks_karakter: int = 4000) -> str:
    """Glosarium KB gabungan menjadi teks prompt jalur vanna (Fase C+).

    Latar: glossary tenant/global selama ini hanya dipakai planner Tier1;
    prompt vanna (pgvector/DDL) tidak pernah memuatnya — pengetahuan
    kurasi seperti penulisan "20.000 KM" tak sampai ke LLM.
    Aturan: entri relevan (satu kata istilah >= 4 huruf muncul di pertanyaan)
    selalu ikut; bila glosarium kecil (<= 12) ikut semua (murah, aman).
    Cap jumlah + karakter agar prompt tak membengkak.
    """
    import re as _re
    glos = (kb or {}).get("glossary") or []
    if not glos:
        return ""
    q = (question or "").lower()
    relevan = []
    for e in glos:
        istilah = str(e.get("istilah") or "")
        arti = str(e.get("arti") or "").strip()
        if not istilah or not arti:
            continue
        kata = [w for w in _re.findall(r"[a-z0-9]+", istilah.lower()) if len(w) >= 4]
        if any(w in q for w in kata):
            relevan.append((istilah.strip(), arti))
    if not relevan and len(glos) <= 12:
        relevan = [(str(e.get("istilah")).strip(), str(e.get("arti")).strip())
                   for e in glos if e.get("istilah") and e.get("arti")]
    baris = []
    total = 0
    for istilah, arti in relevan[:maks_entri]:
        b = f"- {istilah}: {arti}"
        if total + len(b) > maks_karakter:
            break
        baris.append(b)
        total += len(b)
    if not baris:
        return ""
    return "GLOSARIUM OPERASIONAL DEALER (definisi resmi, wajib dipakai):\n" + "\n".join(baris)


# ---------------------------------------------------------------------------
# Penyimpanan KB tenant untuk router admin/knowledge_base (review 4.3). Pool diterima dari router.
# ---------------------------------------------------------------------------
async def ambil_baris_kb_tenant(pool, branch_code: str):
    """Baris KB tenant; galat 404 yang membedakan cabang tidak ada dan cabang belum jadi tenant.

    Cabang aktif/nonaktif tidak dibedakan: KB tetap bisa dilihat/diubah untuk cabang nonaktif.
    """
    from app.services.galat_domain import TidakDitemukan

    row = await pool.fetchrow(
        "SELECT knowledge_base, updated_at FROM tenants WHERE branch_code = $1", branch_code)
    if row:
        return row
    branch_exists = await pool.fetchval(
        "SELECT 1 FROM branches WHERE code = $1", branch_code)
    if not branch_exists:
        raise TidakDitemukan(f"Cabang '{branch_code}' tidak ditemukan.")
    raise TidakDitemukan(
        f"Cabang '{branch_code}' belum terhubung database (belum jadi tenant) — "
        "hubungkan database dulu di menu Koneksi.")


async def simpan_kb_tenant(pool, branch_code: str, kb: dict) -> None:
    await pool.execute(
        "UPDATE tenants SET knowledge_base = $2::jsonb, "
        "updated_at = CURRENT_TIMESTAMP WHERE branch_code = $1",
        branch_code, json.dumps(kb))
