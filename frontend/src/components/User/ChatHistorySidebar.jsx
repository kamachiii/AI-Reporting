import { useState, useMemo } from 'react';
import useKonfirmasi from '../../hooks/useKonfirmasi';
import { KerangkaPercakapan } from './KerangkaUser';
import { motion } from 'framer-motion';
import {
  MessageSquare, MessageSquarePlus, Trash2, Search, PanelLeftClose,
  History, Bot, X,
} from 'lucide-react';

function formatWaktuItem(dateStr) {
  if (!dateStr) return '';
  const d = new Date(dateStr);
  const now = new Date();
  const diffDays = Math.floor((now - d) / (1000 * 60 * 60 * 24));

  if (diffDays === 0) {
    return d.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' });
  }
  if (diffDays === 1) return 'Kemarin';
  if (diffDays < 7) {
    return d.toLocaleDateString('id-ID', { weekday: 'short' });
  }
  return d.toLocaleDateString('id-ID', { day: 'numeric', month: 'short' });
}

function formatKelompokWaktu(dateStr) {
  if (!dateStr) return 'Sebelumnya';
  const d = new Date(dateStr);
  const now = new Date();
  const diffDays = Math.floor((now - d) / (1000 * 60 * 60 * 24));

  if (diffDays === 0) return 'Hari Ini';
  if (diffDays === 1) return 'Kemarin';
  if (diffDays <= 7) return '7 Hari Terakhir';
  return 'Lebih Lama';
}

const judulTampil = (conv) => {
  const mentah = (conv?.title || '').replace(/\s+/g, ' ').trim().replace(/[?.!,;:]+$/, '');
  if (mentah.length < 4) return 'Percakapan baru';
  return mentah.charAt(0).toUpperCase() + mentah.slice(1);
};

export default function ChatHistorySidebar({
  conversations = [],
  activeId = null,
  onSelectConversation,
  onNewChat,
  onDeleteConversation,
  onClearAll,
  isOpen = true,
  onToggleOpen,
  loading = false,
  error = false,
  onRetry,
}) {
  const [searchQuery, setSearchQuery] = useState('');
  const [deleteConfirmId, setDeleteConfirmId] = useState(null);
  const { tanya, dialog } = useKonfirmasi();

  const filtered = useMemo(() => {
    if (!searchQuery.trim()) return conversations;
    const q = searchQuery.toLowerCase();
    return conversations.filter((c) => (c.title || '').toLowerCase().includes(q));
  }, [conversations, searchQuery]);

  const grouped = useMemo(() => {
    const groups = {
      'Hari Ini': [],
      Kemarin: [],
      '7 Hari Terakhir': [],
      'Lebih Lama': [],
    };

    filtered.forEach((conv) => {
      const g = formatKelompokWaktu(conv.updated_at || conv.created_at);
      if (groups[g]) {
        groups[g].push(conv);
      } else {
        groups['Lebih Lama'].push(conv);
      }
    });

    return groups;
  }, [filtered]);

  if (!isOpen) {
    return null;
  }

  return (
    <motion.aside
      initial={{ width: 0, opacity: 0 }}
      animate={{ width: 288, opacity: 1 }}
      exit={{ width: 0, opacity: 0 }}
      transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
      className="border-r border-hairline bg-surface-card flex flex-col h-full shrink-0 select-none overflow-hidden"
      aria-label="Riwayat Percakapan"
    >
      <div className="w-72 flex flex-col h-full shrink-0">
        {/* Header Sidebar: Compact & Refined */}
        <div className="h-14 px-3.5 border-b border-hairline/70 flex items-center justify-between bg-surface-card shrink-0">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded-md bg-primary/10 text-primary flex items-center justify-center border border-primary/20 shrink-0">
              <History size={13.5} />
            </div>
            <span className="text-[15px] font-serif font-medium text-ink tracking-tight">
              Arsip Percakapan
            </span>
            {conversations.length > 0 && (
              <span className="text-[10px] font-mono px-1.5 py-0.5 bg-canvas border border-hairline rounded-full text-muted font-medium">
                {conversations.length}
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={onToggleOpen}
            title="Ciutkan Sidebar (Ctrl+B)"
            className="p-1.5 rounded-md text-primary hover:text-primary-active hover:bg-surface-cream-strong transition-colors cursor-pointer"
          >
            <PanelLeftClose size={15} />
          </button>
        </div>

      {/* Action Bar: Sleek New Chat Button & Search */}
      <div className="p-3 border-b border-hairline/60 space-y-2 shrink-0">
        <button
          type="button"
          onClick={onNewChat}
          className="w-full flex items-center justify-between h-9 px-3 rounded-lg bg-canvas hover:bg-surface-cream-strong border border-hairline text-xs font-medium text-ink transition-all shadow-kartu group cursor-pointer hover:border-primary/40"
        >
          <span className="flex items-center gap-2">
            <MessageSquarePlus size={14} className="text-primary group-hover:scale-105 transition-transform" />
            <span>Percakapan Baru</span>
          </span>
          <span className="text-[10px] font-mono text-muted border border-hairline px-1.5 py-0.5 rounded bg-surface-card font-medium">
            +
          </span>
        </button>

        {conversations.length > 0 && (
          <div className="relative">
            <Search size={12} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" />
            <input
              type="text"
              id="search-chat-history"
              name="search-chat-history"
              aria-label="Cari topik percakapan"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Cari topik percakapan…"
              className="w-full h-8 pl-8 pr-7 text-xs bg-canvas/70 hover:bg-canvas focus:bg-canvas border border-hairline rounded-lg text-ink placeholder:text-muted focus:outline-none focus:border-primary focus:ring-2 focus:ring-primary/15 transition-all font-sans font-normal"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                aria-label="Bersihkan pencarian"
                className="absolute right-2 top-1/2 -translate-y-1/2 text-muted hover:text-ink cursor-pointer"
              >
                <X size={12} aria-hidden="true" />
              </button>
            )}
          </div>
        )}
      </div>

      {/* Daftar Sesi Percakapan */}
      <div className="flex-1 overflow-y-auto p-2 space-y-3 text-xs">
        {error && <div role="alert" className="rounded-lg border border-error/20 bg-error/5 p-3 text-xs leading-relaxed"><p>Daftar percakapan belum berhasil dimuat.{conversations.length > 0 ? ' Daftar terakhir tetap ditampilkan.' : ''}</p><button type="button" onClick={onRetry} disabled={loading} className="mt-2 rounded-md border border-hairline bg-surface px-3 py-1.5 font-medium text-primary hover:bg-canvas">Muat ulang daftar</button></div>}
        {loading && conversations.length === 0 ? <KerangkaPercakapan /> : error && conversations.length === 0 ? null : filtered.length === 0 ? (
          <div className="py-12 px-4 text-center space-y-3">
            <div className="w-10 h-10 rounded-xl bg-canvas border border-hairline flex items-center justify-center mx-auto text-primary shadow-kartu">
              <Bot size={20} />
            </div>
            <div className="space-y-1">
              <p className="text-sm font-serif font-medium text-ink">
                {searchQuery ? 'Topik Tidak Ditemukan' : 'Arsip Masih Kosong'}
              </p>
              <p className="text-[11px] text-muted leading-relaxed max-w-[200px] mx-auto font-sans">
                {searchQuery
                  ? `Tidak ada percakapan yang cocok dengan "${searchQuery}".`
                  : 'Setiap analisis data yang Anda tanyakan akan tersimpan rapi di sini per sesi.'}
              </p>
            </div>
          </div>
        ) : (
          Object.entries(grouped).map(([groupName, items]) => {
            if (items.length === 0) return null;
            return (
              <div key={groupName} className="space-y-1">
                <div className="px-2 pt-2 pb-1 text-[11px] font-medium text-muted flex items-center justify-between">
                  <span>{groupName.charAt(0) + groupName.slice(1).toLowerCase()}</span>
                  <span className="font-normal tabular-nums">{items.length}</span>
                </div>
                {items.map((conv) => {
                  const isActive = activeId === conv.id;
                  const isConfirmingDelete = deleteConfirmId === conv.id;
                  const waktuItem = formatWaktuItem(conv.updated_at || conv.created_at);

                  return (
                    <div
                      key={conv.id}
                      className={`group relative flex items-center justify-between rounded-lg px-2.5 py-2 transition-all cursor-pointer ${
                        isActive
                          ? 'bg-surface-cream-strong text-ink font-medium border border-hairline/80 shadow-kartu'
                          : 'text-body hover:text-ink hover:bg-surface-cream-strong/60 border border-transparent font-normal'
                      }`}
                      onClick={event => {if (!event.target.closest('button') && !isConfirmingDelete) onSelectConversation(conv.id);}}
                    >
                      <button type="button" disabled={isConfirmingDelete} aria-current={isActive ? 'true' : undefined}
                        onClick={() => onSelectConversation(conv.id)}
                        className="flex min-w-0 flex-1 items-center gap-2 rounded py-1 pr-1 text-left focus-visible:ring-2 focus-visible:ring-primary/40">
                        {isActive ? (
                          <span className="w-1.5 h-1.5 rounded-full bg-primary shrink-0" />
                        ) : (
                          <MessageSquare size={13} className="shrink-0 text-muted group-hover:text-ink transition-colors" />
                        )}
                        <span className="min-w-0 flex-1">
                          <span
                            className={`block truncate text-xs tracking-tight font-sans ${
                              isActive ? 'font-medium text-ink' : 'font-normal text-body group-hover:text-ink'
                            }`}
                            title={judulTampil(conv)}
                          >
                            {judulTampil(conv)}
                          </span>
                        </span>
                      </button>

                      {/* Right side: Time tag or Delete button */}
                      <div className="shrink-0 flex items-center" onClick={(e) => e.stopPropagation()}>
                        {isConfirmingDelete ? (
                          <div className="flex items-center gap-1 bg-canvas border border-hairline p-0.5 rounded-md shadow-kartu animate-fadeIn">
                            <button
                              type="button"
                              title="Hapus percakapan"
                              onClick={() => {
                                onDeleteConversation(conv.id);
                                setDeleteConfirmId(null);
                              }}
                              className="min-h-8 px-2.5 text-xs bg-alert-600 text-on-danger rounded font-medium hover:bg-alert-700 transition-colors cursor-pointer"
                            >
                              Hapus
                            </button>
                            <button
                              type="button"
                              title="Batal"
                              onClick={() => setDeleteConfirmId(null)}
                              className="min-h-8 px-2.5 text-xs text-muted hover:text-ink rounded transition-colors cursor-pointer"
                            >
                              Batal
                            </button>
                          </div>
                        ) : (
                          <div className="flex items-center gap-1">
                            {waktuItem && (
                              <span className="hidden text-[10px] font-mono text-muted sm:inline group-hover:hidden group-focus-within:hidden tabular-nums">
                                {waktuItem}
                              </span>
                            )}
                            <button
                              type="button"
                              title="Hapus percakapan"
                              aria-label={`Hapus percakapan ${judulTampil(conv)}`}
                              onClick={() => setDeleteConfirmId(conv.id)}
                              className="flex h-8 w-8 items-center justify-center rounded hover:bg-alert-50 hover:text-alert-700 text-muted transition-colors cursor-pointer sm:hidden sm:group-hover:flex sm:group-focus-within:flex"
                            >
                              <Trash2 size={14} aria-hidden="true" />
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            );
          })
        )}
      </div>

      {/* Footer: Hapus Semua Riwayat & Info Sesi */}
      {conversations.length > 0 && (
        <div className="p-3 border-t border-hairline/80 shrink-0 flex items-center justify-between text-[11px] text-muted font-sans">
          <span className="tabular-nums">
            {conversations.length} percakapan tersimpan
          </span>

          <button
            type="button"
            onClick={async () => {
              const ya = await tanya({
                judul: 'Hapus semua riwayat?',
                pesan: `${conversations.length} percakapan di cabang ini akan dihapus permanen dan tidak bisa dikembalikan.`,
                teksYa: 'Hapus semua',
              });
              if (ya) onClearAll();
            }}
            className="inline-flex min-h-8 items-center gap-1 rounded px-1.5 hover:text-alert-700 transition-colors cursor-pointer focus-visible:ring-2 focus-visible:ring-primary/40"
            title="Hapus seluruh riwayat cabang ini"
          >
            <Trash2 size={11} aria-hidden="true" />
            <span>Bersihkan</span>
          </button>
        </div>
      )}
      </div>
      {dialog}
    </motion.aside>
  );
}
