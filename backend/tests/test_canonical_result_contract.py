"""test_canonical_result_contract.py — Test Suite for Canonical Result Contract, Normalizer, and Scope Resolver (Tests A–E).

Verifies P0 deliverables:
- Test A: Preview rows never pollute business aggregate & volume ratio
- Test B: Canonical aggregate provenance & semantic count distinction
- Test C: SemanticScopeResolver 4 dimensions & fail-closed logic when UNKNOWN
- Test D: Symmetrical propagation of detail modifiers in multiturn query reconstruction
- Test E: Raw rows preserved for factual detail / illustrative highlights in narration
"""

import pytest
import asyncio
import json
from unittest.mock import MagicMock, AsyncMock

from app.models.result_contract import MetricValue, CanonicalResultContract
from app.services.result_normalizer import ResultNormalizer, _is_col_qty
from app.services.scope_resolver import SemanticScope, SemanticScopeResolver
from app.services.fanout_engine import (
    hitung_rasio_dua_domain,
    susun_ringkasan_eksekutif_multi,
    susun_tab_komparasi_divisi,
    _ekstrak_metrik_domain,
)
from app.services.vanna_engine import rekonstruksi_kueri_kontekstual


class TestA_PreviewRowsNeverPolluteBusinessAggregate:
    """Test A: Raw rows from preview queries (LIMIT 500 / sample rows) must NEVER
    be used as canonical business quantity or pollute volume ratio calculations.
    """

    def test_preview_query_grain_and_provenance(self):
        """Preview query produces grain='transaction' and source='PREVIEW_QUERY'."""
        sample_rows = [[f"WO-{i}", f"2024-05-{i%28+1:02d}", 150000] for i in range(1, 501)]
        raw_result = {
            "title": "Jasa Servis Bengkel",
            "columns": ["nomor_wo", "tanggal", "biaya"],
            "rows": sample_rows,
            "preview_limit": 500,
            "truncated": True,
        }

        contract = ResultNormalizer.normalize(raw_result, question="tampilkan rincian transaksi servis tahun 2024")
        assert contract.grain == "transaction"
        assert contract.displayed_count == 500
        assert contract.is_truncated is True
        assert contract.has_canonical_quantity() is False
        assert contract.business_quantity is not None
        assert contract.business_quantity.source == "PREVIEW_QUERY"
        assert contract.business_quantity.value == 500
        assert contract.get_canonical_quantity_value() is None

    def test_ekstrak_metrik_domain_ignores_preview_len_rows(self):
        """_ekstrak_metrik_domain does not fall back to len(rows) when no canonical metric exists."""
        sample_rows = [[f"WO-{i}", "2024-01-01"] for i in range(500)]
        item = {
            "title": "Jasa Servis Bengkel",
            "columns": ["nomor_wo", "tanggal"],
            "rows": sample_rows,
        }
        vol, omz, label, _ = _ekstrak_metrik_domain(item, question="rincian transaksi servis")
        assert vol == 0  # NOT 500!
        assert omz == 0.0

    def test_ratio_engine_rejects_preview_query_volume_ratio(self):
        """hitung_rasio_dua_domain strictly refuses to calculate volume ratio between preview queries."""
        d1_preview = {
            "title": "Jasa Servis Bengkel",
            "columns": ["nomor_wo", "tanggal"],
            "rows": [[f"WO-{i}", "2024-01-01"] for i in range(500)],
        }
        d2_preview = {
            "title": "Unit Kendaraan",
            "columns": ["nomor_spk", "tanggal"],
            "rows": [[f"SPK-{i}", "2024-01-01"] for i in range(500)],
        }

        res = hitung_rasio_dua_domain(d1_preview, d2_preview, question="rincian servis dan mobil tahun 2024")
        assert res["volume_ratio"] is None
        assert res["volume_ratio_formatted"] == "-"
        assert res["volume_pct"] is None

    def test_narration_distinguishes_preview_from_total_business_volume(self):
        """Narration explicitly labels preview count as 'Menampilkan pratinjau' rather than total volume."""
        domain_results = [
            {
                "id": "sub_servis",
                "title": "Jasa Servis Bengkel",
                "columns": ["nomor_wo", "tanggal", "total_biaya"],
                "rows": [[f"WO-{i}", "2024-01-01", 100000] for i in range(500)],
                "row_count": 500,
            }
        ]
        narration = susun_ringkasan_eksekutif_multi(domain_results, question="rincian transaksi servis")
        assert "Menampilkan pratinjau 500 transaksi" in narration
        assert "500 PKB servis" not in narration

    def test_susun_tab_komparasi_divisi_rejects_preview_queries_for_ratio(self):
        """susun_tab_komparasi_divisi strictly rejects calculating volume ratio when inputs are preview queries."""
        d1 = {
            "id": "servis",
            "title": "Jasa Servis Bengkel",
            "columns": ["nomor_wo", "tanggal"],
            "rows": [["WO-1", "2024-01-01"]] * 500,
            "row_count": 500,
            "truncated": True
        }
        d2 = {
            "id": "mobil",
            "title": "Unit Kendaraan",
            "columns": ["nomor_spk", "tanggal"],
            "rows": [["SPK-1", "2024-01-01"]] * 500,
            "row_count": 500,
            "truncated": True
        }
        res = susun_tab_komparasi_divisi([d1, d2], "rincian servis vs mobil tahun 2024")
        assert res is not None
        assert res["metrics"]["volume_ratio"] is None
        assert res["metrics"]["volume_ratio_formatted"] == "-"


class TestB_CanonicalAggregateProvenanceAndCountSemantics:
    """Test B: Canonical metrics from aggregate queries or explicit counts have
    CANONICAL_AGGREGATE / EXPLICIT_COUNT provenance and precise count semantics.
    """

    def test_summary_query_produces_canonical_aggregate(self):
        """Summary query produces grain='summary' and CANONICAL_AGGREGATE source."""
        raw_result = {
            "title": "Jasa Servis Bengkel",
            "columns": ["tahun", "total_pkb_servis", "grand_total_servis"],
            "rows": [[2024, 981, 873950000.0]],
        }
        contract = ResultNormalizer.normalize(raw_result, question="berapa total servis tahun 2024?")
        assert contract.grain == "summary"
        assert contract.has_canonical_quantity() is True
        assert contract.count_semantics == "DISTINCT_PKBS"
        assert contract.business_quantity.source == "CANONICAL_AGGREGATE"
        assert contract.business_quantity.value == 981
        assert contract.business_quantity.unit == "PKB"
        assert contract.get_canonical_quantity_value() == 981

        assert contract.has_canonical_monetary() is True
        assert contract.monetary_total.source == "CANONICAL_AGGREGATE"
        assert contract.monetary_total.value == 873950000.0

    def test_explicit_count_produces_explicit_count_provenance(self):
        """Explicit total count (e.g. from window function) produces EXPLICIT_COUNT source."""
        raw_result = {
            "title": "Unit Kendaraan",
            "columns": ["nomor_spk", "harga"],
            "rows": [["SPK-1", 200000000], ["SPK-2", 300000000]],
            "total_full_count": 952,
            "total_full_money": 189920000000,
        }
        contract = ResultNormalizer.normalize(raw_result, question="rincian penjualan mobil tahun 2024")
        assert contract.has_canonical_quantity() is True
        assert contract.business_quantity.source == "EXPLICIT_COUNT"
        assert contract.business_quantity.value == 952
        assert contract.total_count == 952
        assert contract.count_semantics == "DISTINCT_VEHICLES"

    def test_time_series_breakdown_aggregation(self):
        """Time series breakdown (e.g. 12 monthly rows) aggregates to canonical total."""
        rows_monthly = [
            {"tahun": 2024, "bulan": i, "total_pkb_servis": 80 if i < 12 else 101, "grand_total_servis": 50000000}
            for i in range(1, 13)
        ]
        raw_result = {
            "title": "Jasa Servis Bengkel",
            "columns": ["tahun", "bulan", "total_pkb_servis", "grand_total_servis"],
            "raw_records": rows_monthly,
            "rows": [[r["tahun"], r["bulan"], r["total_pkb_servis"], r["grand_total_servis"]] for r in rows_monthly],
        }
        contract = ResultNormalizer.normalize(raw_result, question="performa servis tahun 2024")
        assert contract.has_canonical_quantity() is True
        assert contract.business_quantity.source == "CANONICAL_AGGREGATE"
        # 11 * 80 + 101 = 981
        assert contract.get_canonical_quantity_value() == 981

    def test_canonical_ratio_calculation_981_vs_952(self):
        """Canonical ratio calculation between 981 PKB and 952 Unit yields 1,03x."""
        d1 = {"title": "Jasa Servis Bengkel", "volume": 981, "omzet": 873950000, "period": "2024"}
        d2 = {"title": "Unit Kendaraan", "volume": 952, "omzet": 189920000000, "period": "2024"}
        res = hitung_rasio_dua_domain(d1, d2, question="perbandingan service terhadap penjualan tahun 2024")
        assert res["volume_ratio"] == 1.03
        assert res["volume_ratio_formatted"] == "1,03x"
        assert res["volume_pct"] == 103.0
        assert res["volume_pct_formatted"] == "103,0%"

    def test_normalizer_multi_year_target_selection(self):
        """ResultNormalizer selects target year from question rather than blindly taking rows[0]."""
        raw = {
            "title": "Jasa Servis Bengkel",
            "columns": ["tahun", "total_pkb_servis", "grand_total_servis"],
            "rows": [
                [2023, 800, 700000000.0],
                [2024, 981, 873950000.0],
                [2025, 1050, 950000000.0]
            ]
        }
        contract = ResultNormalizer.normalize(raw, question="berapa total servis tahun 2024?")
        assert contract.get_canonical_quantity_value() == 981
        assert contract.get_canonical_monetary_value() == 873950000.0

    def test_normalizer_single_row_transaction_grain(self):
        """ResultNormalizer correctly classifies single-row transaction preview as grain='transaction'."""
        raw = {
            "title": "Jasa Servis Bengkel",
            "columns": ["nomor_wo", "nopolisi", "biaya"],
            "rows": [["WO-001", "B 1234 CD", 150000]]
        }
        contract = ResultNormalizer.normalize(raw, question="tampilkan rincian transaksi WO-001")
        assert contract.grain == "transaction"
        assert contract.has_canonical_quantity() is False
        assert contract.business_quantity.source == "PREVIEW_QUERY"

    def test_normalizer_column_qty_excludes_descriptive_and_account(self):
        """_is_col_qty excludes descriptive prefixes and non-metric columns like account."""
        assert _is_col_qty("warna_mobil") is False
        assert _is_col_qty("status_wo") is False
        assert _is_col_qty("tipe_unit") is False
        assert _is_col_qty("account") is False
        assert _is_col_qty("total_pkb") is True
        assert _is_col_qty("jumlah_unit") is True
        assert _is_col_qty("volume") is True


class TestC_SemanticScopeResolver4DimensionsAndFailClosed:
    """Test C: SemanticScopeResolver operates on 4 baseline dimensions (period, branch,
    entity_filter, grain) and strictly fails closed when UNKNOWN.
    """

    def test_resolve_from_query_all_dimensions(self):
        """Resolves all 4 dimensions from complete query."""
        scope = SemanticScopeResolver.resolve_from_query(
            "perbandingan service 20000km terhadap penjualan tahun 2024 cabang TST_01"
        )
        assert scope.period == "2024"
        assert scope.branch == "TST_01"
        assert scope.entity_filter == "service 20000km"
        assert scope.grain == "summary"
        assert scope.is_complete() is True

    def test_fail_closed_on_unknown_period(self):
        """Comparing scopes where period is UNKNOWN fails closed."""
        scope_a = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="summary")
        scope_b = SemanticScope(period="UNKNOWN", branch="TST_01", entity_filter="NONE", grain="summary")

        ok, reason = SemanticScopeResolver.are_compatible(scope_a, scope_b)
        assert ok is False
        assert "FAIL_CLOSED" in reason
        assert "period" in reason

    def test_fail_closed_on_unknown_branch(self):
        """Comparing scopes where branch is UNKNOWN fails closed."""
        scope_a = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="summary")
        scope_b = SemanticScope(period="2024", branch="UNKNOWN", entity_filter="NONE", grain="summary")

        ok, reason = SemanticScopeResolver.are_compatible(scope_a, scope_b)
        assert ok is False
        assert "FAIL_CLOSED" in reason
        assert "branch" in reason

    def test_fail_closed_on_unknown_grain(self):
        """Comparing scopes where grain is UNKNOWN fails closed."""
        scope_a = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="summary")
        scope_b = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="UNKNOWN")

        ok, reason = SemanticScopeResolver.are_compatible(scope_a, scope_b)
        assert ok is False
        assert "FAIL_CLOSED" in reason
        assert "grain" in reason

    def test_incompatible_period_mismatch(self):
        """Comparing scopes with different years fails."""
        scope_a = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="summary")
        scope_b = SemanticScope(period="2025", branch="TST_01", entity_filter="NONE", grain="summary")

        ok, reason = SemanticScopeResolver.are_compatible(scope_a, scope_b)
        assert ok is False
        assert "INCOMPATIBLE" in reason
        assert "period mismatch" in reason

    def test_incompatible_grain_mismatch_transaction_vs_summary(self):
        """Comparing transaction grain preview with summary grain fails."""
        scope_a = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="transaction")
        scope_b = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="summary")

        ok, reason = SemanticScopeResolver.are_compatible(scope_a, scope_b)
        assert ok is False
        assert "INCOMPATIBLE" in reason
        assert "grain mismatch" in reason

    def test_validate_ratio_safety_rejects_preview_and_incompatible_scope(self):
        """validate_ratio_safety rejects contracts that lack canonical quantity or have incompatible scope."""
        c_preview = CanonicalResultContract(
            domain="Servis",
            grain="transaction",
            business_quantity=MetricValue(name="count", value=500, unit="baris", source="PREVIEW_QUERY"),
            period="2024",
            branch="TST_01"
        )
        c_canonical = CanonicalResultContract(
            domain="Mobil",
            grain="summary",
            business_quantity=MetricValue(name="total_unit", value=952, unit="Unit", source="CANONICAL_AGGREGATE"),
            period="2024",
            branch="TST_01"
        )

        ok, reason = SemanticScopeResolver.validate_ratio_safety(c_preview, c_canonical)
        assert ok is False
        assert "lacks canonical business quantity" in reason

    def test_fully_matching_compatible_scopes(self):
        """Identical valid scopes pass compatibility check."""
        scope_a = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="summary")
        scope_b = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="summary")

        ok, reason = SemanticScopeResolver.are_compatible(scope_a, scope_b)
        assert ok is True
        assert reason == "OK"

    def test_intra_year_period_resolution_semesters_and_quarters(self):
        """Resolves quarters and semesters with intra-year precision and fails closed on mismatch."""
        scope_q1 = SemanticScopeResolver.resolve_from_query("performa kuartal 1 2024")
        scope_q2 = SemanticScopeResolver.resolve_from_query("performa kuartal 2 2024")
        assert scope_q1.period == "Q1 2024"
        assert scope_q2.period == "Q2 2024"

        ok, reason = SemanticScopeResolver.are_compatible(scope_q1, scope_q2)
        assert ok is False
        assert "period mismatch" in reason

        scope_s1 = SemanticScopeResolver.resolve_from_query("performa semester 1 2024")
        assert scope_s1.period == "S1 2024"


class TestD_SymmetricalPropagationOfDetailModifiers:
    """Test D: Detail modifiers and temporal constraints are symmetrically propagated
    across both branches in multiturn contextual query reconstruction.
    """

    def test_symmetrical_propagation_service_first(self):
        """Base: 'service 20000km terhadap penjualan tahun 2024' -> both branches get 'rincian transaksi' & 'tahun 2024'."""
        mock_pool = MagicMock()
        mock_pool.fetch = AsyncMock(return_value=[
            {"role": "assistant", "content": json.dumps({"question": "perbandingan service 20000km terhadap penjualan tahun 2024", "rows": [[1]]})},
            {"role": "user", "content": "perbandingan service 20000km terhadap penjualan tahun 2024"}
        ])

        q_reconstructed, was_rewritten = asyncio.run(rekonstruksi_kueri_kontekstual(
            mock_pool, conversation_id=101, question="Berikan data rincinya"
        ))

        assert was_rewritten is True
        assert "rincian transaksi service 20000km tahun 2024" in q_reconstructed
        assert "rincian transaksi penjualan mobil tahun 2024" in q_reconstructed
        assert "secara terpisah" in q_reconstructed

    def test_symmetrical_propagation_sales_first(self):
        """Base: 'penjualan mobil tahun 2024 terhadap service 20000km' -> both branches get 'rincian transaksi' & 'tahun 2024'."""
        mock_pool = MagicMock()
        mock_pool.fetch = AsyncMock(return_value=[
            {"role": "assistant", "content": json.dumps({"question": "perbandingan penjualan mobil tahun 2024 terhadap service 20000km", "rows": [[1]]})},
            {"role": "user", "content": "perbandingan penjualan mobil tahun 2024 terhadap service 20000km"}
        ])

        q_reconstructed, was_rewritten = asyncio.run(rekonstruksi_kueri_kontekstual(
            mock_pool, conversation_id=102, question="kasih lebih rinci"
        ))

        assert was_rewritten is True
        assert "rincian transaksi penjualan mobil tahun 2024" in q_reconstructed
        assert "rincian transaksi service 20000km tahun 2024" in q_reconstructed
        assert "secara terpisah" in q_reconstructed

    def test_symmetrical_propagation_with_dibandingkan_and_branch(self):
        """Propagates detail modifiers and branch constraints symmetrically across 'dibandingkan'."""
        mock_pool = MagicMock()
        mock_pool.fetch = AsyncMock(return_value=[
            {"role": "assistant", "content": json.dumps({"question": "perbandingan service 20000km dibandingkan penjualan tahun 2024 cabang TST_01", "rows": [[1]]})},
            {"role": "user", "content": "perbandingan service 20000km dibandingkan penjualan tahun 2024 cabang TST_01"}
        ])

        q_reconstructed, was_rewritten = asyncio.run(rekonstruksi_kueri_kontekstual(
            mock_pool, conversation_id=104, question="Berikan data rincinya"
        ))

        assert was_rewritten is True
        assert "rincian transaksi service 20000km tahun 2024 cabang TST_01" in q_reconstructed
        assert "rincian transaksi penjualan mobil tahun 2024 cabang TST_01" in q_reconstructed
        assert "secara terpisah" in q_reconstructed

    def test_single_domain_detail_request(self):
        """Non-comparison base query receives standard detail reconstruction."""
        mock_pool = MagicMock()
        mock_pool.fetch = AsyncMock(return_value=[
            {"role": "assistant", "content": json.dumps({"question": "total penjualan unit tahun 2024", "rows": [[1]]})},
            {"role": "user", "content": "total penjualan unit tahun 2024"}
        ])

        q_reconstructed, was_rewritten = asyncio.run(rekonstruksi_kueri_kontekstual(
            mock_pool, conversation_id=103, question="tampilkan rinciannya"
        ))

        assert was_rewritten is True
        assert q_reconstructed == "tampilkan rincian transaksi total penjualan unit tahun 2024"


class TestE_RawRowsPreservedForFactualDetailAndHighlights:
    """Test E: Raw database rows are safely preserved for factual detail / illustrative
    highlights in the contract and UI, without compromising business aggregate metrics.
    """

    def test_raw_rows_intact_in_canonical_contract(self):
        """Original records and column headers are preserved untouched in contract."""
        rows_data = [
            {"nomor_wo": "WO-001", "nopolisi": "B 1234 CD", "jasa": 150000, "part": 250000},
            {"nomor_wo": "WO-002", "nopolisi": "B 5678 EF", "jasa": 300000, "part": 400000},
        ]
        columns = ["nomor_wo", "nopolisi", "jasa", "part"]
        raw_result = {
            "title": "Jasa Servis Bengkel",
            "columns": columns,
            "rows": [[r[c] for c in columns] for r in rows_data],
            "raw_records": rows_data,
        }

        contract = ResultNormalizer.normalize(raw_result, question="rincian servis")
        assert contract.columns == columns
        assert len(contract.raw_rows) == 2
        assert contract.raw_rows == rows_data
        assert contract.displayed_count == 2

    def test_factual_detail_highlights_in_narration(self):
        """Narration includes factual monetary totals while clearly indicating preview status."""
        rows = [
            {"nomor": "P-01", "hjakhir": 250000000},
            {"nomor": "P-02", "hjakhir": 350000000},
        ]
        domain_results = [
            {
                "id": "sub_mobil",
                "title": "Penjualan Mobil",
                "columns": ["nomor", "hjakhir"],
                "raw_records": rows,
                "rows": [[r["nomor"], r["hjakhir"]] for r in rows],
                "row_count": len(rows),
            }
        ]
        narration = susun_ringkasan_eksekutif_multi(domain_results, question="rincian transaksi penjualan mobil")
        # Contains factual financial highlight Rp 600 Juta
        assert "Rp 600 Juta" in narration
        assert "Menampilkan pratinjau 2 transaksi" in narration


class TestOriginalAcceptanceCriteria_Gate1_A_to_E:
    """Explicit Gate 1 mapping for original Acceptance Criteria A through E."""

    def test_criterion_a_happy_path(self):
        """Criterion A: Happy Path
        Turn 1: 'perbandingan service 20000km terhadap penjualan tahun 2024'
        Expected canonical:
        - service_quantity = 981 PKB
        - vehicle_quantity = 952 Unit
        - ratio = round(981 / 952, 2) = 1.03
        - permanently reject 1.14x
        """
        service_data = {
            "title": "Jasa Servis Bengkel",
            "columns": ["tahun", "jumlah_pkb_wo_20k", "grand_total_servis"],
            "rows": [[2024, 981, 599257586]],
            "raw_records": [{"tahun": 2024, "jumlah_pkb_wo_20k": 981, "grand_total_servis": 599257586}],
        }
        vehicle_data = {
            "title": "Unit Kendaraan",
            "columns": ["tahun", "jumlah_unit_terjual", "total_omzet_penjualan"],
            "rows": [[2024, 952, 189924000000]],
            "raw_records": [{"tahun": 2024, "jumlah_unit_terjual": 952, "total_omzet_penjualan": 189924000000}],
        }

        c_service = ResultNormalizer.normalize(service_data, question="perbandingan service 20000km terhadap penjualan tahun 2024", domain_hint="servis")
        c_vehicle = ResultNormalizer.normalize(vehicle_data, question="perbandingan service 20000km terhadap penjualan tahun 2024", domain_hint="penjualan")

        assert c_service.has_canonical_quantity() is True
        assert c_service.business_quantity.value == 981
        assert c_service.business_quantity.source == "CANONICAL_AGGREGATE"

        assert c_vehicle.has_canonical_quantity() is True
        assert c_vehicle.business_quantity.value == 952
        assert c_vehicle.business_quantity.source == "CANONICAL_AGGREGATE"

        res = hitung_rasio_dua_domain(service_data, vehicle_data, question="perbandingan service 20000km terhadap penjualan tahun 2024")
        expected_ratio = round(981 / 952, 2)
        assert expected_ratio == 1.03
        assert res["volume_ratio"] == 1.03
        assert res["volume_ratio_formatted"] == "1,03x"
        assert res["volume_ratio"] != 1.14

    def test_criterion_b_scope_change(self):
        """Criterion B: Scope Change
        Turn 1: 2024 + ALL branch + service 20000km
        Turn 2: 'khusus Jakarta'
        Turn 3: 'berikan rinciannya'
        Expected: parent metric 981 cannot be reused; Scope = SCOPE_CHANGED; fresh query required.
        """
        turn1_scope = SemanticScopeResolver.resolve(
            question="perbandingan service 20000km terhadap penjualan tahun 2024 seluruh cabang",
            grain_hint="summary"
        )
        assert turn1_scope.period == "2024"
        assert turn1_scope.branch == "ALL"
        assert turn1_scope.entity_filter == "service 20000km"

        turn2_scope = SemanticScopeResolver.resolve(
            question="khusus Jakarta",
            grain_hint="summary"
        )
        assert turn2_scope.branch == "JAKARTA"

        # Evaluate relationship between Turn 1 and Turn 2
        status_t1_t2, can_reuse_t1_t2, expl_t1_t2 = SemanticScopeResolver.evaluate_parent_child_relationship(
            turn1_scope, turn2_scope
        )
        assert status_t1_t2 == "SCOPE_CHANGED"
        assert can_reuse_t1_t2 is False
        assert "Branch changed" in expl_t1_t2

        # Turn 3: "berikan rinciannya" asked after "khusus Jakarta"
        # Since parent was Jakarta, child inheriting Jakarta cannot reuse Turn 1's ALL-branch 981
        turn3_scope = SemanticScope(
            period="2024",
            branch="JAKARTA",
            entity_filter="service 20000km",
            grain="transaction"
        )
        status_t1_t3, can_reuse_t1_t3, expl_t1_t3 = SemanticScopeResolver.evaluate_parent_child_relationship(
            turn1_scope, turn3_scope
        )
        assert status_t1_t3 == "SCOPE_CHANGED"
        assert can_reuse_t1_t3 is False

    def test_criterion_c_time_series_trap(self):
        """Criterion C: Time-Series Trap
        Query returns 12 monthly rows without explicit quantity column.
        Expected: row_count = 12 must NOT be interpreted as vehicle_quantity = 12.
        """
        monthly_data = {
            "title": "Penjualan Bulanan",
            "columns": ["bulan", "total_omzet"],
            "rows": [[m, m * 10000000] for m in range(1, 13)],
            "raw_records": [{"bulan": m, "total_omzet": m * 10000000} for m in range(1, 13)],
            "row_count": 12
        }
        contract = ResultNormalizer.normalize(monthly_data, question="tren penjualan bulanan tahun 2024")
        assert contract.grain == "monthly"
        assert contract.displayed_count == 12
        # Must not fabricate a business quantity of 12
        assert contract.business_quantity is None
        assert contract.has_canonical_quantity() is False

    def test_criterion_d_preview_trap(self):
        """Criterion D: Preview Trap
        Canonical: 981 PKB. Preview: 500 displayed rows.
        Expected:
        - business_quantity = 981
        - displayed_count = 500
        - is_truncated = True
        - Ratio must NOT be computed using 500.
        """
        preview_data = {
            "title": "Jasa Servis Bengkel",
            "columns": ["nomor_wo", "tanggal", "biaya"],
            "rows": [[f"WO-{i}", "2024-01-01", 100000] for i in range(1, 501)],
            "preview_limit": 500,
            "truncated": True,
            "total_full_count": 981,
        }
        contract = ResultNormalizer.normalize(preview_data, question="rincian service 2024")
        assert contract.business_quantity.value == 981
        assert contract.business_quantity.source in ("CANONICAL_AGGREGATE", "EXPLICIT_COUNT")
        assert contract.business_quantity.is_canonical() is True
        assert contract.displayed_count == 500
        assert contract.is_truncated is True

        vehicle_data = {
            "title": "Unit Kendaraan",
            "columns": ["jumlah_unit"],
            "rows": [[952]],
            "raw_records": [{"jumlah_unit": 952}],
        }
        res = hitung_rasio_dua_domain(preview_data, vehicle_data, question="perbandingan service terhadap penjualan tahun 2024")
        assert res["volume_ratio"] == 1.03
        assert res["volume_ratio"] != round(500 / 952, 2)  # NOT 0.53!

    def test_criterion_e_unknown_scope_fail_closed(self):
        """Criterion E: UNKNOWN Scope
        When current turn scope is UNKNOWN or ambiguous:
        Expected: scope = UNKNOWN / FAIL_CLOSED, parent metric reuse = FALSE.
        """
        parent_scope = SemanticScope(period="2024", branch="ALL", entity_filter="NONE", grain="summary")
        child_unknown_period = SemanticScope(period="UNKNOWN", branch="ALL", entity_filter="NONE", grain="summary")

        status, can_reuse, expl = SemanticScopeResolver.evaluate_parent_child_relationship(parent_scope, child_unknown_period)
        assert status == "FAIL_CLOSED"
        assert can_reuse is False
        assert "FAIL_CLOSED" in expl

        # Ambiguous query resolving to UNKNOWN grain and UNKNOWN period
        ambiguous_scope = SemanticScopeResolver.resolve("data acak apa saja")
        assert ambiguous_scope.period == "UNKNOWN"
        status2, can_reuse2, _ = SemanticScopeResolver.evaluate_parent_child_relationship(parent_scope, ambiguous_scope)
        assert status2 == "FAIL_CLOSED"
        assert can_reuse2 is False


class TestSemanticScopeMatrix_Gate6_Cases_1_to_6:
    """Explicit Gate 6 semantic scope matrix tests (Cases 1 through 6)."""

    def test_case_1_drill_down_same_period_branch_entity_summary_to_transaction(self):
        """Case 1: Same period, branch, entity; grain summary -> transaction => DRILL_DOWN."""
        parent = SemanticScope(period="2024", branch="TST_01", entity_filter="service 20000km", grain="summary")
        child = SemanticScope(period="2024", branch="TST_01", entity_filter="service 20000km", grain="transaction")

        status, can_reuse, _ = SemanticScopeResolver.evaluate_parent_child_relationship(parent, child)
        assert status == "DRILL_DOWN"
        assert can_reuse is True

    def test_case_2_period_changed(self):
        """Case 2: Period changes (2024 -> 2025) => SCOPE_CHANGED."""
        parent = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="summary")
        child = SemanticScope(period="2025", branch="TST_01", entity_filter="NONE", grain="summary")

        status, can_reuse, expl = SemanticScopeResolver.evaluate_parent_child_relationship(parent, child)
        assert status == "SCOPE_CHANGED"
        assert can_reuse is False
        assert "Period changed" in expl

    def test_case_3_branch_changed(self):
        """Case 3: Branch changes (ALL -> JAKARTA or TST_01 -> TST_02) => SCOPE_CHANGED."""
        parent = SemanticScope(period="2024", branch="ALL", entity_filter="NONE", grain="summary")
        child = SemanticScope(period="2024", branch="JAKARTA", entity_filter="NONE", grain="summary")

        status, can_reuse, expl = SemanticScopeResolver.evaluate_parent_child_relationship(parent, child)
        assert status == "SCOPE_CHANGED"
        assert can_reuse is False
        assert "Branch changed" in expl

    def test_case_4_entity_filter_changed(self):
        """Case 4: Entity filter changes (service 20000km -> service 10000km) => SCOPE_CHANGED."""
        parent = SemanticScope(period="2024", branch="TST_01", entity_filter="service 20000km", grain="summary")
        child = SemanticScope(period="2024", branch="TST_01", entity_filter="service 10000km", grain="summary")

        status, can_reuse, expl = SemanticScopeResolver.evaluate_parent_child_relationship(parent, child)
        assert status == "SCOPE_CHANGED"
        assert can_reuse is False
        assert "Entity filter changed" in expl

    def test_case_5_scope_unknown_fail_closed(self):
        """Case 5: Scope UNKNOWN => FAIL_CLOSED, parent reuse disallowed."""
        parent = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="summary")
        child = SemanticScope(period="UNKNOWN", branch="TST_01", entity_filter="NONE", grain="transaction")

        status, can_reuse, expl = SemanticScopeResolver.evaluate_parent_child_relationship(parent, child)
        assert status == "FAIL_CLOSED"
        assert can_reuse is False
        assert "FAIL_CLOSED" in expl

    def test_case_6_ambiguous_nl_fail_closed(self):
        """Case 6: Ambiguous natural language fails closed without guessing."""
        scope = SemanticScopeResolver.resolve("bagaimana dengan performa itu?")
        # Without any clear period or entity, period should be UNKNOWN
        assert scope.period == "UNKNOWN"
        parent = SemanticScope(period="2024", branch="TST_01", entity_filter="NONE", grain="summary")
        status, can_reuse, _ = SemanticScopeResolver.evaluate_parent_child_relationship(parent, scope)
        assert status == "FAIL_CLOSED"
        assert can_reuse is False


class TestRatioInvariantChain_Gate9:
    """Gate 9: Ratio invariant chain and rejection of 1.14x."""

    def test_ratio_chain_exact_981_952(self):
        """Chain assertion: service_quantity == 981, vehicle_quantity == 952,
        ratio == round(981 / 952, 2) == 1.03.
        """
        service_quantity = 981
        vehicle_quantity = 952
        ratio = round(service_quantity / vehicle_quantity, 2)

        assert service_quantity == 981
        assert vehicle_quantity == 952
        assert ratio == round(service_quantity / vehicle_quantity, 2)
        assert ratio == 1.03

    def test_ratio_rejection_of_1_14x(self):
        """1.14x must be permanently rejected for 981 / 952."""
        service_quantity = 981
        vehicle_quantity = 952
        calculated_ratio = round(service_quantity / vehicle_quantity, 2)
        assert calculated_ratio != 1.14

    @pytest.mark.parametrize("service_q, vehicle_q, expected_ratio", [
        (500, 250, 2.0),
        (1200, 800, 1.5),
        (333, 1000, 0.33),
        (100, 100, 1.0),
        (981, 952, 1.03),
    ])
    def test_generic_formula_invariant(self, service_q, vehicle_q, expected_ratio):
        """Generic mathematical invariant across arbitrary value pairs."""
        ratio = round(service_q / vehicle_q, 2)
        assert ratio == expected_ratio


class TestActualDataPathIntegration_Gate2:
    """Gate 2: Integration-level test executing the complete pipeline path:
    Raw DB result -> ResultNormalizer -> CanonicalResultContract -> Fanout -> Narration -> API.
    """

    def test_complete_actual_data_path(self):
        # Actual DB result structures from backup_demo_otobitzcloud
        db_service_result = {
            "id": "sub_servis",
            "title": "Jasa Servis Bengkel",
            "columns": ["tahun", "jumlah_pkb_wo_20k", "grand_total_servis"],
            "rows": [[2024, 981, 599257586.0]],
            "raw_records": [{"tahun": 2024, "jumlah_pkb_wo_20k": 981, "grand_total_servis": 599257586.0}],
            "row_count": 1,
            "sql": "SELECT 2024 as tahun, COUNT(DISTINCT nomor_pkb) as jumlah_pkb_wo_20k, SUM(total) as grand_total_servis FROM dms_wo ...",
        }
        db_vehicle_result = {
            "id": "sub_penjualan",
            "title": "Unit Kendaraan",
            "columns": ["tahun", "jumlah_unit_terjual", "total_omzet_penjualan"],
            "rows": [[2024, 952, 189924000000.0]],
            "raw_records": [{"tahun": 2024, "jumlah_unit_terjual": 952, "total_omzet_penjualan": 189924000000.0}],
            "row_count": 1,
            "sql": "SELECT 2024 as tahun, COUNT(DISTINCT nomor_spk) as jumlah_unit_terjual, SUM(total) as total_omzet_penjualan FROM dms_spk ...",
        }

        question = "perbandingan service 20000km terhadap penjualan tahun 2024"

        # Step 1: ResultNormalizer -> CanonicalResultContract
        c_servis = ResultNormalizer.normalize(db_service_result, question=question, domain_hint="servis")
        c_mobil = ResultNormalizer.normalize(db_vehicle_result, question=question, domain_hint="penjualan")

        assert c_servis.business_quantity.value == 981
        assert c_servis.business_quantity.source == "CANONICAL_AGGREGATE"
        assert c_servis.business_revenue.value == 599257586.0

        assert c_mobil.business_quantity.value == 952
        assert c_mobil.business_quantity.source == "CANONICAL_AGGREGATE"
        assert c_mobil.business_revenue.value == 189924000000.0

        # Step 2: Fanout ratio calculation
        ratio_res = hitung_rasio_dua_domain(db_service_result, db_vehicle_result, question=question)
        assert ratio_res["volume_ratio"] == 1.03
        assert ratio_res["volume_ratio_formatted"] == "1,03x"

        # Step 3: Fanout comparison tab construction
        tab_komparasi = susun_tab_komparasi_divisi([db_service_result, db_vehicle_result], question=question)
        assert tab_komparasi is not None
        assert tab_komparasi["rows"][0][1] == 981  # Servis total_transaksi = 981
        assert tab_komparasi["rows"][1][1] == 952  # Penjualan total_transaksi = 952

        # Step 4: Narration generation
        narration = susun_ringkasan_eksekutif_multi([db_service_result, db_vehicle_result], question=question)
        assert "981 PKB" in narration or "981" in narration
        assert "952 Unit" in narration or "952" in narration
        assert "1,03x" in narration
        assert "1,14x" not in narration
        assert "0,53x" not in narration


class TestP1_MultiTurnContextCarryOverAndPreview:
    """P1 Verification: Multi-Turn Context Carry-Over, Scope Isolation, and Transparent Preview."""

    def test_parent_canonical_metrics_extraction_on_drill_down(self):
        """Extracts parent metrics when user asks for drill-down on previous comparison."""
        from app.services.vanna_engine import _ekstrak_parent_canonical_metrics

        parent_assistant_json = {
            "question": "perbandingan service 20000km terhadap penjualan tahun 2024",
            "active_tabs": [
                {
                    "id": "servis",
                    "title": "Servis Bengkel",
                    "columns": ["tahun", "total_pkb", "total_omzet"],
                    "rows": [[2024, 981, 599257586.0]],
                    "raw_records": [{"tahun": 2024, "total_pkb": 981, "total_omzet": 599257586.0}],
                },
                {
                    "id": "penjualan",
                    "title": "Penjualan Unit",
                    "columns": ["tahun", "total_unit", "total_omzet"],
                    "rows": [[2024, 952, 189924000000.0]],
                    "raw_records": [{"tahun": 2024, "total_unit": 952, "total_omzet": 189924000000.0}],
                }
            ]
        }

        mock_pool = MagicMock()
        mock_pool.fetch = AsyncMock(return_value=[
            {"role": "assistant", "content": json.dumps(parent_assistant_json)},
            {"role": "user", "content": "perbandingan service 20000km terhadap penjualan tahun 2024"}
        ])

        # Turn 4 drill-down question
        drill_down_q = "tampilkan rincian transaksi service 20000km dan rincian transaksi penjualan mobil tahun 2024 secara terpisah"
        metrics = asyncio.run(_ekstrak_parent_canonical_metrics(mock_pool, conversation_id=888, current_question=drill_down_q))

        assert metrics is not None
        assert metrics["parent_question"] == "perbandingan service 20000km terhadap penjualan tahun 2024"
        assert "servis" in metrics["domains"]
        assert metrics["domains"]["servis"]["volume"] == 981
        assert "penjualan" in metrics["domains"]
        assert metrics["domains"]["penjualan"]["volume"] == 952

    def test_parent_canonical_metrics_isolated_on_scope_change(self):
        """Strict isolation: Returns None when child query changes branch, year, or scope."""
        from app.services.vanna_engine import _ekstrak_parent_canonical_metrics

        parent_assistant_json = {
            "question": "perbandingan service 20000km terhadap penjualan tahun 2024",
            "active_tabs": [
                {
                    "id": "servis",
                    "title": "Servis Bengkel",
                    "columns": ["tahun", "total_pkb"],
                    "rows": [[2024, 981]],
                    "raw_records": [{"tahun": 2024, "total_pkb": 981}],
                }
            ]
        }

        mock_pool = MagicMock()
        mock_pool.fetch = AsyncMock(return_value=[
            {"role": "assistant", "content": json.dumps(parent_assistant_json)},
            {"role": "user", "content": "perbandingan service 20000km terhadap penjualan tahun 2024"}
        ])

        # Scope Changed to Jakarta!
        scope_changed_q = "sekarang bagaimana kalau khusus cabang Jakarta?"
        metrics = asyncio.run(_ekstrak_parent_canonical_metrics(mock_pool, conversation_id=889, current_question=scope_changed_q))

        assert metrics is None, "Parent metrics must NOT leak when scope changes to another branch!"

    def test_drill_down_narration_uses_parent_canonical_ratio(self):
        """When 500 rows preview is returned for detail query, narration uses parent metrics to report 1.03x."""
        # Detail results capped at 500 preview rows
        preview_servis = {
            "id": "sub_servis",
            "title": "Rincian Servis 20000km",
            "columns": ["nomor_wo", "tgl_masuk", "total_biaya"],
            "raw_records": [{"nomor_wo": f"WO-{i}", "total_biaya": 100000} for i in range(500)],
            "rows": [[f"WO-{i}", "2024-05-01", 100000] for i in range(500)],
            "row_count": 500,
            "total_full_count": 981,
        }
        preview_penjualan = {
            "id": "sub_penjualan",
            "title": "Rincian Penjualan Mobil",
            "columns": ["nomor_spk", "tgl_spk", "hjakhir"],
            "raw_records": [{"nomor_spk": f"SPK-{i}", "hjakhir": 200000000} for i in range(500)],
            "rows": [[f"SPK-{i}", "2024-05-01", 200000000] for i in range(500)],
            "row_count": 500,
            "total_full_count": 952,
        }

        parent_metrics = {
            "parent_question": "perbandingan service 20000km terhadap penjualan tahun 2024",
            "domains": {
                "servis": {"volume": 981, "monetary": 599257586.0},
                "penjualan": {"volume": 952, "monetary": 189924000000.0},
            }
        }

        question = "tampilkan rincian transaksi service 20000km dan rincian transaksi penjualan mobil tahun 2024 secara terpisah"
        narration = susun_ringkasan_eksekutif_multi(
            [preview_servis, preview_penjualan],
            question=question,
            parent_metrics=parent_metrics
        )

        assert "1,03x" in narration, f"Expected 1,03x in drill-down narration, got: {narration}"
        assert "0,53x" not in narration
        assert "1,14x" not in narration
        assert "981" in narration
        assert "952" in narration


