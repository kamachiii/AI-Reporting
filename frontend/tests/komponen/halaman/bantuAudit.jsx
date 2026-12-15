// Bahan bersama spec halaman Log: polyfill <dialog>, fixture, dan peladen MSW untuk endpoint audit.
import { useLocation, useParams } from 'react-router-dom';
import { API, HttpResponse, http, server } from '../server.js';
import AuditLogPage from '../../../src/components/Admin/AuditLogPage';

// jsdom belum punya showModal/close pada <dialog>; semua panel dan modal Log memakainya.
export function pasangDialog() {
  HTMLDialogElement.prototype.showModal = function showModal() { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function close() {
    if (!this.hasAttribute('open')) return;
    this.removeAttribute('open');
    this.dispatchEvent(new Event('close'));
  };
}

export function Lokasi() {
  const l = useLocation();
  return <p data-testid="lokasi">{l.pathname}{l.search}</p>;
}

// Rute /admin/audit-log/:jenis? seperti di aplikasi: slug jenis diteruskan ke AuditLogPage.
export function HalamanLog() {
  const { jenis } = useParams();
  return <><AuditLogPage jenis={jenis} /><Lokasi /></>;
}

export const OPSI = {
  company_options: [{ code: 'C1', name: 'PT Maju' }],
  branch_options: [{ code: 'BR_01', name: 'Cabang Jakarta', company_code: 'C1' }],
  categories: ['data_query', 'provider_error'],
  providers: ['deepseek'],
};

export const logAktivitas = (id, ubah = {}) => ({
  id, prompt_text: `Berapa penjualan bulan ini? (${id})`, user_name: 'budi', user_id: 5, branch_code: 'BR_01',
  created_at: '2026-12-14T03:00:00Z', status: 'success', result_status: 'success', execution_time_ms: 1234,
  log_category: 'data_query', ai_provider: 'deepseek', ai_model: 'deepseek-v3', generated_sql: 'SELECT 1',
  error_message: null, ai_json_filter: { stage_timing: { total_ms: 1200, llm_ms: 900, llm_call_trace: [{ index: 1 }, { index: 2 }] }, sql_attempts: [{}] },
  ...ubah,
});

export const baris = (n, buat) => Array.from({ length: n }, (_, i) => buat(i + 1));

// Satu peladen untuk semua endpoint audit. Jalur harfiah didaftarkan lebih dulu daripada `/:id` karena
// MSW memakai handler pertama yang cocok. Setiap `*` boleh berupa fungsi ({url,searchParams}) -> Response.
// Mengembalikan daftar parameter query tiap permintaan daftar (per jenis).
export function peladenAudit({ aktivitas, llm, sql, admin, opsi, detail } = {}) {
  const catat = { aktivitas: [], llm: [], sql: [], admin: [], detail: [], opsi: [] };
  const buat = (kunci, balasan, bawaan) => ({ request }) => {
    const url = new URL(request.url);
    catat[kunci].push(url.searchParams);
    return (balasan ?? bawaan)(url.searchParams, url);
  };
  const kosong = () => HttpResponse.json({ data: [], total: 0, page: 1 });
  server.use(
    http.get(`${API}/admin/audit-logs/options`, buat('opsi', opsi, () => HttpResponse.json(OPSI))),
    http.get(`${API}/admin/audit-logs/llm`, buat('llm', llm, kosong)),
    http.get(`${API}/admin/audit-logs/sql`, buat('sql', sql, kosong)),
    http.get(`${API}/admin/audit-logs/admin`, buat('admin', admin, kosong)),
    http.get(`${API}/admin/audit-logs/:id`, ({ params, request }) => {
      catat.detail.push(params.id);
      return (detail ?? (() => HttpResponse.json(logAktivitas(Number(params.id), { insiden: null }))))(params.id, new URL(request.url));
    }),
    http.get(`${API}/admin/audit-logs`, buat('aktivitas', aktivitas, kosong)),
  );
  return catat;
}
