"""Shared audit result classification, independent of display text."""
import json

# Hasil dan penanda aksi admin dibaca dari kolom kepala `audit_logs` (migrasi 057), bukan diturunkan dari JSON
# `ai_json_filter` tiap kali dibaca. Nilainya diisi `audit_struktur.kepala_dari_log` (log baru) dan
# `scripts/isi_audit_log.py` (log lama) dengan aturan Python `audit_result_status` di bawah. Konstanta dan fungsi
# di bawah harus berubah bersama: dashboard memakai konstanta, tab log memakai fungsi.
RESULT_STATE_SQL="hasil"
# `is_admin` dashboard hanya kategori 'admin' (bukan kelas admin, yang juga memuat insiden galat, penugasan admin,
# registri platform, dan konfigurasi cakupan role), supaya angka dashboard tidak berubah.
ADMIN_SQL="kategori = 'admin'"


def result_state_sql(alias=''):
    prefix=f'{alias}.' if alias else ''
    return prefix+RESULT_STATE_SQL


def audit_result_status(status,metadata):
    if isinstance(metadata,str):
        try: metadata=json.loads(metadata)
        except (ValueError,TypeError): metadata={}
    metadata=metadata if isinstance(metadata,dict) else {}
    trace=metadata.get('trace')
    trace=trace if isinstance(trace,dict) else {}
    failures=[metadata.get('failure'),trace.get('failure')]
    if status=='partial' or any(isinstance(item,dict) and item.get('code')=='partial_result' for item in failures):
        return 'partial'
    if status in ('success','rejected'): return status
    return 'error' if status in ('error','failed') else 'other'


def public_audit(row):
    value=dict(row)
    value['result_status']=audit_result_status(value.get('status'),value.get('ai_json_filter'))
    meta=value.get('ai_json_filter')
    if isinstance(meta,str):
        try:meta=json.loads(meta)
        except ValueError:meta=None
    value['jalur_jawaban']=meta.get('jalur_jawaban') if isinstance(meta,dict) else None
    return value
