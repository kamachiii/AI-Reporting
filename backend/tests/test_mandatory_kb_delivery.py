"""Portable global policies must survive merge, relevance and prompt injection."""
import asyncio
import sys
from pathlib import Path

from app.services.kb_scope import GLOBAL_POLICIES, global_policy_rows
from app.services.knowledge_base import muat_kb_gabungan
from app.services.vanna_context import runtime_kb_items, retrieve_runtime_items


class Pool:
    def __init__(self, rows=None):
        self.rows = rows if rows is not None else [dict(row, id=i + 1) for i, row in enumerate(global_policy_rows())]

    async def fetch(self, *args):
        return self.rows


def merged(rows=None, tenant=None):
    return asyncio.run(muat_kb_gabungan(Pool(rows), tenant or {}, set(), branch_code='FIX_CH'))


def test_unrelated_question_receives_every_global_policy_with_provenance():
    items = retrieve_runtime_items(runtime_kb_items({'tables': {}}, merged()), 'berapa WO 2024?')
    policies = [item for item in items if item.get('policy_key')]
    assert {item['policy_key'] for item in policies} == set(GLOBAL_POLICIES)
    assert all(item['selalu'] and item['kb_scope'] == 'global' for item in policies)
    assert all(item['sumber'].startswith('global_knowledge_base:') and item['scope_version'] for item in policies)
    assert all(item['kb_review']['business_authority_approved'] is False for item in policies)


def test_archived_or_tenant_or_physical_policy_cannot_become_mandatory():
    base = dict(global_policy_rows()[0], id=1)
    rows = [dict(base, metadata={**base['metadata'], 'kb_review': {'category': 'archived'}}),
            dict(base, id=2, content='Physical maps to sales.amount'),
            dict(base, id=3, metadata={**base['metadata'], 'kb_scope': 'tenant', 'branch_code': 'OTHER'})]
    items = runtime_kb_items({'tables': {}}, merged(rows))
    assert not [item for item in items if item.get('policy_key')]


def test_policy_identity_does_not_collide_on_truncated_glossary_title():
    rows = [dict(row, id=i + 1, content='Awalan aturan yang sama sangat panjang sekali ' + row['content'])
            for i, row in enumerate(global_policy_rows())]
    items = runtime_kb_items({'tables': {}}, merged(rows))
    assert len([item for item in items if item.get('policy_key')]) == 10


def test_distinct_plain_documents_with_same_title_prefix_are_not_discarded():
    rows = [{'id': n, 'kind': 'text', 'metadata': {},
             'content': 'Dokumen umum dengan awalan sangat panjang sekali '+suffix}
            for n, suffix in [(101, 'definisi pertama'), (102, 'definisi kedua')]]
    assert len(merged(rows)['glossary']) == 2


def test_enhancer_and_tool_record_delivery_separately_and_do_not_duplicate_messages():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'poc_vanna'))
    from kb_injector_tool import KBInjectorEnhancer, KBInjectorTool, KBInjectorArgs

    async def run():
        runtime = runtime_kb_items({'tables': {}}, merged_kb)
        records = []
        enhancer = KBInjectorEnhancer(runtime_items=runtime, catatan=records)
        prompt = await enhancer.enhance_system_prompt('BASE', 'berapa WO?', None)
        for text in GLOBAL_POLICIES.values():
            assert text in prompt
        messages = ['original']
        assert await enhancer.enhance_user_messages(messages, None) is messages
        assert len(records) == 1
        evidence = records[0]['delivery']
        assert evidence['mandatory_available'] == evidence['mandatory_delivered'] == 10
        assert len(evidence['items']) >= 10
        result = await KBInjectorTool(runtime_items=runtime, catatan=records).execute(None, KBInjectorArgs(pertanyaan='lain'))
        assert result.success
        assert records[1]['sumber'] == 'tool'
        assert records[1]['delivery']['mandatory_delivered'] == 10

    merged_kb = merged()
    asyncio.run(run())


def test_global_retrieval_failure_is_not_silent_tenant_only_generation():
    import pytest
    from app.services.vanna_engine import _sc_berperan
    from app.services.knowledge_base import KnowledgeBaseUnavailable

    class BrokenPool:
        async def fetch(self, *args):
            raise RuntimeError('fixture global metadata unavailable')

    with pytest.raises(KnowledgeBaseUnavailable):
        asyncio.run(_sc_berperan(BrokenPool(), {'db_engine': 'postgresql', 'db_name': 'fixture',
            'branch_code': 'FIX_PG', 'schema_config_json': {'tables': {}}, 'knowledge_base': {}}, {}))
