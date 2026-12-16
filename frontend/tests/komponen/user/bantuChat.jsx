// Bantu bersama tes chat sisi pengguna: backend palsu (MSW) untuk workspace chat, aliran SSE yang bisa dikendalikan
// tes tahap demi tahap, dan fixture jawaban dengan bentuk yang dibaca komponen. Hanya jaringan yang dipalsukan.
import { expect, vi } from 'vitest';
import { configure, screen, waitFor } from '@testing-library/react';
import { server, http, HttpResponse, API } from '../server.js';
import UserWorkspace from '../../../src/components/User/UserWorkspace';
import { renderDenganRouter } from '../bantu.jsx';

// Workspace chat berat dirender di jsdom dan memuat beberapa permintaan berantai; batas bawaan (5 dtk per tes,
// 1 dtk per penantian) terlalu ketat saat mesin sibuk dan membuat tes goyah, bukan menangkap bug.
vi.setConfig({ testTimeout: 30000 });
configure({ asyncUtilTimeout: 5000 });

export const PENGGUNA = { user_id: 7, username: 'tester03', role: 'user', allowed_branches: ['TST_01'] };
export const CABANG_TST_01 = { code: 'TST_01', name: 'Cabang Satu', company_code: 'PT_A', company_name: 'PT Alfa', source_engine: 'postgresql', connected: true };
export const CABANG_TST_02 = { code: 'TST_02', name: 'Cabang Dua', company_code: 'PT_B', company_name: 'PT Beta', source_engine: 'mysql', connected: true };

const enc = new TextEncoder();
const sse = (ev) => enc.encode(`data: ${JSON.stringify(ev)}\n\n`);

// Aliran SSE yang dikendalikan tes: tiap `kirim` mendorong satu event ke klien saat itu juga, jadi urutan tahap
// bisa diamati tanpa timer nyata. `dibatalkan` menjadi true bila klien menutup koneksi (tombol Berhenti).
export function aliranSse() {
  let kontrol;
  const keadaan = { dibatalkan: false, ditutup: false };
  const stream = new ReadableStream({
    start(c) { kontrol = c; },
    cancel() { keadaan.dibatalkan = true; },
  });
  return {
    stream,
    keadaan,
    // Setelah klien menutup koneksi (Berhenti) controller sudah tertutup: dorongan susulan diabaikan, bukan galat tes.
    kirim(ev) { try { kontrol.enqueue(sse(ev)); } catch { /* koneksi sudah ditutup klien */ } },
    kirimMentah(teks) { try { kontrol.enqueue(enc.encode(teks)); } catch { /* koneksi sudah ditutup klien */ } },
    selesai(jawaban) { this.kirim({ jenis: 'selesai', jawaban }); this.tutup(); },
    galat(ev) { this.kirim({ jenis: 'galat', ...ev }); this.tutup(); },
    // Koneksi putus di tengah aliran: pembaca menerima galat jaringan, bukan akhir aliran yang wajar.
    putus() { try { kontrol.error(new TypeError('network error')); } catch { /* sudah tertutup */ } keadaan.ditutup = true; },
    tutup() { try { kontrol.close(); } catch { /* sudah tertutup */ } keadaan.ditutup = true; },
  };
}

// Pasang semua endpoint yang dipanggil workspace chat. Mengembalikan catatan permintaan untuk diperiksa tes.
//  - `layanan`: balasan /chat/layanan-ai, atau fungsi (urutan panggilan) => balasan
//  - `cabang`: balasan /chat/branches (null = server gagal -> kode cabang dari login dipakai)
//  - `percakapan`: balasan /chat/conversations: satu daftar, peta kode cabang -> daftar, atau fungsi (kode) => daftar
//  - `pesan`: peta id percakapan -> isi balasan /chat/conversations/:id
//  - `stream`: fungsi (badan, indeks) => Response untuk POST /chat/query-stream (atau array berurutan)
//  - `query`: balasan POST /chat/query (jalur cadangan non-stream)
export function pasangBackendChat({ cabang = [CABANG_TST_01], percakapan = [], pesan = {}, stream, query, layanan = { bermasalah: false }, templates = [] } = {}) {
  const catatan = { stream: [], query: [], percakapan: [], layanan: [], pesan: [], logout: [], usage: [], hapus: [], hapusSemua: [] };
  const baca = async (request) => { try { return await request.clone().json(); } catch { return null; } };
  server.use(
    http.get(`${API}/chat/branches`, () => (cabang === null
      ? HttpResponse.json({ detail: 'gagal' }, { status: 500 })
      : HttpResponse.json({ branches: cabang }))),
    http.get(`${API}/chat/runtime-config`, () => HttpResponse.json({ detail: 'tidak ada' }, { status: 404 })),
    http.get(`${API}/chat/layanan-ai`, async ({ request }) => {
      catatan.layanan.push(new URL(request.url).searchParams.get('branch_code'));
      return HttpResponse.json(typeof layanan === 'function' ? await layanan(catatan.layanan.length) : layanan);
    }),
    http.get(`${API}/chat/conversations`, ({ request }) => {
      const kode = new URL(request.url).searchParams.get('branch_code');
      catatan.percakapan.push(kode);
      const daftar = typeof percakapan === 'function' ? percakapan(kode) : Array.isArray(percakapan) ? percakapan : (percakapan[kode] || []);
      return HttpResponse.json(daftar);
    }),
    http.get(`${API}/chat/conversations/:id`, ({ params, request }) => {
      catatan.pesan.push({ id: params.id, before: new URL(request.url).searchParams.get('before_id') });
      const isi = pesan[params.id];
      return isi ? HttpResponse.json(isi) : HttpResponse.json({ detail: 'tidak ada' }, { status: 404 });
    }),
    http.post(`${API}/chat/query-stream`, async ({ request }) => {
      const badan = await baca(request);
      catatan.stream.push({ badan, csrf: request.headers.get('x-csrf-token') });
      const i = catatan.stream.length - 1;
      const pembuat = Array.isArray(stream) ? stream[Math.min(i, stream.length - 1)] : stream;
      if (!pembuat) return HttpResponse.json({ detail: 'stream tidak dipalsukan' }, { status: 500 });
      return pembuat(badan, i);
    }),
    http.post(`${API}/chat/query`, async ({ request }) => {
      const badan = await baca(request);
      catatan.query.push({ badan, csrf: request.headers.get('x-csrf-token') });
      return typeof query === 'function' ? query(badan) : HttpResponse.json(query ?? {});
    }),
    http.get(`${API}/chat/templates`, () => HttpResponse.json({ data: templates, total: templates.length, page: 1, per_page: 10, total_pages: 1 })),
    http.get(`${API}/chat/template-runs`, () => HttpResponse.json([])),
    http.get(`${API}/chat/usage`, ({ request }) => {
      catatan.usage.push(new URL(request.url).searchParams.get('branch_code'));
      return HttpResponse.json({ detail: 'tidak tersedia' }, { status: 500 });
    }),
    http.delete(`${API}/chat/conversations`, ({ request }) => { catatan.hapusSemua.push(new URL(request.url).searchParams.get('branch_code')); return HttpResponse.json({ ok: true }); }),
    http.delete(`${API}/chat/conversations/:id`, ({ params }) => { catatan.hapus.push(params.id); return HttpResponse.json({ ok: true }); }),
    http.post(`${API}/auth/logout`, () => { catatan.logout.push(true); return HttpResponse.json({ ok: true }); }),
  );
  return catatan;
}

// Balasan stream siap pakai.
export const balasanSse = (aliran) => new HttpResponse(aliran.stream, { headers: { 'Content-Type': 'text/event-stream' } });
// Stream yang langsung selesai dengan satu jawaban (setelah beberapa event tahap bila diberikan).
export function streamLangsung(jawaban, tahap = []) {
  return () => {
    const a = aliranSse();
    tahap.forEach((pesan) => a.kirim({ jenis: 'status', pesan }));
    a.selesai(jawaban);
    return balasanSse(a);
  };
}

// Tunggu sampai cabang dan riwayat selesai dimuat. Daftar percakapan diminta setelah efek riwayat menyalakan
// status memuat, jadi kolom yang sudah aktif sesudah permintaan itu tercatat berarti riwayat benar-benar selesai.
export async function tungguCabangSiap(catatan) {
  await waitFor(() => expect(catatan.percakapan.length).toBeGreaterThan(0));
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Pertanyaan analitik' })).toBeEnabled());
}

// Render workspace chat dengan backend palsu. Mengembalikan pengguna userEvent, catatan permintaan, dan onLogout.
export function renderWorkspace({ user = PENGGUNA, onLogout = vi.fn(), ...backend } = {}) {
  const catatan = pasangBackendChat(backend);
  const hasil = renderDenganRouter(<UserWorkspace user={user} onLogout={onLogout} />);
  return { ...hasil, catatan, onLogout };
}

export const kolomPertanyaan = () => screen.getByRole('textbox', { name: 'Pertanyaan analitik' });

// Ketik pertanyaan lalu Enter. Kolom diambil ulang karena pembuatnya diganti saat percakapan berganti.
export async function tanya(pengguna, teks) {
  await pengguna.type(kolomPertanyaan(), `${teks}{Enter}`);
}

// Kirim, ikuti sampai permintaan sampai di backend palsu, lalu kembalikan aliran SSE-nya.
export async function tanyaDenganAliran(pengguna, catatan, aliran, teks) {
  const sebelum = catatan.stream.length;
  await tanya(pengguna, teks);
  await waitFor(() => expect(catatan.stream).toHaveLength(sebelum + 1));
  return aliran;
}

// Setelah jawaban selesai, workspace memuat ulang daftar percakapan dan status layanan. Tes menunggu keduanya
// supaya permintaan susulan tidak jatuh sesudah handler dilepas.
export async function tungguSusulan(catatan, { percakapan, layanan }) {
  await waitFor(() => expect(catatan.percakapan.length).toBeGreaterThanOrEqual(percakapan));
  await waitFor(() => expect(catatan.layanan.length).toBeGreaterThanOrEqual(layanan));
}

// ---------- Fixture jawaban ----------
export const jawabanTabel = (tambahan = {}) => ({
  ringkasan: 'Total penjualan unit tahun 2025 adalah **120 unit** dari tiga dealer.',
  question: 'Berapa total penjualan unit per dealer?',
  columns: ['dealer', 'total_unit'],
  rows: [['Dealer Utara', 50], ['Dealer Selatan', 40], ['Dealer Timur', 30]],
  row_count: 3,
  sql: 'SELECT dealer, SUM(unit) AS total_unit FROM penjualan GROUP BY dealer',
  duration_ms: 1500,
  query_id: 'q-100',
  conversation_id: 55,
  ...tambahan,
});

export const jawabanDuaBlok = () => ({
  ringkasan: 'Dua laporan ditampilkan.',
  is_multi_block: true,
  query_id: 'q-200',
  conversation_id: 56,
  blocks: [
    { id: 'b1', type: 'result', title: 'Penjualan Mobil', columns: ['bulan', 'unit'], rows: [['2025-01', 10], ['2025-02', 12]], row_count: 2, ringkasan: 'Naik tipis.' },
    { id: 'b2', type: 'result', title: 'Jasa Servis Bengkel', columns: ['bulan', 'pkb'], rows: [['2025-01', 30], ['2025-02', 31]], row_count: 2, ringkasan: '' },
  ],
});

export const jawabanKlarifikasi = () => ({
  source: 'clarification',
  status: 'clarification_needed',
  clarification_message: 'Periode mana yang Anda maksud?',
  options: [{ id: 'o1', label: 'Penjualan unit', prompt: 'Penjualan unit' }, { id: 'o2', label: 'Servis bengkel', prompt: 'Servis bengkel' }],
  conversation_id: 57,
});

export const jawabanPercakapan = (tambahan = {}) => ({
  source: 'conversational',
  is_conversational_text: true,
  ringkasan: 'Hasil sebelumnya dihitung dari faktur penjualan yang valid.',
  sql: 'SELECT COUNT(*) FROM faktur WHERE valid',
  conversation_id: 55,
  ...tambahan,
});

// Fixture riwayat percakapan: pesan pengguna lalu jawaban asisten yang tersimpan sebagai string JSON.
const WAKTU = new Date().toISOString();
export const ringkasanPercakapan = (id, title) => ({ id, title, updated_at: WAKTU, created_at: WAKTU });
export function riwayat(id, { pertanyaan = 'Berapa unit terjual?', jawaban = jawabanTabel({ conversation_id: id }), nextBeforeId = null, idAwal = id * 10 } = {}) {
  return {
    messages: [
      { id: idAwal + 1, role: 'user', content: pertanyaan, created_at: WAKTU },
      { id: idAwal + 2, role: 'assistant', content: typeof jawaban === 'string' ? jawaban : JSON.stringify(jawaban), created_at: WAKTU },
    ],
    next_before_id: nextBeforeId,
  };
}

// jsdom belum punya showModal/close pada <dialog>. Jendela (Template, Pemakaian) memakainya untuk membuka diri.
export function pasangDialogJsdom() {
  HTMLDialogElement.prototype.showModal ??= function showModal() { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close ??= function close() { this.removeAttribute('open'); };
}
