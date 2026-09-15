import { useCallback, useEffect, useState } from 'react';
import { ShieldCheck, Save } from 'lucide-react';
import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import EmptyState from './common/EmptyState';
import SkeletonTable from './common/SkeletonTable';

const MODES = ['own', 'all'];

/**
 * Kelola Izin Role (Fase C RBAC): allowed_tables, denied_columns
 * (mendukung pola prefix "untt_*"), dan mode cabang per 7 role bisnis.
 * Perubahan berlaku untuk chat berikutnya tanpa restart.
 */
export default function RolesTab() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [draft, setDraft] = useState({});
  const [menyimpan, setMenyimpan] = useState(null);

  const muat = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.getRoles();
      const rows = Array.isArray(data.items) ? data.items : [];
      setItems(rows);
      const awal = {};
      rows.forEach((r) => {
        awal[r.role] = {
          allowed: (r.allowed_tables || []).join(', '),
          denied: (r.denied_columns || []).join(', '),
          mode: r.allowed_branches_mode || 'own',
        };
      });
      setDraft(awal);
    } catch {
      notify.error('Gagal memuat izin role.');
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { muat(); }, [muat]);

  const ubah = (role, kunci, nilai) => {
    setDraft((d) => ({ ...d, [role]: { ...d[role], [kunci]: nilai } }));
  };

  const simpan = async (role) => {
    const d = draft[role];
    if (!d) return;
    setMenyimpan(role);
    try {
      const payload = {
        allowed_tables: d.allowed.split(',').map((s) => s.trim()).filter(Boolean),
        denied_columns: d.denied.split(',').map((s) => s.trim()).filter(Boolean),
        allowed_branches_mode: d.mode,
      };
      const hasil = await api.updateRole(role, payload);
      notify.success(`Izin role '${role}' tersimpan.`);
      setItems((rows) => rows.map((r) => (r.role === role ? hasil : r)));
    } catch (e) {
      notify.error(e?.response?.data?.detail || `Gagal menyimpan role '${role}'.`);
    } finally {
      setMenyimpan(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="bg-white border border-hairline rounded-xl p-4 shadow-xs">
        <h3 className="font-serif text-base text-ink">Izin Role Bisnis</h3>
        <p className="text-xs text-muted mt-0.5">
          Tabel yang boleh dibaca, kolom yang disembunyikan (format
          <span className="font-mono"> tabel.kolom </span>
          atau pola
          <span className="font-mono"> prefix_* </span>),
          dan mode cabang per role. Berlaku untuk chat berikutnya.
        </p>
      </div>

      <div className="bg-white border border-hairline rounded-xl overflow-hidden shadow-xs">
        {loading ? (
          <SkeletonTable />
        ) : items.length === 0 ? (
          <EmptyState
            icon={ShieldCheck}
            title="Tidak ada role"
            description="Tabel role_permissions kosong — jalankan migrasi 017."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-surface-soft/60">
                <tr className="text-left text-xs uppercase tracking-wider text-muted border-b border-hairline">
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Tabel diizinkan (koma)</th>
                  <th className="px-4 py-3">Kolom ditolak (koma)</th>
                  <th className="px-4 py-3">Cabang</th>
                  <th className="px-4 py-3 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {items.map((r) => (
                  <tr key={r.role} className="hover:bg-surface-soft/40 align-top">
                    <td className="px-4 py-3 font-mono text-xs text-ink whitespace-nowrap">{r.role}</td>
                    <td className="px-4 py-3 min-w-56">
                      <textarea
                        value={draft[r.role]?.allowed || ''}
                        onChange={(e) => ubah(r.role, 'allowed', e.target.value)}
                        rows={2}
                        className="w-full px-2 py-1.5 rounded-md bg-white border border-hairline text-ink text-xs font-mono focus:outline-none focus:border-primary"
                      />
                    </td>
                    <td className="px-4 py-3 min-w-56">
                      <textarea
                        value={draft[r.role]?.denied || ''}
                        onChange={(e) => ubah(r.role, 'denied', e.target.value)}
                        rows={2}
                        placeholder="kosong = tanpa pengecualian"
                        className="w-full px-2 py-1.5 rounded-md bg-white border border-hairline text-ink text-xs font-mono focus:outline-none focus:border-primary"
                      />
                    </td>
                    <td className="px-4 py-3">
                      <select
                        value={draft[r.role]?.mode || 'own'}
                        onChange={(e) => ubah(r.role, 'mode', e.target.value)}
                        className="h-9 px-2 rounded-md bg-white border border-hairline text-ink text-xs focus:outline-none focus:border-primary"
                      >
                        {MODES.map((m) => (
                          <option key={m} value={m}>{m === 'all' ? 'semua cabang' : 'cabang sendiri'}</option>
                        ))}
                      </select>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => simpan(r.role)}
                        disabled={menyimpan === r.role}
                        title={`Simpan izin '${r.role}'`}
                        className="p-1.5 rounded-md text-muted hover:text-emerald-700 hover:bg-emerald-50 border border-transparent hover:border-emerald-200 transition-colors cursor-pointer disabled:opacity-50"
                      >
                        <Save size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
