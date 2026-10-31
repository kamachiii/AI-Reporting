import test from 'node:test';
import assert from 'node:assert/strict';
import { formatTokenUsage, formatManualCosts, templateVariables } from '../src/utils/aiUsage.js';
import { failureHeading } from '../src/utils/errorChat.js';

test('reported tokens and fallback are never mislabeled', () => {
  assert.equal(formatTokenUsage({reported_tokens:{total:11},estimated_tokens:4,usage_complete:false}), '11 token provider + ≈4 perkiraan · pemakaian belum lengkap');
  assert.equal(formatTokenUsage(null),null);
});
test('currency totals remain separate and tiny costs remain visible', () => {
  assert.equal(formatManualCosts([{currency:'USD',estimated_cost:'0.000002'},{currency:'IDR',estimated_cost:'3'}]),'USD 0,000002 + IDR 3');
});
test('form variables are distinct and repeated placeholders share one field', () => {
  assert.deepEqual(templateVariables('Jual {{tahun}}\nBeli {{tahun}} model {{model}}'), ['model','tahun']);
});
test('quota failure is distinct from SQL verification and provider errors', () => {
  assert.equal(failureHeading({code:'token_quota_exhausted'}),'Kuota Token Cabang Habis');
});

test('cache fixture cost keeps all nine fractional digits', () => {
  assert.equal(formatManualCosts([{currency:'USD',estimated_cost:'0.005550054'}]),'USD 0,005550054');
});
