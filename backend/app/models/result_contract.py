"""result_contract.py — Canonical Result Contract and Metric Models.

Provides standardized, typed models for analytical metric values and result
contracts across multi-domain and multi-turn queries.
"""

from decimal import Decimal
from typing import Literal, Optional, List, Any
from pydantic import BaseModel, Field


class MetricValue(BaseModel):
    """Representasi nilai metrik bisnis terstandarisasi.

    Menjamin tipe data kuat dan asal-usul (provenance) metrik
    agar agregat bisnis tidak terkontaminasi oleh baris pratinjau (preview).
    """
    name: str
    value: Decimal | int | float
    unit: str
    source: Literal["CANONICAL_AGGREGATE", "EXPLICIT_COUNT", "PREVIEW_QUERY"]

    def to_float(self) -> float:
        return float(self.value)

    def to_int(self) -> int:
        return int(self.value)

    def is_canonical(self) -> bool:
        return self.source in ("CANONICAL_AGGREGATE", "EXPLICIT_COUNT")


class CanonicalResultContract(BaseModel):
    """Kontrak kanonikal hasil kueri database.

    Memisahkan secara tegas antara:
    - business_quantity: kuantitas bisnis riil (misal 981 PKB, 952 Unit)
    - monetary_total: total omzet/finansial kanonikal
    - displayed_count: jumlah baris yang tampil di layar/pratinjau (misal 500)
    - total_count: total baris keseluruhan jika diketahui
    - count_semantics: semantik perhitungan ("DISTINCT_PKBS", "DISTINCT_VEHICLES", "ROW_COUNT")
    - grain: granularitas hasil ("transaction", "monthly", "daily", "summary")
    - is_truncated: apakah hasil dipotong batas pratinjau
    """
    domain: str
    grain: Literal["transaction", "monthly", "daily", "summary"]
    business_quantity: Optional[MetricValue] = None
    monetary_total: Optional[MetricValue] = None
    displayed_count: int = 0
    total_count: Optional[int] = None
    count_semantics: Literal["DISTINCT_PKBS", "DISTINCT_VEHICLES", "ROW_COUNT"] = "ROW_COUNT"
    is_truncated: bool = False
    columns: List[str] = Field(default_factory=list)
    raw_rows: List[Any] = Field(default_factory=list)
    preview_limit: Optional[int] = None
    period: Optional[str] = None
    branch: Optional[str] = None
    notes: List[str] = Field(default_factory=list)

    @property
    def business_revenue(self) -> Optional[MetricValue]:
        """Alias for monetary_total for financial revenue metrics."""
        return self.monetary_total

    def has_canonical_quantity(self) -> bool:
        """Returns True if the contract contains a canonical business quantity."""
        return self.business_quantity is not None and self.business_quantity.is_canonical()

    def get_canonical_quantity_value(self) -> Optional[int]:
        if self.has_canonical_quantity() and self.business_quantity is not None:
            return self.business_quantity.to_int()
        return None

    def has_canonical_monetary(self) -> bool:
        return self.monetary_total is not None and self.monetary_total.is_canonical()

    def get_canonical_monetary_value(self) -> Optional[float]:
        if self.has_canonical_monetary() and self.monetary_total is not None:
            return self.monetary_total.to_float()
        return None
