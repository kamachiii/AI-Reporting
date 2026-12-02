

def test_filter_kolom_tahun_view_menjadi_bukti_periode():
    from app.services.summary_evidence import _sql_period_years
    assert _sql_period_years("SELECT SUM(labaunit) FROM vw_detailprofit WHERE thn = 2025") == [2025]
    assert _sql_period_years("SELECT SUM(labaunit) FROM vw_detailprofit WHERE 2025 = thn AND bln = 3") == [2025]
    # OR, IN, string, dan kolom lain tidak membuktikan periode
    assert _sql_period_years("SELECT 1 FROM vw_detailprofit WHERE thn = 2025 OR thn = 2024") == []
    assert _sql_period_years("SELECT 1 FROM vw_detailprofit WHERE thn IN (2024, 2025)") == []
    assert _sql_period_years("SELECT 1 FROM t WHERE kode = 2025") == []
