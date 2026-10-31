import test from 'node:test';
import assert from 'node:assert/strict';
import { paginate } from '../src/utils/pagination.js';

test('pagination returns the requested page and stable total count', () => {
  const rows = Array.from({ length: 23 }, (_, index) => index + 1);

  assert.deepEqual(paginate(rows, 2, 10), {
    page: 2,
    totalPages: 3,
    totalItems: 23,
    items: [11, 12, 13, 14, 15, 16, 17, 18, 19, 20],
  });
});

test('pagination clamps pages after filtering or deletion', () => {
  assert.deepEqual(paginate(['a', 'b', 'c'], 9, 2), {
    page: 2,
    totalPages: 2,
    totalItems: 3,
    items: ['c'],
  });
});

test('empty results keep a valid page and reject invalid page sizes', () => {
  assert.deepEqual(paginate([], 4, 10), {
    page: 1,
    totalPages: 1,
    totalItems: 0,
    items: [],
  });
  assert.throws(() => paginate([], 1, 0), RangeError);
});
