"""Bounded Agent evidence: never persist provider bodies, prompts or URLs."""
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
    return {'has_content': bool(isinstance(content, str) and content.strip()),
            'tool_call_count': len(tools or []),
            'finish_reason': finish if finish in {'stop', 'length', 'tool_calls', 'content_filter', 'function_call'} else 'unknown'}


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
    for key, low, high in [('http_status',100,599), ('tool_call_count',0,10000)]:
        value = item.get(key)
        if type(value) is int and low <= value <= high:
            result[key] = value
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
