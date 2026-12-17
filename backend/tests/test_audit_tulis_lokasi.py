"""`tulis_audit` hidup di `audit_tulis` (lapisan audit), bukan di `chat_pipeline`.

Admin tidak boleh bergantung pada pipeline chat hanya untuk menulis audit. `chat_pipeline` tetap menyediakan
nama yang sama (dipakai jalur chat dan di-patch oleh tes) sebagai rujukan ke fungsi yang sama.
"""
import ast
import pathlib

from app.services import audit_tulis, chat_pipeline

ROOT = pathlib.Path(__file__).resolve().parents[1] / "app"


def test_chat_pipeline_merujuk_fungsi_yang_sama():
    assert chat_pipeline.tulis_audit is audit_tulis.tulis_audit


def test_modul_admin_tidak_mengimpor_tulis_audit_dari_chat_pipeline():
    berkas = [*ROOT.joinpath("routers", "admin").glob("*.py"), ROOT / "services" / "admin_audit.py"]
    melanggar = []
    for path in berkas:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.ImportFrom) and node.module == "app.services.chat_pipeline"
                    and any(alias.name == "tulis_audit" for alias in node.names)):
                melanggar.append(path.name)
    assert not melanggar, f"impor tulis_audit dari chat_pipeline: {melanggar}"
