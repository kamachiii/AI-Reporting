import test from 'node:test';
import assert from 'node:assert/strict';

import {
  adaYangBelumDisimpan, ingatKeadaanNavigasi, keadaanNavigasi,
  lupakanKeadaanNavigasi, lupakanSemuaKeadaan, shouldBlockNavigation,
} from '../src/utils/adminNavigationGuard.js';

const role = { pathname: '/admin/role-perusahaan' };
const kb = { pathname: '/admin/basis-pengetahuan' };
const lain = { pathname: '/admin/dashboard' };

test.beforeEach(() => lupakanSemuaKeadaan());

test('menahan navigasi bila tab yang sedang dibuka melapor belum disimpan', () => {
  for (const ditandai of [{ dirty: true }, { editing: true }, { busy: true }]) {
    lupakanSemuaKeadaan();
    ingatKeadaanNavigasi(role.pathname, ditandai);
    assert.equal(shouldBlockNavigation({ currentLocation: role, nextLocation: lain }), true);
  }
});

test('mengizinkan navigasi bersih, navigasi di halaman yang sama, dan halaman tanpa laporan', () => {
  ingatKeadaanNavigasi(role.pathname, { dirty: false });
  assert.equal(shouldBlockNavigation({ currentLocation: role, nextLocation: lain }), false);
  assert.equal(shouldBlockNavigation({ currentLocation: role, nextLocation: role }), false);
  assert.equal(shouldBlockNavigation({ currentLocation: lain, nextLocation: role }), false);
  lupakanSemuaKeadaan();
  assert.equal(shouldBlockNavigation({ currentLocation: role, nextLocation: lain }), false);
});

test('dua halaman punya kantong sendiri: laporan satu tab tidak menahan tab lain', () => {
  ingatKeadaanNavigasi(role.pathname, { dirty: true });
  ingatKeadaanNavigasi(kb.pathname, { dirty: false });
  assert.equal(adaYangBelumDisimpan(role.pathname), true);
  assert.equal(adaYangBelumDisimpan(kb.pathname), false);
  assert.equal(shouldBlockNavigation({ currentLocation: kb, nextLocation: lain }), false, 'meninggalkan KB tidak boleh tertahan oleh perubahan role');
  assert.equal(shouldBlockNavigation({ currentLocation: role, nextLocation: lain }), true);
});

test('laporan terbaru menggantikan yang lama, dan lupakan membuang kantong', () => {
  ingatKeadaanNavigasi(role.pathname, { dirty: true });
  ingatKeadaanNavigasi(role.pathname, { dirty: false });
  assert.equal(adaYangBelumDisimpan(role.pathname), false,
    'kantong menyimpan keadaan terakhir, bukan menumpuk keadaan lama');
  ingatKeadaanNavigasi(role.pathname, { dirty: true });
  lupakanKeadaanNavigasi(role.pathname);
  assert.equal(keadaanNavigasi(role.pathname), null);
  assert.equal(adaYangBelumDisimpan(role.pathname), false);
});