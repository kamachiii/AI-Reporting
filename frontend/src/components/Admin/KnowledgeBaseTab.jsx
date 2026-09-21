import { useEffect, useState } from 'react';
import { BookOpen, Globe, Database, Inbox, ArrowUp } from 'lucide-react';
import { api } from '../../services/api';
import { notify } from '../../utils/notification';
import TenantKbEditor from './kb/TenantKbEditor';
import GlobalKbManager from './kb/GlobalKbManager';
import MemoryTable from './audit/MemoryTable';
import PromosiTable from './kb/PromosiTable';

/**
 * Halaman "Pengetahuan" — satu atap governance (tanpa kata memory/KB
 * di sudut user): aturan & contoh, jawaban tersimpan, antrean promosi.
 */
const SUB_TABS = [
  { id: 'tenant', label: 'KB per Tenant', icon: BookOpen },
  { id: 'global', label: 'KB Global', icon: Globe },
  { id: 'memori', label: 'Jawaban Tersimpan', icon: Database },
  { id: 'antrean', label: 'Antrean Promosi', icon: Inbox },
];

export default function KnowledgeBaseTab() {
  const [subTab, setSubTab] = useState('tenant'); // tenant|global|memori|antrean
  const [tenants, setTenants] = useState([]);
  const [cabang, setCabang] = useState('');
  const [memuat, setMemuat] = useState(true);
  const [tampilAtas, setTampilAtas] = useState(false);

  useEffect(() => {
    let batal = false;
    api.getTenants()
      .then((data) => {
        if (batal) return;
        const list = Array.isArray(data) ? data : (data?.tenants || []);
        setTenants(list);
        if (list.length > 0) setCabang(list[0].branch_code);
      })
      .catch(() => {
        if (!batal) notify.error('Gagal memuat daftar tenant');
      })
      .finally(() => {
        if (!batal) setMemuat(false);
      });
    return () => {
      batal = true;
    };
  }, []);

  useEffect(() => {
    const saatGulir = () => setTampilAtas(window.scrollY > 600);
    window.addEventListener('scroll', saatGulir, { passive: true });
    return () => window.removeEventListener('scroll', saatGulir);
  }, []);

  const keAtas = () => window.scrollTo({ top: 0, behavior: 'smooth' });

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <div className="flex items-center bg-surface-soft p-0.5 rounded-lg border border-hairline overflow-x-auto max-w-full">
          {SUB_TABS.map((t) => {
            const Icon = t.icon;
            const aktif = subTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setSubTab(t.id)}
                aria-current={aktif ? 'page' : undefined}
                className={`flex shrink-0 items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md transition-all cursor-pointer ${
                  aktif ? 'bg-primary text-on-primary shadow-xs' : 'text-muted hover:text-ink'
                }`}
              >
                <Icon size={14} />
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      {subTab === 'tenant' && (
        <section className="space-y-3">
          <div className="flex items-center gap-3 flex-wrap">
            <h3 className="font-serif text-lg text-ink">KB per Tenant</h3>
            <select
              value={cabang}
              onChange={(e) => setCabang(e.target.value)}
              disabled={memuat || tenants.length === 0}
              aria-label="Pilih cabang"
              className="h-9 px-2.5 rounded-md bg-white border border-hairline text-ink text-sm font-mono focus:outline-none focus:border-primary disabled:opacity-50"
            >
              {tenants.map((t) => (
                <option key={t.branch_code} value={t.branch_code}>
                  {t.branch_code}
                </option>
              ))}
            </select>
          </div>
          {memuat ? (
            <div className="bg-white border border-hairline rounded-xl p-6 text-sm text-muted animate-pulse">
              Memuat daftar tenant…
            </div>
          ) : cabang ? (
            <TenantKbEditor key={cabang} branchCode={cabang} />
          ) : (
            <div className="bg-white border border-hairline rounded-xl p-6 text-sm text-muted flex items-center gap-2">
              <BookOpen size={15} />
              Belum ada tenant terhubung. Hubungkan cabang dahulu di menu Database &amp; Tenant.
            </div>
          )}
        </section>
      )}

      {subTab === 'global' && (
        <section className="space-y-3">
          <h3 className="font-serif text-lg text-ink">KB Global</h3>
          <GlobalKbManager />
        </section>
      )}

      {subTab === 'memori' && (
        <section className="space-y-3">
          <h3 className="font-serif text-lg text-ink">Jawaban Tersimpan</h3>
          <MemoryTable />
        </section>
      )}

      {subTab === 'antrean' && (
        <section className="space-y-3">
          <h3 className="font-serif text-lg text-ink">Antrean Promosi</h3>
          <PromosiTable />
        </section>
      )}

      {tampilAtas && (
        <button
          type="button"
          onClick={keAtas}
          title="Kembali ke atas"
          aria-label="Kembali ke atas"
          className="fixed bottom-6 right-6 z-40 w-10 h-10 rounded-full bg-primary text-on-primary shadow-lg hover:bg-primary-active transition-all flex items-center justify-center cursor-pointer"
        >
          <ArrowUp size={17} />
        </button>
      )}
    </div>
  );
}
