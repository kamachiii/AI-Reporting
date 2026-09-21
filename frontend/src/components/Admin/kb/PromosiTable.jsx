import { useCallback, useEffect, useState } from 'react';
import { Check, X, Search, Inbox } from 'lucide-react';
import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import EmptyState from '../common/EmptyState';
import PaginationBar from '../common/PaginationBar';
import SkeletonTable from '../common/SkeletonTable';
import ConfirmationDialog from '../common/ConfirmationDialog';

const PAGE_SIZE = 15;
const STATUS_LIST = ['', 'diusulkan', 'disetujui', 'ditolak', 'kedaluwarsa'];

const BADGE_STATUS = {
  diusulkan: 'bg-amber-50 text-amber-700 border-amber-200',
  disetujui: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  ditolak: 'bg-rose-50 text-rose-700 border-rose-200',
  kedaluwarsa: 'bg-slate-100 text-slate-600 border-slate-200',
};

/**
 * Antrean Promosi KB (governance penyatuan): pola terkonfirmasi user
 * yang diajukan menjadi contoh KB. Setujui -> verifikasi skema + masuk
 * contoh KB cabang; tolak -> buang + tandai agar tak diajukan ulang.
 */
export default function PromosiTable() {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [cabang, setCabang] = useState('');
  const [status, setStatus] = useState('diusulkan');
  const [aksiId, setAksiId] = useState(null);
  const [aksiJenis, setAksiJenis] = useState(null); // 'setuju' | 'tolak'
  const [sibuk, setSibuk] = useState(false);

  const muat = useCallback(async (hal = page, cab = cabang, st = status) => {
    setLoading(true);
    try {
      const data = await api.getPromosi({
        branch_code: cab.trim() || undefined,
        status: st || undefined,
        limit: PAGE_SIZE,
        offset: (hal - 1) * PAGE_SIZE,
      });
      setItems(Array.isArray(data.items) ? data.items : []);
      setTotal(data.total || 0);
    } catch {
      notify.error('Gagal memuat antrean promosi.');
      setItems([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, [page, cabang, status]);

  useEffect(() => {
    let batal = false;
    Promise.resolve()
      .then(() => api.getPromosi({ status: 'diusulkan', limit: PAGE_SIZE, offset: 0 }))
      .then((data) => {
        if (batal) return;
        setItems(Array.isArray(data.items) ? data.items : []);
        setTotal(data.total || 0);
        setLoading(false);
      })
      .catch(() => {
        if (batal) return;
        notify.error('Gagal memuat antrean promosi.');
        setItems([]);
        setTotal(0);
        setLoading(false);
      });
    return () => {
      batal = true;
    };
  }, []);

  const terapkanFilter = () => {
    setPage(1);
    muat(1, cabang, status);
  };

  const gantiHalaman = (hal) => {
    setPage(hal);
    muat(hal, cabang, status);
  };

  const jalankanAksi = async () => {
    if (!aksiId || !aksiJenis) return;
    setSibuk(true);
    try {
      if (aksiJenis === 'setuju') {
        const r = await api.setujuPromosi(aksiId);
        notify.success(r.message || `Promosi #${aksiId} disetujui.`);
      } else {
        const r = await api.tolakPromosi(aksiId, null);
        notify.success(r.message || `Promosi #${aksiId} ditolak.`);
      }
      setAksiId(null);
      setAksiJenis(null);
      muat(page, cabang, status);
    } catch (e) {
      const detail = e.response?.data?.detail;
      notify.error(typeof detail === 'string' ? detail : (detail?.reason || detail?.message || 'Gagal memproses promosi.'));
    } finally {
      setSibuk(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-4">
      <div className="bg-white border border-hairline rounded-xl p-4 shadow-xs">
        <h3 className="font-serif text-base text-ink">Antrean Promosi</h3>
        <p className="text-xs text-muted mt-0.5">
          Pola jawaban yang dikonfirmasi benar oleh user. Setujui untuk menjadikannya
          contoh KB cabang (lolos verifikasi skema); tolak agar tak diajukan ulang.
          Usulan kedaluwarsa otomatis setelah 30 hari.
        </p>
        <div className="flex items-end gap-2 mt-3 flex-wrap">
          <label className="flex flex-col gap-1 text-xs font-medium text-body">
            Cabang
            <input
              value={cabang}
              onChange={(e) => setCabang(e.target.value)}
              placeholder="mis. TST_02"
              className="h-9 px-2.5 rounded-md bg-white border border-hairline text-ink text-sm font-mono focus:outline-none focus:border-primary"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-body">
            Status
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              className="h-9 px-2.5 rounded-md bg-white border border-hairline text-ink text-sm focus:outline-none focus:border-primary"
            >
              <option value="">Semua</option>
              {STATUS_LIST.filter(Boolean).map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={terapkanFilter}
            disabled={loading}
            className="h-9 px-4 rounded-md bg-primary hover:bg-primary-active text-on-primary text-sm font-medium transition-colors disabled:opacity-50 cursor-pointer inline-flex items-center gap-1.5"
          >
            <Search size={14} />
            Tampilkan
          </button>
        </div>
      </div>

      <div className="bg-white border border-hairline rounded-xl overflow-hidden shadow-xs">
        {loading ? (
          <SkeletonTable />
        ) : items.length === 0 ? (
          <EmptyState
            icon={Inbox}
            title="Antrean kosong"
            description="Belum ada pola yang diajukan untuk filter ini."
          />
        ) : (
          <div className="overflow-x-auto max-h-[62vh]">
            <table className="w-full text-sm">
              <thead className="bg-surface-soft/60">
                <tr className="text-left text-xs uppercase tracking-wide text-muted border-b border-hairline sticky top-0 z-10 bg-surface-soft shadow-xs">
                  <th className="py-2.5 px-3">ID</th>
                  <th className="py-2.5 px-3">Cabang</th>
                  <th className="py-2.5 px-3">Pertanyaan Pola</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {items.map((m) => (
                  <tr key={m.id} className="hover:bg-surface-soft/40">
                    <td className="py-2.5 px-3 font-mono text-xs text-muted">#{m.id}</td>
                    <td className="px-4 py-3 font-mono text-xs text-ink">{m.branch_code}</td>
                    <td className="py-2.5 px-3">
                      <p className="text-xs text-ink" title={m.pertanyaan}>{m.pertanyaan}</p>
                      <pre className="mt-1 p-1.5 bg-slate-900 text-slate-100 rounded text-[11px] font-mono overflow-x-auto max-h-20 whitespace-pre-wrap">
                        {m.sql}
                      </pre>
                    </td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex px-2 py-0.5 rounded-full text-[11px] font-medium border ${BADGE_STATUS[m.status] || BADGE_STATUS.kedaluwarsa}`}>
                        {m.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      {m.status === 'diusulkan' && (
                        <>
                          <button
                            type="button"
                            onClick={() => { setAksiId(m.id); setAksiJenis('setuju'); }}
                            title={`Setujui promosi #${m.id}`}
                            className="p-1.5 rounded-md text-muted hover:text-emerald-700 hover:bg-emerald-50 border border-transparent hover:border-emerald-200 transition-colors cursor-pointer"
                          >
                            <Check size={14} />
                          </button>
                          <button
                            type="button"
                            onClick={() => { setAksiId(m.id); setAksiJenis('tolak'); }}
                            title={`Tolak promosi #${m.id}`}
                            className="p-1.5 rounded-md text-muted hover:text-error hover:bg-rose-50 border border-transparent hover:border-rose-200 transition-colors cursor-pointer"
                          >
                            <X size={14} />
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {!loading && (
          <PaginationBar
            page={page}
            totalPages={totalPages}
            onChange={gantiHalaman}
            totalItems={total}
            pageSize={PAGE_SIZE}
          />
        )}
      </div>

      <ConfirmationDialog
        isOpen={aksiId !== null}
        onClose={() => { if (!sibuk) { setAksiId(null); setAksiJenis(null); } }}
        onConfirm={jalankanAksi}
        title={aksiJenis === 'setuju' ? `Setujui promosi #${aksiId}?` : `Tolak promosi #${aksiId}?`}
        message={aksiJenis === 'setuju'
          ? 'Pola diverifikasi terhadap skema tenant lalu masuk contoh KB cabang.'
          : 'Pola dibuang dan tidak akan diajukan ulang.'}
        confirmText={aksiJenis === 'setuju' ? 'Setujui' : 'Tolak'}
        confirmVariant={aksiJenis === 'setuju' ? 'primary' : 'danger'}
        isLoading={sibuk}
      />
    </div>
  );
}
