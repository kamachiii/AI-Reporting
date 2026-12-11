"""Bounded Agent evidence: never persist provider bodies, prompts or URLs."""
import json
import re

from app.services.query_failure import MESSAGES, failure


def exception_name(value):
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}', value) else 'UnknownError'


def llm_exception_failure(exc, stage, *, sql_executed):
    from openai import APIError

    if isinstance(getattr(exc, 'failure_info', None), dict) and exc.failure_info.get('code') in MESSAGES:
        return exc.failure_info
    provider = stage == 'provider' and isinstance(exc, APIError)
    detail = {'exception_type': exception_name(type(exc).__name__)}
    status = getattr(exc, 'status_code', None)
    if provider and isinstance(status, int) and 100 <= status <= 599:
        detail['http_status'] = status
    return failure('provider_failure' if provider else 'application_failure'
                   if stage.startswith('usage_') else 'generation_failure',
                   stage, 'provider' if provider else 'usage' if stage.startswith('usage_') else 'vanna',
                   sql_executed=sql_executed, admin_detail=detail)


def response_shape(response):
    content = getattr(response, 'content', None)
    tools = getattr(response, 'tool_calls', None)
    finish = getattr(response, 'finish_reason', None)
    shape = {'has_content': bool(isinstance(content, str) and content.strip()),
            'tool_call_count': len(tools or []),
            'finish_reason': finish if finish in {'stop', 'length', 'tool_calls', 'content_filter', 'function_call'} else 'unknown'}
    # Ukuran keluaran (panjang saja, tanpa isi) dan token output/reasoning:
    # membedakan panggilan lambat karena jawaban panjang/berpikir lama dari
    # panggilan lambat karena antrean provider.
    shape['content_chars'] = len(content) if isinstance(content, str) else 0
    try:
        shape['tool_args_chars'] = sum(len(json.dumps(getattr(t, 'arguments', None), ensure_ascii=False, default=str))
                                       for t in tools or [])
    except Exception:
        pass
    # Nama model yang benar-benar menjawab (router bisa memilih model berbeda dari nama konfigurasi).
    model = (getattr(response, 'metadata', None) or {}).get('model')
    if isinstance(model, str) and model.strip():
        shape['provider_model'] = model.strip()
    usage = getattr(response, 'usage', None)
    if isinstance(usage, dict):
        for key, name in (('completion_tokens', 'output_tokens'), ('reasoning_tokens', 'reasoning_tokens')):
            if type(usage.get(key)) is int:
                shape[name] = usage[key]
    return shape


NAMA_MODEL = re.compile(r'[A-Za-z0-9][\w.:/@+\-]{0,119}')


def safe_call_evidence(item):
    result = {}
    for key, allowed in {
        'outcome': {'response', 'empty', 'error'},
        'failure_stage': {'provider', 'usage_reservation', 'usage_recording', 'response_processing'},
        'finish_reason': {'stop', 'length', 'tool_calls', 'content_filter', 'function_call', 'unknown'},
    }.items():
        value = item.get(key)
        if isinstance(value, str) and value in allowed:
            result[key] = value
    for key in ('exception_type', 'usage_recording_exception_type'):
        if key in item:
            result[key] = exception_name(item[key])
    for key, low, high in [('http_status',100,599), ('tool_call_count',0,10000),
                           ('content_chars',0,10**8), ('tool_args_chars',0,10**8),
                           ('output_tokens',0,10**8), ('reasoning_tokens',0,10**8)]:
        value = item.get(key)
        if type(value) is int and low <= value <= high:
            result[key] = value
    model = item.get('provider_model')
    if isinstance(model, str) and NAMA_MODEL.fullmatch(model):
        result['provider_model'] = model
    chars = item.get('prompt_chars')
    if isinstance(chars, dict):
        kept = {k: chars[k] for k in ('system', 'tools', 'tool_count', 'messages', 'message_count')
                if type(chars.get(k)) is int and 0 <= chars[k] <= 10**8}
        if kept:
            result['prompt_chars'] = kept
    if type(item.get('has_content')) is bool:
        result['has_content'] = item['has_content']
    return result


def agent_observer(timing):
    """Use the official SDK observer to retain exceptions swallowed by send_message."""
    from vanna.core.observability import ObservabilityProvider
    from vanna.core.observability.models import Span

    class Observer(ObservabilityProvider):
        async def create_span(self, name, attributes=None):
            if name == 'agent.send_message.error':
                timing['_agent_exception_type'] = exception_name((attributes or {}).get('error_type'))
            return Span(name=name)

    return Observer()
