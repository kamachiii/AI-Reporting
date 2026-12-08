"""scope_resolver.py — Semantic Scope Resolver with Fail-Closed Logic.

Resolves and validates the 4 baseline dimensions of an analytical query scope:
1. period (temporal constraint: year, month, date range)
2. branch (dealer / branch code constraint)
3. entity_filter (specific filter, e.g. '20000km', car model, or 'NONE')
4. grain (granularity: 'transaction', 'monthly', 'daily', 'summary')

Fail-closed policy:
If any dimension is UNKNOWN when comparing or computing ratios between scopes,
the resolver strictly rejects compatibility.
"""

from typing import Optional, Tuple, Dict, Any, List
import re
from pydantic import BaseModel, Field
from app.models.result_contract import CanonicalResultContract
from app.services.waktu_tenant import tahun_ini


class SemanticScope(BaseModel):
    """4-dimensional scope for database queries and canonical results."""
    period: str = "UNKNOWN"
    branch: str = "UNKNOWN"
    entity_filter: str = "UNKNOWN"
    grain: str = "UNKNOWN"  # "transaction", "monthly", "daily", "summary", "UNKNOWN"

    def is_complete(self) -> bool:
        """Returns True only if all 4 dimensions are resolved and not UNKNOWN."""
        return not any(
            v == "UNKNOWN"
            for v in (self.period, self.branch, self.entity_filter, self.grain)
        )


class SemanticScopeResolver:
    """Resolver and validator for query semantic scopes with fail-closed security."""

    @staticmethod
    def resolve_from_query(
        question: str,
        default_branch: Optional[str] = None,
        grain_hint: Optional[str] = None
    ) -> SemanticScope:
        """Extracts the 4 baseline dimensions from a natural language query."""
        q_clean = (question or "").strip().lower()
        if not q_clean:
            return SemanticScope()

        # 1. Period resolution
        period = "UNKNOWN"
        years = re.findall(r"\b(20[12]\d)\b", q_clean)
        unique_years = sorted(list(dict.fromkeys(years)))
        months = re.findall(
            r"\b(januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember)\b",
            q_clean
        )
        qtr_m = re.search(r"\b(?:kuartal|triwulan|q)\s*([1-4])\b", q_clean)
        sem_m = re.search(r"\b(?:semester|s)\s*([12])\b", q_clean)

        if unique_years and months:
            # e.g., "januari 2024"
            period = f"{months[0].capitalize()} {unique_years[0]}"
        elif unique_years and qtr_m:
            period = f"Q{qtr_m.group(1)} {unique_years[0]}"
        elif unique_years and sem_m:
            period = f"S{sem_m.group(1)} {unique_years[0]}"
        elif len(unique_years) == 1:
            period = unique_years[0]
        elif len(unique_years) > 1:
            period = f"{unique_years[0]}-{unique_years[-1]}"
        elif any(w in q_clean for w in ["tahun ini", "saat ini", "berjalan"]):
            # Fase 1.4: tahun menurut zona data tenant, bukan tahun yang ditulis tetap.
            period = str(tahun_ini())
        elif any(w in q_clean for w in ["tahun lalu", "kemarin"]):
            period = str(tahun_ini() - 1)

        # 2. Branch resolution
        branch_match = re.search(r"\b(tst_\d+|jkt_\d+|bdg_\d+|sby_\d+)\b", q_clean)
        city_match = re.search(r"\b(jakarta|bandung|surabaya|semarang|medan|denpasar|tangerang|bekasi|bogor|jogja|yogyakarta|makassar)\b", q_clean)
        if branch_match:
            branch = branch_match.group(1).upper()
        elif city_match:
            branch = city_match.group(1).upper()
        elif any(w in q_clean for w in ["semua cabang", "seluruh cabang", "lintas cabang", "semua dealer"]):
            branch = "ALL"
        elif default_branch:
            branch = default_branch.strip()
        else:
            branch = "CURRENT_TENANT"

        # 3. Entity filter resolution
        entity_filter = "NONE"
        km_match = re.search(r"\b(?:(\d{1,3})(?:\.000|\s*000)\s*km|(\d{1,3})k\s*km|(\d{1,3})k)\b", q_clean)
        if km_match:
            k_val = km_match.group(1) or km_match.group(2) or km_match.group(3)
            entity_filter = f"service {k_val}000km"
        elif re.search(r"\b(?:body\s*paint|body\s*repair|bp)\b", q_clean):
            entity_filter = "bodypaint"
        elif re.search(r"\b(?:general\s*repair|gr)\b", q_clean):
            entity_filter = "general repair"
        elif re.search(r"\b(avanza|innova|veloz|calya|rush|yaris|fortuner)\b", q_clean):
            car_m = re.search(r"\b(avanza|innova|veloz|calya|rush|yaris|fortuner)\b", q_clean)
            entity_filter = car_m.group(1).capitalize() if car_m else "NONE"

        # 4. Grain resolution
        grain = "UNKNOWN"
        if grain_hint:
            grain = grain_hint
        elif any(w in q_clean for w in ["rincian", "detail", "detil", "daftar", "uraian", "transaksi", "ledger"]):
            grain = "transaction"
        elif any(w in q_clean for w in ["per bulan", "bulanan", "tiap bulan"]):
            grain = "monthly"
        elif any(w in q_clean for w in ["per hari", "harian", "tiap hari"]):
            grain = "daily"
        elif any(w in q_clean for w in ["berapa", "total", "jumlah", "omzet", "omset", "ringkasan", "rekap", "performa", "komparasi", "bandingkan", "perbandingan", "banding", "rasio", "kontribusi"]):
            grain = "summary"

        return SemanticScope(
            period=period,
            branch=branch,
            entity_filter=entity_filter,
            grain=grain
        )

    resolve = resolve_from_query

    @classmethod
    def resolve_from_contract(cls, contract: CanonicalResultContract) -> SemanticScope:
        """Extracts the 4 baseline dimensions from a CanonicalResultContract."""
        period = contract.period or "UNKNOWN"
        branch = contract.branch or "CURRENT_TENANT"
        grain = contract.grain or "UNKNOWN"

        entity_filter = "NONE"
        for note in contract.notes:
            note_l = note.lower()
            if "period:" in note_l and period == "UNKNOWN":
                period = note.split(":", 1)[1].strip()
            if "branch:" in note_l and branch == "CURRENT_TENANT":
                branch = note.split(":", 1)[1].strip()
            if "filter:" in note_l:
                entity_filter = note.split(":", 1)[1].strip()
                break

        return SemanticScope(
            period=period,
            branch=branch,
            entity_filter=entity_filter,
            grain=grain
        )

    @staticmethod
    def are_compatible(
        scope_a: SemanticScope,
        scope_b: SemanticScope,
        require_matching_entity: bool = False,
        allow_cross_grain_if_canonical: bool = False
    ) -> Tuple[bool, str]:
        """Validates if two scopes are mathematically and semantically compatible.
        
        FAIL-CLOSED POLICY:
        - If period or branch or grain is UNKNOWN on either side: FAILS CLOSED.
        - If period or branch differs: FAILS.
        - If grain is incompatible (e.g. comparing summary to transaction preview): FAILS.
        - If require_matching_entity is True and entity_filter differs: FAILS.
        """
        # Period check (fail-closed on UNKNOWN)
        if scope_a.period == "UNKNOWN" or scope_b.period == "UNKNOWN":
            return False, "FAIL_CLOSED: period dimension is UNKNOWN"
        if scope_a.period.lower() != scope_b.period.lower():
            return False, f"INCOMPATIBLE: period mismatch ('{scope_a.period}' vs '{scope_b.period}')"

        # Branch check (fail-closed on UNKNOWN)
        if scope_a.branch == "UNKNOWN" or scope_b.branch == "UNKNOWN":
            return False, "FAIL_CLOSED: branch dimension is UNKNOWN"
        if scope_a.branch.upper() != scope_b.branch.upper():
            return False, f"INCOMPATIBLE: branch mismatch ('{scope_a.branch}' vs '{scope_b.branch}')"

        # Grain check (fail-closed on UNKNOWN)
        if not allow_cross_grain_if_canonical:
            if scope_a.grain == "UNKNOWN" or scope_b.grain == "UNKNOWN":
                return False, "FAIL_CLOSED: grain dimension is UNKNOWN"
            if scope_a.grain != scope_b.grain:
                aggregate_grains = {"summary", "monthly", "daily"}
                if not (scope_a.grain in aggregate_grains and scope_b.grain in aggregate_grains):
                    return False, f"INCOMPATIBLE: grain mismatch ('{scope_a.grain}' vs '{scope_b.grain}')"

        # Entity filter check (optional, e.g. for cross-domain vs same-domain)
        if require_matching_entity:
            if scope_a.entity_filter == "UNKNOWN" or scope_b.entity_filter == "UNKNOWN":
                return False, "FAIL_CLOSED: entity_filter dimension is UNKNOWN"
            if scope_a.entity_filter.lower() != scope_b.entity_filter.lower():
                return False, f"INCOMPATIBLE: entity_filter mismatch ('{scope_a.entity_filter}' vs '{scope_b.entity_filter}')"

        return True, "OK"

    @classmethod
    def validate_ratio_safety(
        cls,
        contract_a: CanonicalResultContract,
        contract_b: CanonicalResultContract
    ) -> Tuple[bool, str]:
        """Ensures that two contracts can safely be used to compute a business ratio.
        
        Strict rules:
        1. Both contracts MUST possess canonical business quantities (CANONICAL_AGGREGATE or EXPLICIT_COUNT).
           Contracts with PREVIEW_QUERY or missing quantity are strictly REJECTED.
        2. Both scopes MUST be compatible under fail-closed rules (matching period and branch, not UNKNOWN).
        """
        if not contract_a.has_canonical_quantity():
            return False, f"REJECTED: Contract '{contract_a.domain}' lacks canonical business quantity (source is not CANONICAL_AGGREGATE/EXPLICIT_COUNT)"
        if not contract_b.has_canonical_quantity():
            return False, f"REJECTED: Contract '{contract_b.domain}' lacks canonical business quantity (source is not CANONICAL_AGGREGATE/EXPLICIT_COUNT)"

        scope_a = cls.resolve_from_contract(contract_a)
        scope_b = cls.resolve_from_contract(contract_b)

        ok, reason = cls.are_compatible(scope_a, scope_b, require_matching_entity=False, allow_cross_grain_if_canonical=True)
        if not ok:
            return False, f"REJECTED: Scope incompatibility: {reason}"

        return True, "OK"

    @classmethod
    def evaluate_parent_child_relationship(
        cls,
        parent_scope: SemanticScope,
        child_scope: SemanticScope
    ) -> Tuple[str, bool, str]:
        """Evaluates relationship between parent and child scopes under 6 matrix cases.
        
        Returns:
            (status: Literal["DRILL_DOWN", "SCOPE_CHANGED", "FAIL_CLOSED", "EXACT"],
             can_reuse_parent_metric: bool,
             explanation: str)
        """
        # Check explicit conflicting changes first (Cases 2, 3, 4)
        # Case 2: Period explicitly changed
        if child_scope.period != "UNKNOWN" and parent_scope.period != "UNKNOWN" and parent_scope.period.lower() != child_scope.period.lower():
            return "SCOPE_CHANGED", False, f"SCOPE_CHANGED: Period changed from '{parent_scope.period}' to '{child_scope.period}'"

        # Case 3: Branch explicitly changed (ignore default CURRENT_TENANT)
        if (child_scope.branch not in ("CURRENT_TENANT", "UNKNOWN") and 
            parent_scope.branch != "UNKNOWN" and 
            parent_scope.branch.upper() != child_scope.branch.upper()):
            return "SCOPE_CHANGED", False, f"SCOPE_CHANGED: Branch changed from '{parent_scope.branch}' to '{child_scope.branch}'"

        # Case 4: Entity filter explicitly changed
        if (child_scope.entity_filter not in ("NONE", "UNKNOWN") and 
            parent_scope.entity_filter not in ("NONE", "UNKNOWN") and 
            parent_scope.entity_filter.lower() != child_scope.entity_filter.lower()):
            return "SCOPE_CHANGED", False, f"SCOPE_CHANGED: Entity filter changed from '{parent_scope.entity_filter}' to '{child_scope.entity_filter}'"

        # Case 5 & Case 6: Fail closed on UNKNOWN or ambiguous scope dimensions
        if (parent_scope.period == "UNKNOWN" or child_scope.period == "UNKNOWN" or
            parent_scope.branch == "UNKNOWN" or child_scope.branch == "UNKNOWN" or
            parent_scope.grain == "UNKNOWN" or child_scope.grain == "UNKNOWN"):
            return "FAIL_CLOSED", False, "FAIL_CLOSED: Critical scope dimension is UNKNOWN"

        # Case 1: Drill-down from aggregate (summary/monthly/daily) to transaction preview
        if parent_scope.grain in {"summary", "monthly", "daily"} and child_scope.grain == "transaction":
            return "DRILL_DOWN", True, "DRILL_DOWN: Grain transitioned from summary aggregate to transaction preview under identical scope"

        # Exact matching grain
        if parent_scope.grain == child_scope.grain:
            return "EXACT", True, "EXACT: Scope and grain match exactly"

        return "SCOPE_CHANGED", False, f"SCOPE_CHANGED: Incompatible grain transition '{parent_scope.grain}' -> '{child_scope.grain}'"

