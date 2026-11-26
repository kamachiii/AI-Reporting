"""Ringkasan penolakan verifier di audit menyebut penyebab spesifik, bukan satu label umum.

Sebelumnya 22 dari 37 audit bertanda penolakan hanya berlabel "intent:kontrak domain", jadi
alasan sebenarnya tak terlihat. Teks di bawah disalin dari audit nyata. Label tetap kategori
tetap: tanpa literal atau data pengguna.
"""
import pytest

from app.services.vanna_engine import _ringkas_alasan_penolakan_verifier


@pytest.mark.parametrize("reason,harapan", [
    ("Ukuran ranking tidak sesuai: gunakan nominal yang diminta, bukan jumlah, atau jumlah yang diminta, bukan nominal.",
     "intent:ranking_measure_mismatch"),
    ("Ranking 5 yang diminta belum diterapkan. Gunakan batas ranking yang sesuai, bukan cap tampilan 500.",
     "intent:ranking_limit_not_applied"),
    ("Transaksi valid harus mengecualikan srvt_wo.batal pada sumber srvt_wo; label valid saja tidak membatasi baris.",
     "intent:valid_transaction_filter:batal"),
    ("Transaksi valid harus mengecualikan untt_penjualan.retur pada sumber untt_penjualan; label valid saja tidak membatasi baris.",
     "intent:valid_transaction_filter:retur"),
    ("Pembelian memakai dasar tanggal yang tidak sesuai: gunakan untt_pembelian.tglinvoice sesuai permintaan/KB.",
     "intent:purchase_date_basis"),
    ("Rincian/ranking model membutuhkan nama master untm_model.nama. kode_model tipe adalah identitas model.",
     "intent:model_master_name"),
])
def test_alasan_intent_dikenal_berlabel_spesifik(reason, harapan):
    assert _ringkas_alasan_penolakan_verifier([{"gate": "intent", "reason": reason}]) == [harapan]


def test_alasan_tak_dikenal_tetap_label_umum():
    assert _ringkas_alasan_penolakan_verifier(
        [{"gate": "intent", "reason": "aturan baru yang belum dikenal"}]) == ["intent:kontrak domain"]


def test_label_tidak_menyalin_teks_bebas():
    label = _ringkas_alasan_penolakan_verifier(
        [{"gate": "intent", "reason": "Transaksi valid harus mengecualikan x.batal literal-rahasia"}])
    assert all("rahasia" not in item for item in label)
