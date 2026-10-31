import test from 'node:test';
import assert from 'node:assert/strict';
import { buildExportPayload } from '../src/utils/exportPayload.js';

test('owned exports send identity only and cannot replace data or period', () => {
  assert.deepEqual(buildExportPayload({ branchCode: 'FIX_CH', queryId: 91, question: 'wrong',
    rows: [[99]], columns: ['fake'], sql: 'SELECT 999' }), { branch_code: 'FIX_CH', query_id: 91 });
});
test('multitab selectors preserve order and do not send browser data', () => {
  assert.deepEqual(buildExportPayload({ branchCode: 'FIX_CH', queryId: 91, tabs: [
    { id: 'service', tab_name: 'fake', rows: [[99]] }, { title: 'Sales', columns: ['fake'] },
  ] }), { branch_code: 'FIX_CH', query_id: 91, tabs: [{ id: 'service' }, { tab_name: 'Sales' }] });
});
test('selected tab uses stable identity before display label', () => {
  assert.deepEqual(buildExportPayload({ branchCode: 'FIX_CH', queryId: 91, tabId: 'service', tabName: 'new label' }),
    { branch_code: 'FIX_CH', query_id: 91, tab_id: 'service' });
});
test('conversation hint narrows the exact owned snapshot lookup', () => {
  assert.deepEqual(buildExportPayload({ branchCode: 'FIX_CH', queryId: 91, conversationId: 7 }),
    { branch_code: 'FIX_CH', query_id: 91, conversation_id: 7 });
});
test('data-only export retains explicit client data without a guessed query ID', () => {
  const input = { branchCode: 'FIX_CH', question: 'Data sendiri', rows: [[4]], columns: ['unit'] };
  assert.deepEqual(buildExportPayload(input), { branch_code: 'FIX_CH', question: input.question,
    tab_name: undefined, rows: [[4]], columns: ['unit'] });
});
