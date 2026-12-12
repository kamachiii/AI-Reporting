"""Laporan kelas kegagalan dari audit: dasar keputusan perbaikan tanpa model (Pencegahan 3)."""
from __future__ import annotations

from app.services.kelas_kegagalan import kelas_tolakan, laporan, ringkas


def test_kelas_sama_untuk_pesan_yang_hanya_beda_nama_angka_atau_rujukan():
    a = kelas_tolakan({"tool": "tanya_katalog", "kind": "tool",
                       "reason": "Dataset 'penjualan_unit' tidak ada di katalog. Pilihan: a, b."})
    b = kelas_tolakan({"tool": "tanya_katalog", "kind": "tool",
                       "reason": "Dataset 'servis' tidak ada di katalog. Pilihan: c."})
    assert a == b == "tanya_katalog pesan | dataset tidak ada di katalog pilihan"
    r1 = kelas_tolakan({"tool": "respond_to_conversation", "reason": "Rujukan supporting r_2e385fdd2d35 tidak unik"})
    r2 = kelas_tolakan({"tool": "respond_to_conversation", "reason": "Rujukan supporting r_a0c9b8f12cbd tidak unik"})
    assert r1 == r2


def test_tag_gerbang_dan_jenis_argumen_menjadi_bagian_kelas():
    assert kelas_tolakan({"tool": "run_sql", "reason": "[whitelist] tabel di luar whitelist: srvt_x"}).startswith(
        "run_sql whitelist | tabel di luar whitelist")
    assert kelas_tolakan({"tool": "run_sql", "reason": "[intent] Ranking 3 yang diminta"}) == kelas_tolakan(
        {"tool": "run_sql", "reason": "[intent] Ranking 1 yang diminta"})
    assert " argumen | " in kelas_tolakan({"tool": "run_sql", "kind": "arguments", "reason": "Argumen bukan JSON"})


def _audit(i, alasan, *, user=9, case=None, tester=None, status="success", jalur=None):
    f = {"stage_timing": {"tool_rejections": [{"tool": "run_sql", "reason": alasan}], "llm_calls": 2}}
    if jalur:
        f["stage_timing"]["jalur_asal"] = jalur
    if case is not None:
        f["evaluation"] = {"case_id": case, "tester_user_id": tester}
    return ringkas({"id": i, "user_id": user, "status": status, "prompt_text": f"tanya {i}", "ai_json_filter": f})


def test_layak_ditangani_hanya_bila_berulang_di_dua_run_atau_dua_permintaan_nyata():
    sekali = "[intent] hanya sekali"
    dua_run = "[intent] dua run"
    nyata = "[intent] nyata dua kali"
    data = [_audit(1, sekali, user=4, case=1, tester=4),
            _audit(2, dua_run, user=4, case=2, tester=4), _audit(3, dua_run, user=4, case=2, tester=4),
            _audit(4, nyata), _audit(5, nyata)]
    hasil = laporan(data, {1: 100, 2: 100, 3: 101})
    k = {nama.split(" | ")[1]: d for nama, d in hasil["kelas"].items()}
    assert not k["hanya sekali"]["layak_ditangani"]
    assert k["dua run"]["layak_ditangani"] and k["dua run"]["run"] == [100, 101]
    assert k["nyata dua kali"]["layak_ditangani"] and k["nyata dua kali"]["nyata"] == 2
    assert k["dua run"]["terakhir"] == 3
    assert list(hasil["kelas"])[0].endswith("dua run") or list(hasil["kelas"])[0].endswith("nyata dua kali")


def test_audit_akun_penguji_tanpa_case_id_bukan_trafik_nyata():
    # Giliran awal kasus lanjutan dan pengecekan ulang eval tidak membawa case_id.
    data = [_audit(1, "[intent] x", user=4, case=7, tester=4), _audit(2, "[intent] y", user=4),
            _audit(3, "[intent] y", user=4)]
    hasil = laporan(data, {1: 100})
    assert hasil["nyata"] == 0
    assert not hasil["kelas"]["run_sql intent | y"]["layak_ditangani"]


def test_jalur_dihitung_per_asal():
    data = [_audit(1, "[intent] x", jalur="istilah"), _audit(2, "[intent] x", jalur="istilah", status="error"),
            _audit(3, "[intent] x")]
    j = laporan(data, {})["jalur"]
    assert j["istilah"]["permintaan"] == 2 and j["istilah"]["gagal"] == 1 and j["istilah"]["llm_rata"] == 2.0
    assert j["biasa"]["permintaan"] == 1


def test_kelas_yang_tidak_muncul_di_run_terakhir_berstatus_lama():
    # Kelas yang ditutup di antara dua run terakhir (contoh: lanjutan mewarisi dataset) harus langsung lama.
    tutup = "[intent] sudah ditutup"
    aktif = "[intent] masih muncul"
    data = [_audit(1, tutup, user=4, case=1, tester=4), _audit(2, tutup, user=4, case=1, tester=4),
            _audit(3, aktif, user=4, case=1, tester=4), _audit(4, aktif, user=4, case=1, tester=4),
            _audit(5, "[intent] lain", user=4, case=1, tester=4)]
    hasil = laporan(data, {1: 100, 2: 102, 3: 102, 4: 103, 5: 103})
    assert hasil["batas_terbaru"] == 4
    k = {nama.split(" | ")[1]: d for nama, d in hasil["kelas"].items()}
    assert k["sudah ditutup"]["lama"] and not k["sudah ditutup"]["layak_ditangani"]
    assert not k["masih muncul"]["lama"] and k["masih muncul"]["layak_ditangani"]
    assert list(hasil["kelas"])[-1].endswith("sudah ditutup")


def test_tanpa_run_eval_tidak_ada_kelas_lama():
    data = [_audit(1, "[intent] nyata"), _audit(2, "[intent] nyata")]
    hasil = laporan(data, {})
    assert hasil["batas_terbaru"] is None
    assert hasil["kelas"]["run_sql intent | nyata"]["layak_ditangani"]


def test_hanya_nyata_menyaring_akun_penguji_dan_mempertahankan_batas_lama():
    # --tanpa-eval dulu menyaring sebelum aturan akun penguji, sehingga giliran awal eval terhitung nyata.
    data = [_audit(1, "[intent] lama", user=8), _audit(2, "[intent] eval", user=4, case=1, tester=4),
            _audit(3, "[intent] awal kasus", user=4), _audit(4, "[intent] nyata", user=8)]
    hasil = laporan(data, {2: 100}, hanya_nyata=True)
    assert hasil["permintaan"] == 2 and hasil["nyata"] == 2
    assert hasil["batas_terbaru"] == 2
    assert set(k.split(" | ")[1] for k in hasil["kelas"]) == {"lama", "nyata"}
    assert hasil["kelas"]["run_sql intent | lama"]["lama"]
    assert not hasil["kelas"]["run_sql intent | nyata"]["lama"]
