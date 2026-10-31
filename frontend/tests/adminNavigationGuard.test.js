import test from 'node:test';
import assert from 'node:assert/strict';
import { shouldBlockKbNavigation } from '../src/utils/adminNavigationGuard.js';

const currentLocation={pathname:'/admin/basis-pengetahuan'};
const otherLocation={pathname:'/admin/dashboard'};

test('blocks leaving KB while the editor has unsaved or active state',()=>{
  for (const editorState of [{dirty:true},{editing:true},{busy:true}]) {
    assert.equal(shouldBlockKbNavigation({currentLocation,nextLocation:otherLocation,editorState}),true);
  }
});

test('allows clean navigation and navigation that stays on the KB route',()=>{
  assert.equal(shouldBlockKbNavigation({currentLocation,nextLocation:otherLocation,editorState:{}}),false);
  assert.equal(shouldBlockKbNavigation({currentLocation,nextLocation:currentLocation,editorState:{dirty:true}}),false);
  assert.equal(shouldBlockKbNavigation({currentLocation:otherLocation,nextLocation:currentLocation,editorState:{dirty:true}}),false);
});
