import test from 'node:test';
import assert from 'node:assert/strict';
import {activateAuditRow} from '../src/utils/auditRowInteraction.js';

function clickFixture(interactive=false) {
  let opened=0;
  return {
    event:{button:0,target:{closest:()=>interactive ? {} : null},currentTarget:{querySelector:()=>({click:()=>opened++})}},
    opened:()=>opened,
  };
}

test('user, time, status, duration and blank row areas activate the existing detail button once',()=>{
  for(const area of ['user','time','status','duration','padding']) {
    const fixture=clickFixture();
    assert.equal(activateAuditRow(fixture.event,{isCollapsed:true}),true,area);
    assert.equal(fixture.opened(),1,area);
  }
});

test('button or other interactive descendants are not activated twice by bubbling',()=>{
  const fixture=clickFixture(true);
  assert.equal(activateAuditRow(fixture.event),false);
  assert.equal(fixture.opened(),0);
});

test('selecting text or using a secondary mouse button does not open a detail',()=>{
  const fixture=clickFixture();
  assert.equal(activateAuditRow(fixture.event,{isCollapsed:false}),false);
  fixture.event.button=2;
  assert.equal(activateAuditRow(fixture.event),false);
  assert.equal(fixture.opened(),0);
});

test('missing opener is harmless and the row delegates to the native button',()=>{
  const fixture=clickFixture();
  fixture.event.currentTarget.querySelector=()=>null;
  assert.equal(activateAuditRow(fixture.event),false);
});
