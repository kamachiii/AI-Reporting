import test from 'node:test';
import assert from 'node:assert/strict';
import {initialBranchSelection,selectBranchCompany,toggleBranchSelection,canApplyBranchSelection,branchSelectionValue} from '../src/utils/branchSelection.js';

test('legacy single branch and duplicates initialize without broadening scope',()=>{
  assert.deepEqual(initialBranchSelection({branch_code:'A'}),{company_code:'',branch_codes:['A'],mode:'custom'});
  assert.deepEqual(initialBranchSelection({company_code:'C',branch_codes:['A','A']}),{company_code:'C',branch_codes:['A'],mode:'custom'});
  assert.equal(initialBranchSelection({}).mode,'all');
});
test('removing the final explicit selection never silently becomes all branches',()=>{
  const previous=initialBranchSelection({branch_codes:['A']});
  const empty=toggleBranchSelection(previous,'A');
  assert.equal(empty.mode,'custom');assert.equal(canApplyBranchSelection(empty),false);
  assert.deepEqual(previous.branch_codes,['A']);
  const next=toggleBranchSelection(empty,'B');
  assert.equal(canApplyBranchSelection(next),true);
  assert.deepEqual(branchSelectionValue(next),{company_code:'',branch_codes:['B']});
});
test('company badges preserve matching selections and reject empty custom draft',()=>{
  const options=[{branch_code:'A',company_code:'C'},{branch_code:'B',company_code:'OTHER'}];
  const previous=initialBranchSelection({branch_codes:['A','B']});
  assert.deepEqual(selectBranchCompany(previous,'C',options).branch_codes,['A']);
  assert.deepEqual(previous.branch_codes,['A','B']);
  assert.equal(canApplyBranchSelection(selectBranchCompany(previous,'EMPTY',options)),false);
  const entire=selectBranchCompany(initialBranchSelection({}),'EMPTY',options);
  assert.equal(canApplyBranchSelection(entire),true);
  assert.deepEqual(branchSelectionValue(entire),{company_code:'EMPTY',branch_codes:[]});
});
