import test from 'node:test';
import assert from 'node:assert/strict';

import { cariLogo } from '../src/utils/logoAi.js';

const slug = (...teks) => cariLogo(...teks)?.slug ?? null;

test('label provider resmi dikenali', () => {
  assert.equal(slug('DeepSeek'), 'deepseek');
  assert.equal(slug('OpenAI'), 'openai');
  assert.equal(slug('Claude'), 'claude');
  assert.equal(slug('Google Gemini'), 'gemini');
  assert.equal(slug('Meta Llama'), 'meta');
  assert.equal(slug('Mistral'), 'mistral');
  assert.equal(slug('Qwen'), 'qwen');
  assert.equal(slug('StepFun'), 'stepfun');
  assert.equal(slug('xAI'), 'xai');
  assert.equal(slug('NVIDIA'), 'nvidia');
  assert.equal(slug('Moonshot'), 'moonshot');
  assert.equal(slug('Zhipu AI'), 'zhipu');
});

test('router generik memakai id model untuk menebak vendor', () => {
  assert.equal(slug('9router', 'deepseek-v4.1-flash-fast'), 'deepseek');
  assert.equal(slug('bynara', 'claude-sonnet-4'), 'claude');
  assert.equal(slug('Custom', 'gpt-4o-mini'), 'openai');
  assert.equal(slug('Custom', 'o3-mini'), 'openai');
  assert.equal(slug('Custom', 'gemini-2.5-pro'), 'gemini');
  assert.equal(slug('Custom', 'llama-3.3-70b-versatile'), 'meta');
  assert.equal(slug('Custom', 'qwen-max'), 'qwen');
  assert.equal(slug('Custom', 'step-2-16k'), 'stepfun');
  assert.equal(slug('Custom', 'grok-4'), 'xai');
  assert.equal(slug('Custom', 'nemotron-4-340b'), 'nvidia');
  assert.equal(slug('Custom', 'phi-4'), 'microsoft');
  assert.equal(slug('Custom', 'nova-pro'), 'aws');
  assert.equal(slug('Custom', 'kimi-k2'), 'moonshot');
  assert.equal(slug('Custom', 'glm-4.6'), 'zhipu');
  assert.equal(slug('Custom', 'ernie-4.5'), 'baidu');
  assert.equal(slug('Custom', 'hunyuan-large'), 'tencent');
  assert.equal(slug('Custom', 'command-r-plus'), 'cohere');
  assert.equal(slug('Custom', 'sonar-pro'), 'perplexity');
});

test('vendor tak dikenal atau kosong tidak memaksakan logo', () => {
  assert.equal(cariLogo('Custom', 'my-model-1'), null);
  assert.equal(cariLogo('router-lokal', 'model-lokal'), null);
  assert.equal(cariLogo(), null);
  assert.equal(cariLogo('', '   '), null);
});

test('label yang dikembalikan siap dipakai sebagai teks alternatif', () => {
  assert.equal(cariLogo('Custom', 'deepseek-chat').label, 'DeepSeek');
  assert.equal(cariLogo('Google Gemini').label, 'Google Gemini');
});