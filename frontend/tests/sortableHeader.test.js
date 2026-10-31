import test from 'node:test';
import assert from 'node:assert/strict';
import {sortableHeaderPresentation} from '../src/utils/sortableHeader.js';

test('header widths stay on the table cell while padding and hover move to the button',()=>{
  const style=sortableHeaderPresentation('p-3 w-28 min-w-[180px] text-center cursor-pointer hover:text-ink','amount',{key:'amount',direction:'asc'});
  assert.equal(style.headerClass,'w-28 min-w-[180px]');
  assert.equal(style.buttonClass,'p-3 text-center cursor-pointer hover:text-ink');
  assert.equal(style.align,'text-center');
  assert.equal(style.ariaSort,'ascending');
});
test('descending, other columns and empty configuration keep truthful sort states',()=>{
  assert.equal(sortableHeaderPresentation('p-3','id',{key:'id',direction:'desc'}).ariaSort,'descending');
  assert.equal(sortableHeaderPresentation('p-3','id',{key:'name',direction:'asc'}).ariaSort,'none');
  assert.equal(sortableHeaderPresentation('', 'id').ariaSort,'none');
});
