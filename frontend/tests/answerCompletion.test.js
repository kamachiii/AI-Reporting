import test from 'node:test';
import assert from 'node:assert/strict';
import { incompleteCurrentAnswer } from '../src/utils/answerCompletion.js';
import { validatedTabs } from '../src/utils/validatedTabs.js';

test('fresh incomplete data stays visible but must not be presented as a completed analytic answer',()=>{
  const tab={id:'sales',columns:['unit'],rows:[[4]],answer_completion:{origin:'current_request',
    data_available:true,answer_complete:false,narrative_complete:false,cleanup_completed:true,reason:'provider_failure_after_sql'}};
  assert.equal(incompleteCurrentAnswer(tab),true);
  assert.deepEqual(validatedTabs({is_multi_tab:true,tabs:[tab]}),[tab]);
  assert.equal(incompleteCurrentAnswer({...tab,answer_completion:{...tab.answer_completion,cleanup_completed:false}}),false);
  assert.equal(incompleteCurrentAnswer({...tab,answer_completion:{...tab.answer_completion,origin:'memory'}}),false);
});

test('completed tabs and legacy history keep normal analytics',()=>{
  for(const value of [null,{}, {rows:[[4]],is_partial:true}, {answer_completion:{answer_complete:true}}]) {
    assert.equal(Boolean(incompleteCurrentAnswer(value)),false);
  }
});
