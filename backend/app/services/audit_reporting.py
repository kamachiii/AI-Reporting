"""Shared audit result classification, independent of display text."""
import json

RESULT_STATE_SQL="""CASE WHEN status='partial' OR ai_json_filter#>>'{failure,code}'='partial_result'
    OR ai_json_filter#>>'{trace,failure,code}'='partial_result' THEN 'partial'
    WHEN status='success' THEN 'success' WHEN status='rejected' THEN 'rejected'
    WHEN status IN ('error','failed') THEN 'error' ELSE 'other' END"""


def result_state_sql(alias=''):
    prefix=f'{alias}.' if alias else ''
    return RESULT_STATE_SQL.replace('ai_json_filter',prefix+'ai_json_filter').replace('status',prefix+'status')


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
