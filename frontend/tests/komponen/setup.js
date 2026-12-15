// Setup bersama tes komponen: matcher jest-dom, server MSW (tanpa backend), dan penambal API peramban yang
// tidak ada di jsdom. Permintaan tanpa handler dianggap kesalahan supaya tes tidak diam-diam memanggil jaringan.
import '@testing-library/jest-dom/vitest';
import { afterAll, afterEach, beforeAll } from 'vitest';
import { cleanup, configure } from '@testing-library/react';
import { server } from './server.js';

// findBy*/waitFor menunggu sampai 4 detik (bawaan 1 detik terlalu ketat saat mesin sibuk).
configure({ asyncUtilTimeout: 4000 });

class ResizeObserverPalsu { observe() {} unobserve() {} disconnect() {} }
globalThis.ResizeObserver ??= ResizeObserverPalsu;
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} takeRecords() { return []; } };
window.matchMedia ??= (query) => ({
  matches: false, media: query, onchange: null,
  addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, dispatchEvent() { return false; },
});
window.scrollTo = () => {};
Element.prototype.scrollIntoView ??= () => {};

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => { cleanup(); server.resetHandlers(); localStorage.clear(); sessionStorage.clear(); });
afterAll(() => server.close());
