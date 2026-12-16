"""Pembangun filter dasar log admin: klausa, parameter, dan nomor `$n` yang berlanjut."""
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.audit_log_filter import FilterSql, IndeksQ, susun_filter_dasar

@pytest.fixture
def anyio_backend():
    return 'asyncio'


KOSONG = dict(company_code=None, branch_codes=None, branch_code=None, bounds=None,
              parsed_from=None, parsed_to=None, q=None)


async def _susun(pool=None, **kw):
    return await susun_filter_dasar(pool or MagicMock(), alias='al', user_alias='u', **{**KOSONG, **kw})


@pytest.mark.anyio
async def test_tanpa_filter_menghasilkan_where_kosong():
    hasil = await _susun()
    assert hasil == FilterSql(where=[], params=[], next_idx=1)


@pytest.mark.anyio
async def test_q_meng_escape_wildcard():
    hasil = await _susun(q='50%_')
    assert hasil.params == ['%50\\%\\_%']
    assert hasil.next_idx == 2
    assert len(hasil.where) == 1
    assert 'u.username ILIKE $1' in hasil.where[0]
    assert 'al.branch_code ILIKE $1' in hasil.where[0]
    assert "COALESCE(al.prompt_text, '') ILIKE $1" in hasil.where[0]
    assert '50' not in hasil.where[0]


@pytest.mark.anyio
async def test_q_meng_escape_backslash():
    hasil = await _susun(q='a\\b')
    assert hasil.params == ['%a\\\\b%']


@pytest.mark.anyio
async def test_q_ekstra_ikut_or():
    ekstra = ["COALESCE(al.ai_json_filter->>'provider', '')", "COALESCE(al.ai_json_filter->>'model', '')"]
    hasil = await _susun(q='groq', q_ekstra=ekstra)
    assert hasil.params == ['%groq%']
    klausa = hasil.where[0]
    assert klausa.startswith('(') and klausa.endswith(')')
    assert "COALESCE(al.ai_json_filter->>'provider', '') ILIKE $1" in klausa
    assert "COALESCE(al.ai_json_filter->>'model', '') ILIKE $1" in klausa
    assert klausa.count(' OR ') == 4


@pytest.mark.anyio
@pytest.mark.parametrize('q', [None, ''])
async def test_q_kosong_tidak_menambah_klausa_walau_q_ekstra_ada(q):
    hasil = await _susun(q=q, q_ekstra=["COALESCE(al.ai_json_filter->>'provider', '')"])
    assert hasil == FilterSql(where=[], params=[], next_idx=1)


@pytest.mark.anyio
async def test_batas_waktu_memakai_parameter_bertipe_waktu():
    mulai = datetime(2026, 10, 1, tzinfo=timezone.utc)
    akhir = datetime(2026, 10, 15, tzinfo=timezone.utc)
    hasil = await _susun(bounds=(mulai, akhir), parsed_from=date(2020, 1, 1), parsed_to=date(2020, 1, 2))
    assert hasil.where == ['al.created_at >= $1::timestamptz', 'al.created_at < $2::timestamptz']
    assert hasil.params == [mulai, akhir]
    assert hasil.next_idx == 3


@pytest.mark.anyio
async def test_bounds_tanpa_awal_hanya_batas_akhir():
    akhir = datetime(2026, 10, 15, tzinfo=timezone.utc)
    hasil = await _susun(bounds=(None, akhir))
    assert hasil.where == ['al.created_at < $1::timestamptz']
    assert hasil.params == [akhir]


@pytest.mark.anyio
async def test_tanggal_lokal_memakai_zona_jakarta():
    hasil = await _susun(parsed_from=date(2026, 10, 1), parsed_to=date(2026, 10, 14))
    assert hasil.params == [date(2026, 10, 1), date(2026, 10, 14)]
    assert hasil.where[0] == "al.created_at >= $1::date::timestamp AT TIME ZONE 'Asia/Jakarta'"
    assert hasil.where[1] == "al.created_at < ($2::date + interval '1 day') AT TIME ZONE 'Asia/Jakarta'"
    assert hasil.next_idx == 3


@pytest.mark.anyio
async def test_cakupan_perusahaan_memakai_any_cabang():
    pool = MagicMock()
    pool.fetchval = AsyncMock(return_value=1)
    pool.fetch = AsyncMock(return_value=[{'code': 'A'}, {'code': 'B'}])
    hasil = await _susun(pool, company_code='C')
    assert hasil.where == ['al.branch_code = ANY($1::text[])']
    assert hasil.params == [['A', 'B']]
    assert hasil.next_idx == 2


@pytest.mark.anyio
async def test_cabang_tunggal_tanpa_perusahaan_memakai_sama_dengan():
    hasil = await _susun(branch_code='TST_01')
    assert hasil.where == ['al.branch_code = $1']
    assert hasil.params == ['TST_01']


@pytest.mark.anyio
async def test_nomor_parameter_berlanjut_berurutan():
    hasil = await _susun(branch_code='TST_01', q='x', parsed_from=date(2026, 10, 1))
    assert hasil.params == ['TST_01', '%x%', date(2026, 10, 1)]
    assert hasil.next_idx == 4
    assert 'al.branch_code = $1' == hasil.where[0]
    assert 'ILIKE $2' in hasil.where[1]
    assert '$3::date' in hasil.where[2]


@pytest.mark.anyio
async def test_alias_dipakai_pada_semua_klausa():
    hasil = await susun_filter_dasar(
        MagicMock(), alias='x', user_alias='pengguna', **{**KOSONG, 'branch_code': 'B', 'q': 'q',
                                                        'parsed_from': date(2026, 1, 1)})
    gabung = ' '.join(hasil.where)
    assert 'x.branch_code' in gabung and 'pengguna.username' in gabung and 'x.created_at' in gabung
    assert 'al.' not in gabung and 'u.' not in gabung


# ---- q lewat indeks (`IndeksQ`): kumpulan id log per cabang, bukan satu OR lintas tabel ----

@pytest.mark.anyio
async def test_indeks_q_menyusun_kumpulan_id_per_cabang_dengan_satu_parameter():
    hasil = await _susun(q='50%_', indeks_q=IndeksQ(kunci='al.id'))
    assert hasil.params == ['%50\\%\\_%'] and hasil.next_idx == 2 and len(hasil.where) == 1
    klausa = hasil.where[0]
    assert klausa.startswith('al.id = ANY(ARRAY(') and klausa.endswith('))')
    assert 'al.prompt_text ILIKE $1' in klausa            # polos, cocok dengan indeks trigram prompt_text
    assert 'COALESCE(al.prompt_text' not in klausa
    assert 'al.branch_code ILIKE $1' in klausa
    assert 'JOIN users u ON u.id = al.user_id WHERE u.username ILIKE $1' in klausa
    assert klausa.count(' UNION ') == 2                    # tiga cabang dasar
    assert '50' not in klausa and ' OR ' not in klausa


@pytest.mark.anyio
async def test_indeks_q_ekstra_log_menjadi_cabang_union_dengan_gabungannya():
    hasil = await _susun(q='x', indeks_q=IndeksQ(
        kunci='al.id', ekstra_log=("COALESCE(ta.aksi, al.kategori)",),
        gabung_log="LEFT JOIN audit_tindakan_admin ta ON ta.audit_id = al.id"))
    klausa = hasil.where[0]
    assert ("FROM audit_logs al LEFT JOIN audit_tindakan_admin ta ON ta.audit_id = al.id "
            "WHERE COALESCE(ta.aksi, al.kategori) ILIKE $1") in klausa
    assert klausa.count(' UNION ') == 3 and ' OR ' not in klausa


@pytest.mark.anyio
async def test_indeks_q_ekstra_anak_menjadi_or_pada_kolom_anak_saja():
    hasil = await _susun(q='x', indeks_q=IndeksQ(kunci='a.audit_id', ekstra_anak=('a.sql',)))
    klausa = hasil.where[0]
    assert klausa.startswith('(a.audit_id = ANY(ARRAY(') and klausa.endswith(' OR a.sql ILIKE $1)')
    assert klausa.count(' OR ') == 1


@pytest.mark.anyio
@pytest.mark.parametrize('q', [None, ''])
async def test_indeks_q_tanpa_q_tidak_menambah_klausa(q):
    hasil = await _susun(q=q, indeks_q=IndeksQ(kunci='al.id', ekstra_anak=('a.sql',)))
    assert hasil == FilterSql(where=[], params=[], next_idx=1)


@pytest.mark.anyio
async def test_indeks_q_menolak_dipakai_bersama_q_ekstra():
    with pytest.raises(ValueError):
        await _susun(q='x', q_ekstra=['al.provider'], indeks_q=IndeksQ(kunci='al.id'))


@pytest.mark.anyio
async def test_indeks_q_nomor_parameter_berlanjut_setelah_filter_cabang():
    hasil = await _susun(branch_code='GLOBAL', q='x', indeks_q=IndeksQ(kunci='al.id'))
    assert hasil.params == ['GLOBAL', '%x%'] and hasil.next_idx == 3
    assert hasil.where[0] == 'al.branch_code = $1' and 'ILIKE $2' in hasil.where[1] and 'ILIKE $1' not in hasil.where[1]
