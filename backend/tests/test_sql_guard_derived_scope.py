"""Regresi resolver kolom untuk scope CTE/UNION dan nama yang menimpa tabel."""
import pytest
from app.services.sql_guard import verify_sql


def _schema():
    def table(columns):
        return {"columns": [{"name": name, "type": "text"} for name in columns],
                "foreign_keys": []}
    return {"tables": {
        "sales": table(["sale_date", "vehicle_id", "amount", "secret"]),
        "vehicles": table(["id", "model_name"]),
        "restricted": table(["secret"]),
    }}


def test_derived_star_union_keeps_cte_projection_aliases():
    sql = """WITH base AS (
        SELECT s.sale_date AS year_key, v.model_name AS vehicle, s.amount
        FROM sales s JOIN vehicles v ON s.vehicle_id = v.id
    ), agg AS (
        SELECT year_key, vehicle, SUM(amount) AS amount_total
        FROM base GROUP BY year_key, vehicle
    ), ranked AS (
        SELECT year_key, vehicle, amount_total,
               ROW_NUMBER() OVER (PARTITION BY year_key ORDER BY amount_total DESC, vehicle) AS rn
        FROM agg
    ), top_rows AS (
        SELECT year_key, vehicle, amount_total FROM ranked WHERE rn <= 10
    ), other_rows AS (
        SELECT year_key, 'OTHER' AS vehicle, SUM(amount_total) AS amount_total
        FROM ranked WHERE rn > 10 GROUP BY year_key
    ), combined AS (
        SELECT * FROM top_rows UNION ALL SELECT * FROM other_rows
    )
    SELECT vehicle,
           SUM(CASE WHEN year_key = 2024 THEN amount_total END) AS amount_2024,
           SUM(CASE WHEN year_key = 2025 THEN amount_total END) AS amount_2025
    FROM combined GROUP BY vehicle ORDER BY amount_2024 DESC"""

    verdict = verify_sql(sql, _schema())

    assert verdict["ok"] is True, verdict
    assert set(verdict["detail"]["tabel_direferensikan"]) == {"sales", "vehicles"}


def test_cte_reference_cannot_shadow_forbidden_physical_table():
    schema = _schema()
    sql = "WITH restricted AS (SELECT secret FROM restricted) SELECT secret FROM restricted"

    verdict = verify_sql(sql, schema, kb_forbidden=["restricted"])

    assert verdict["ok"] is False
    assert verdict["gate"] == "whitelist"
    assert "daftar tabel_dilarang" in verdict["reason"]


def test_derived_star_does_not_make_unprojected_physical_column_available():
    sql = "WITH safe AS (SELECT sale_date FROM sales) SELECT secret FROM safe"

    verdict = verify_sql(sql, _schema())

    assert verdict["ok"] is False
    assert verdict["gate"] == "whitelist"


def test_union_arity_uses_expanded_star_columns():
    sql = "WITH a AS (SELECT sale_date, amount FROM sales), combined AS (SELECT * FROM a UNION ALL SELECT sale_date, SUM(amount) AS amount FROM sales GROUP BY sale_date) SELECT * FROM combined"

    verdict = verify_sql(sql, _schema())

    assert verdict["ok"] is True, verdict


def test_physical_table_star_still_checks_forbidden_table():
    verdict = verify_sql("SELECT * FROM restricted", _schema(), kb_forbidden=["restricted"])

    assert verdict["ok"] is False
    assert verdict["gate"] == "whitelist"


def test_physical_star_is_expanded_to_effective_schema_columns_only():
    schema = _schema()
    schema['tables']['sales']['columns'] = [
        column for column in schema['tables']['sales']['columns']
        if column['name'] != 'secret'
    ]

    verdict = verify_sql('SELECT * FROM sales', schema)

    assert verdict['ok'] is True, verdict
    final_sql = verdict['detail']['final_sql'].casefold()
    assert 'select *' not in final_sql
    assert 'sale_date' in final_sql and 'amount' in final_sql
    assert 'secret' not in final_sql


def test_physical_star_inside_cte_is_expanded_before_derived_star():
    schema = _schema()
    schema['tables']['sales']['columns'] = [
        column for column in schema['tables']['sales']['columns']
        if column['name'] != 'secret'
    ]

    verdict = verify_sql('WITH safe AS (SELECT * FROM sales) SELECT * FROM safe', schema)

    assert verdict['ok'] is True, verdict
    final_sql = verdict['detail']['final_sql'].casefold()
    assert 'select * from sales' not in final_sql
    assert 'select * from safe' in final_sql
    assert 'secret' not in final_sql

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
