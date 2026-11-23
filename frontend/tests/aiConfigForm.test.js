import test from 'node:test';
import assert from 'node:assert/strict';
import { formAwalAiConfig, tarifAwalAiConfig, kunciSesiAiConfig } from '../src/utils/aiConfigForm.js';

const claudeAdminOp = {
  id: 24, scope: 'user', target_id: 'adminOp', provider: 'Claude', model: '',
  temperature: 0.7, api_type: 'anthropic', base_url: 'https://api.anthropic.com/v1/messages',
  manual_pricing: { input_per_million: 4, output_per_million: 20, currency: 'IDR' },
};

test('edit mengisi scope, target, dan mata uang dari konfigurasi tersimpan', () => {
  const form = formAwalAiConfig(claudeAdminOp);
  assert.equal(form.scope, 'user');
  assert.equal(form.target_id, 'adminOp');
  assert.equal(form.api_type, 'anthropic');
  assert.equal(form.api_key, '');
  assert.equal(tarifAwalAiConfig(claudeAdminOp).currency, 'IDR');
  assert.equal(tarifAwalAiConfig(claudeAdminOp).input_per_million, 4);
});

test('tarif dari JSON string tetap terbaca; tanpa tarif memakai USD', () => {
  assert.equal(tarifAwalAiConfig({ manual_pricing: '{"currency":"IDR","input_per_million":1,"output_per_million":2}' }).currency, 'IDR');
  assert.equal(tarifAwalAiConfig({ manual_pricing: 'rusak' }).currency, 'USD');
  assert.equal(tarifAwalAiConfig(null).currency, 'USD');
});

test('anthropic tanpa URL tidak diisi URL OpenAI', () => {
  assert.equal(formAwalAiConfig({ ...claudeAdminOp, base_url: '' }).base_url, '');
  assert.equal(formAwalAiConfig({ id: 1, scope: 'global', api_type: 'openai' }).base_url, 'https://api.openai.com/v1');
  assert.equal(formAwalAiConfig(null).scope, 'global');
});

test('kunci sesi berubah tiap kali modal dibuka untuk konfigurasi berbeda', () => {
  assert.equal(kunciSesiAiConfig(false, claudeAdminOp), null);
  assert.equal(kunciSesiAiConfig(true, claudeAdminOp), 'edit:24');
  assert.equal(kunciSesiAiConfig(true, null), 'baru');
  assert.notEqual(kunciSesiAiConfig(true, { id: 22 }), kunciSesiAiConfig(true, claudeAdminOp));
});
