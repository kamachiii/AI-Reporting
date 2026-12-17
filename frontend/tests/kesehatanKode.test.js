// Penjaga kesehatan kode frontend, padanan test_kesehatan_kode.py di backend.
//
// Angka di bawah adalah batas atas hasil ukur 15 Des 2026. Tes gagal bila angka naik. Bila angka turun
// karena perbaikan, turunkan batasnya di berkas ini pada commit yang sama agar tidak naik lagi.
// Panduan lengkap ada di frontend/README.md.
//
// Yang dijaga:
// - baris per berkas: berkas baru paling banyak BATAS_BERKAS_BARU baris; berkas lama yang sudah besar punya
//   batasnya sendiri (jangan dinaikkan, pecah berkasnya);
// - modal hanya lewat ModalFrame (satu-satunya pemilik role="dialog" dan lapisan `fixed inset-0`);
// - dialog bawaan peramban (window.confirm/alert) dilarang, pakai useKonfirmasi dan notify;
// - className inline yang sangat panjang tidak boleh bertambah: pindahkan ke konstanta di utils/adminUi.js
//   atau ke komponen bersama;
// - komponen yang memanggil `api.` langsung tidak boleh bertambah: logika muat data masuk ke hook per fitur.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const AKAR = join(fileURLToPath(new URL('.', import.meta.url)), '..');
const SRC = join(AKAR, 'src');

const BATAS_BERKAS_BARU = 400;

// Berkas yang melewati BATAS_BERKAS_BARU. Sekarang kosong (berkas terbesar 378 baris); bila ada yang melewati, isi di sini
// dengan ukuran saat diukur (hanya boleh turun) dan jadwalkan pemecahannya.
const BATAS_BERKAS_BESAR = {};

const BATAS_CLASSNAME_PANJANG = 44; // jumlah className="..." berisi >= 200 karakter
const BATAS_KOMPONEN_PANGGIL_API = 0; // komponen .jsx yang memuat `api.` atau mengimpor services/api: nol, lewat hook
const PEMILIK_LAPISAN_PENUH = new Set([
  'src/components/Admin/common/ModalFrame.jsx',
  'src/components/Admin/common/MenuAksi.jsx', // lapisan transparan penangkap klik luar menu
]);

// <dialog> bawaan di luar ModalFrame: panel samping, laci, dan wizard besar yang lahir sebelum ModalFrame. Daftar ini hanya
// boleh menyusut. Konfirmasi dan dialog kecil baru memakai ConfirmationDialog / ModalFrame. Memindahkan kelimanya perlu
// diperiksa langsung di peramban (tata letak panel, animasi, fokus), jadi dijadwalkan terpisah.
const DIALOG_BAWAAN_LAMA = new Set([
  'src/components/Admin/common/ModalFrame.jsx', // hanya menyebut <dialog> di komentar

  'src/components/Admin/audit/AuditDialogFrame.jsx',
  'src/components/Admin/kb/TenantKbEntryDialog.jsx',
  'src/components/Admin/tenants/DbConnectionModal.jsx',
  'src/components/User/HistoryDrawer.jsx',
  'src/components/User/WorkspaceModal.jsx',
]);

function kumpulkan(dir, hasil = []) {
  for (const entri of readdirSync(dir, { withFileTypes: true })) {
    const jalur = join(dir, entri.name);
    if (entri.isDirectory()) kumpulkan(jalur, hasil);
    else if (/\.(jsx?|mjs|tsx?)$/.test(entri.name) && !/\.generated\.ts$/.test(entri.name)) hasil.push(jalur); // *.generated.ts: hasil mesin, tidak diukur
  }
  return hasil;
}

const rel = (jalur) => relative(AKAR, jalur).split('\\').join('/');
const berkas = kumpulkan(SRC).map((jalur) => ({ rel: rel(jalur), teks: readFileSync(jalur, 'utf8') }));

test('ukuran berkas: baru <= batas baru, berkas besar tidak bertambah', () => {
  const melanggar = [];
  for (const { rel: nama, teks } of berkas) {
    const baris = teks.split('\n').length;
    const batas = BATAS_BERKAS_BESAR[nama] ?? BATAS_BERKAS_BARU;
    if (baris > batas) melanggar.push(`${nama}: ${baris} baris (batas ${batas})`);
  }
  assert.deepEqual(melanggar, [], 'Pecah berkasnya (komponen, hook, atau util) alih-alih menaikkan batas.');
});

test('daftar berkas besar tidak basi: berkas yang sudah mengecil harus turun dari daftar atau batasnya', () => {
  const ukuran = new Map(berkas.map(({ rel: nama, teks }) => [nama, teks.split('\n').length]));
  const basi = [];
  for (const [nama, batas] of Object.entries(BATAS_BERKAS_BESAR)) {
    const sekarang = ukuran.get(nama);
    if (sekarang === undefined) basi.push(`${nama}: berkas sudah tidak ada, hapus dari daftar`);
    else if (sekarang <= BATAS_BERKAS_BARU) basi.push(`${nama}: kini ${sekarang} baris, hapus dari daftar`);
    else if (sekarang < batas) basi.push(`${nama}: kini ${sekarang} baris, turunkan batas dari ${batas}`);
  }
  assert.deepEqual(basi, []);
});

test('modal hanya lewat ModalFrame', () => {
  const dialog = berkas.filter(({ teks }) => /role="dialog"/.test(teks)).map(({ rel: nama }) => nama);
  assert.deepEqual(dialog, ['src/components/Admin/common/ModalFrame.jsx'], 'Pakai <ModalFrame>, jangan membuat dialog sendiri.');
  const lapisan = berkas.filter(({ teks }) => /fixed inset-0/.test(teks)).map(({ rel: nama }) => nama);
  const asing = lapisan.filter((nama) => !PEMILIK_LAPISAN_PENUH.has(nama));
  assert.deepEqual(asing, [], 'Lapisan layar penuh hanya boleh di ModalFrame dan MenuAksi.');
});

test('elemen <dialog> bawaan tidak bertambah di luar daftar lama', () => {
  const dipakai = berkas.filter(({ teks }) => /<dialog[\s>]/.test(teks)).map(({ rel: nama }) => nama);
  const baru = dipakai.filter((nama) => !DIALOG_BAWAAN_LAMA.has(nama));
  assert.deepEqual(baru, [], 'Pakai <ModalFrame> atau ConfirmationDialog, jangan membuat <dialog> baru.');
  const basi = [...DIALOG_BAWAAN_LAMA].filter((nama) => !dipakai.includes(nama));
  assert.deepEqual(basi, [], 'Berkas ini tidak lagi memakai <dialog>: hapus dari DIALOG_BAWAAN_LAMA.');
});

test('tanpa dialog bawaan peramban', () => {
  const pelanggar = berkas
    .filter(({ teks }) => /window\.(confirm|alert|prompt)\(|(^|[^.\w])(confirm|alert|prompt)\(/m.test(teks))
    .map(({ rel: nama }) => nama);
  assert.deepEqual(pelanggar, [], 'Pakai useKonfirmasi (hooks/useKonfirmasi.jsx) dan notify (utils/notification.js).');
});

test('className inline sangat panjang tidak bertambah', () => {
  let jumlah = 0;
  for (const { teks } of berkas) jumlah += (teks.match(/className="[^"]{200,}"/g) || []).length;
  assert.ok(jumlah <= BATAS_CLASSNAME_PANJANG,
    `${jumlah} className panjang (batas ${BATAS_CLASSNAME_PANJANG}). Pindahkan ke utils/adminUi.js atau komponen bersama.`);
});

test('komponen .jsx tidak memanggil api langsung (hanya hook use*.js)', () => {
  const pemanggil = berkas.filter(({ rel: nama, teks }) => nama.endsWith('.jsx') && (/\bapi\.[a-z]/.test(teks) || /services\/api/.test(teks)));
  assert.ok(pemanggil.length <= BATAS_KOMPONEN_PANGGIL_API,
    `${pemanggil.length} komponen .jsx memanggil api (batas ${BATAS_KOMPONEN_PANGGIL_API}): ${pemanggil.map((b) => b.rel).join(', ')}. Muat data lewat hook use*.js per fitur.`);
});

// ---- Gaya: satu sumber di components/ui/gaya.js, dipakai lewat primitif components/ui ----
const KELAS_INTI_TERLARANG = [
  'min-h-11 items-center justify-center gap-2 whitespace-nowrap rounded-md', // tombol utama/sekunder
  'inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md', // tombol kecil
  'rounded-md border border-hairline bg-surface px-2.5 py-2 text-sm text-ink', // kolom isian
  'block text-[11px] font-medium text-muted', // label kolom
  'rounded-lg border px-3 text-xs font-medium', // pil filter
];
const BATAS_SALINAN_KARTU = 73; // 'rounded-xl border border-hairline bg-surface' di luar ui/gaya.js; hanya boleh turun
const BATAS_SALINAN_LENCANA = 2; // 'rounded-full border px-2 py-0.5 text-[11px]' di luar ui/gaya.js
const BATAS_BARIS_TOMBOL_UTAMA_SALINAN = 36; // baris .jsx dengan bg-primary + text-on-primary tertulis langsung (varian satu kali); dihitung per baris agar memecah berkas tidak mengubah angkanya

test('kelas tombol, kolom isian, label, dan pil tidak disalin: pakai Tombol/Input/Label/Pil dari components/ui', () => {
  const pelanggar = [];
  for (const { rel: nama, teks } of berkas) {
    if (nama === 'src/components/ui/gaya.js') continue;
    for (const kelas of KELAS_INTI_TERLARANG) if (teks.includes(kelas)) pelanggar.push(`${nama}: ${kelas}`);
  }
  assert.deepEqual(pelanggar, [], 'Gunakan primitif di src/components/ui (Tombol, Input, Select, Textarea, Label, Pil) atau tambah varian di ui/gaya.js.');
});

test('salinan kartu dan lencana serta tombol utama tertulis langsung tidak bertambah', () => {
  const luar = berkas.filter(({ rel: nama }) => nama !== 'src/components/ui/gaya.js');
  const hitung = (frasa) => luar.reduce((n, { teks }) => n + teks.split(frasa).length - 1, 0);
  assert.ok(hitung('rounded-xl border border-hairline bg-surface') <= BATAS_SALINAN_KARTU, 'Salinan kelas kartu bertambah: pakai <Kartu> dari components/ui.');
  assert.ok(hitung('rounded-full border px-2 py-0.5 text-[11px]') <= BATAS_SALINAN_LENCANA, 'Salinan kelas lencana bertambah: pakai <Lencana> dari components/ui.');
  const tombol = luar.reduce((n, { rel: nama, teks }) => n + (nama.endsWith('.jsx')
    ? teks.split('\n').filter((baris) => baris.includes('bg-primary') && baris.includes('text-on-primary')).length : 0), 0);
  assert.ok(tombol <= BATAS_BARIS_TOMBOL_UTAMA_SALINAN, `${tombol} baris menulis gaya tombol utama langsung (batas ${BATAS_BARIS_TOMBOL_UTAMA_SALINAN}): pakai <Tombol variasi="utama">.`);
});
