// Pembantu bersama tes halaman admin (bukan berkas tes: tidak berakhiran .spec).
//  - Polyfill <dialog>.showModal()/close(): jsdom belum mengimplementasikannya, padahal DbConnectionModal dan
//    editor KB memakainya. Atribut `open` dipasang/dilepas karena ModalFrame dan pintasan admin mencari `dialog[open]`.
//  - renderAdmin: render dalam MemoryRouter + <Toaster/> supaya pesan notify.* tampil di DOM dan bisa diperiksa.
//  - Toast dibersihkan tiap tes (penyimpanan react-hot-toast bersifat global).
import { afterEach } from 'vitest';
import { render } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import toast, { Toaster } from 'react-hot-toast';
import { server, http, HttpResponse, API } from '../server.js';

if (typeof HTMLDialogElement !== 'undefined' && !HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function showModal() { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.show = function show() { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function close() {
    if (!this.hasAttribute('open')) return;
    this.removeAttribute('open');
    this.dispatchEvent(new Event('close'));
  };
}

afterEach(() => { toast.remove(); });

export function renderAdmin(ui, { rute = '/' } = {}) {
  const pengguna = userEvent.setup();
  return {
    pengguna,
    ...render(
      <MemoryRouter initialEntries={[rute]}>
        <Toaster />
        {ui}
      </MemoryRouter>,
    ),
  };
}

// Handler GET yang membalas isi yang boleh berubah antar-panggilan (mis. sesudah simpan). Mengembalikan pencatat
// jumlah panggilan supaya tes bisa menyatakan "tidak ada permintaan susulan".
export function ambil(path, isi) {
  const catatan = { jumlah: 0 };
  server.use(http.get(`${API}${path}`, () => {
    catatan.jumlah += 1;
    return HttpResponse.json(typeof isi === 'function' ? isi() : isi);
  }));
  return catatan;
}

// Handler yang baru membalas setelah `lepas()` dipanggil: untuk memeriksa keadaan memuat.
export function tahan(metode, path, isi) {
  let lepas;
  const gerbang = new Promise((selesai) => { lepas = selesai; });
  server.use(http[metode](`${API}${path}`, async () => {
    await gerbang;
    return HttpResponse.json(typeof isi === 'function' ? isi() : isi);
  }));
  return lepas;
}

// Balasan galat server (bukan 401: itu mengakhiri sesi).
export function galat500(metode, path, detail = 'galat uji') {
  server.use(http[metode](`${API}${path}`, () => HttpResponse.json({ detail }, { status: 500 })));
}

// Handler tulis dengan status/isi bebas (mis. 409) yang tetap mencatat permintaan.
export function rekamStatus(metode, path, status, isi) {
  const dicatat = [];
  server.use(http[metode](`${API}${path}`, async ({ request }) => {
    let badan = null;
    try { badan = await request.clone().json(); } catch { /* tanpa badan */ }
    dicatat.push({ url: new URL(request.url), badan, csrf: request.headers.get('x-csrf-token') });
    return HttpResponse.json(isi, { status });
  }));
  return dicatat;
}

// Handler tulis yang mencatat permintaan (url, badan JSON, token CSRF) dan menjalankan `aksi(badan, params)` untuk
// mengubah keadaan palsu, sehingga muat ulang berikutnya menampilkan hasil simpan. Mengembalikan daftar catatan.
export function tulis(metode, path, aksi = () => ({})) {
  const dicatat = [];
  server.use(http[metode](`${API}${path}`, async ({ request, params }) => {
    let badan = null;
    try { badan = await request.clone().json(); } catch { /* tanpa badan */ }
    dicatat.push({ url: new URL(request.url), badan, csrf: request.headers.get('x-csrf-token') });
    const hasil = await aksi(badan, params);
    return HttpResponse.json(hasil ?? {});
  }));
  return dicatat;
}
