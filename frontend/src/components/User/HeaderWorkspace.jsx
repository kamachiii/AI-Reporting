import { useNavigate } from 'react-router-dom';
import { LogOut, Bot, PanelLeftOpen, LayoutTemplate, Gauge, LayoutDashboard, Database, ChevronDown } from 'lucide-react';

import { bolehPanelAdmin } from '../../utils/aksesAdmin';
import { labelCabangChat } from '../../utils/cabangChat';

const reportToolButton = 'flex h-10 sm:h-9 min-w-10 items-center justify-center gap-2 rounded-md border border-primary/25 bg-primary/5 px-2 sm:px-3 text-xs font-medium text-ink hover:bg-primary/10 transition-colors focus-visible:ring-2 focus-visible:ring-primary/40';

/**
 * Kepala ruang kerja chat (Top Navigation 64px sesuai DESIGN-claude.md): judul, sumber data, panel admin,
 * template, pemakaian, pengguna, dan keluar. `sibuk` mengunci pergantian sumber data.
 */
export default function HeaderWorkspace({
  user, onLogout, sidebarOpen, onBukaRiwayat, kodeTersedia, branchCode, infoCabang, cabangMemuat,
  sibuk, templateWorking, onBukaCabang, onBukaTemplate, onBukaPemakaian,
}) {
  const navigate = useNavigate();
  return (
      <header className="h-14 sm:h-16 bg-canvas border-b border-hairline shrink-0 px-2 sm:px-4">
        <div className="h-full flex items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <button type="button" onClick={onBukaRiwayat} aria-label="Buka riwayat percakapan" title="Riwayat percakapan" aria-expanded={sidebarOpen} className="md:hidden h-10 w-10 shrink-0 inline-flex items-center justify-center rounded-md border border-hairline text-primary hover:bg-surface-soft"><PanelLeftOpen size={18}/></button>
            <div className="hidden sm:flex w-8 h-8 rounded-lg bg-primary/10 text-primary items-center justify-center border border-primary/20 shrink-0 shadow-kartu">
              <Bot size={18} />
            </div>
            <div className="min-w-0">
              <h1 className="truncate font-serif text-base sm:text-lg text-ink font-medium tracking-tight leading-none">
                {/* Di HP judul dipendekkan: tombol kepala sudah memakan lebar dan judul penuh selalu terpotong. */}
                <span className="sm:hidden">DMS AI</span><span className="hidden sm:inline">DMS AI Platform</span>
              </h1>
              <p className="hidden sm:block truncate text-[11px] text-muted-soft mt-0.5 font-sans">
                Asisten Laporan Dealer
              </p>
            </div>
          </div>

          <div className="flex min-w-0 items-center gap-1 sm:gap-2">
            {kodeTersedia.length > 1 && (
              <button type="button" onClick={onBukaCabang} disabled={sibuk}
                title={infoCabang ? labelCabangChat(infoCabang) : branchCode || ''}
                aria-label={`Sumber data: ${infoCabang ? labelCabangChat(infoCabang) : branchCode || (cabangMemuat ? 'sedang dimuat' : 'belum dipilih')}. Ganti sumber data`}
                className={`${reportToolButton} max-w-48 disabled:opacity-60`}>
                <Database size={15} aria-hidden="true" className="shrink-0" />
                <span className="hidden sm:inline min-w-0 truncate">{infoCabang?.name || branchCode || (cabangMemuat ? 'Memuat…' : '')}</span>
                <ChevronDown size={13} aria-hidden="true" className="hidden sm:inline shrink-0 text-muted" />
              </button>
            )}
            {bolehPanelAdmin(user) && (
              <button type="button" onClick={() => navigate('/admin')} title="Kembali ke panel admin" aria-label="Panel Admin" className={reportToolButton}>
                <LayoutDashboard size={15} aria-hidden="true" /><span className="hidden lg:inline">Panel Admin</span>
              </button>
            )}
            <nav aria-label="Alat laporan" className="flex items-center gap-1 sm:gap-2">
              <button type="button" aria-label={templateWorking ? 'Template · berjalan' : 'Template'} title="Template pertanyaan" className={reportToolButton} onClick={onBukaTemplate}><LayoutTemplate size={15} aria-hidden="true" /><span className="hidden sm:inline">Template</span>{templateWorking && <span className="h-1.5 w-1.5 rounded-full bg-primary" aria-label="Sedang berjalan" />}</button>
              <button type="button" aria-label="Pemakaian" title="Pemakaian token dan biaya" className={reportToolButton} onClick={onBukaPemakaian}><Gauge size={15} aria-hidden="true" /><span className="hidden sm:inline">Pemakaian</span></button>
            </nav>
            <span title={user?.username} className="inline-flex items-center gap-2 rounded-full border border-hairline bg-surface-card px-2 sm:px-3 py-1.5 text-xs font-medium text-ink">
              <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-primary/15 text-[9px] font-semibold text-primary" aria-hidden="true">{user?.username?.slice(0,1).toUpperCase()}</span>
              <span className="hidden sm:inline max-w-28 truncate">{user?.username}</span>
            </span>

            <button
              onClick={onLogout}
              title="Keluar dari sesi"
              aria-label="Keluar dari sesi"
              className="h-10 sm:h-9 min-w-10 flex justify-center items-center gap-1.5 px-2 sm:px-2.5 border border-hairline rounded-md text-xs text-muted hover:bg-surface-soft hover:text-ink transition-colors cursor-pointer"
            >
              <LogOut size={13} />
              <span className="hidden sm:inline">Keluar</span>
            </button>
          </div>
        </div>
      </header>
  );
}
