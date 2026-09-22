import { useEffect, useRef, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import toast from 'react-hot-toast';
import {
  Loader2, LogOut, Send, Bot, RotateCcw,
  PanelLeftOpen, MessageSquareText,
  Car, Wrench, Package, BarChart3, ShieldCheck, ArrowRight,
  TrendingUp, Compass,
} from 'lucide-react';

import AssistantAnswerCard from './AssistantAnswerCard';
import ClarificationCard from './ClarificationCard';
import ChatHistorySidebar from './ChatHistorySidebar';
import DashboardTab from './Dashboard/DashboardTab';
import { api } from '../../services/api';

// Cabang aktif = penugasan PERTAMA user (App.jsx: user.allowed_branches =
// list kode cabang dari login). Dropdown multi-cabang: nanti, tidak di F4.
const cabangPertama = (u) => (u?.allowed_branches || [])[0] || null;

// Tampilan utama workspace via URL (/chat, /dashboard): filter divisi
// Semua/Unit/Bengkel ada di dalam halaman dashboard, seperti sheet Excel.
// Dashboard DISEMBUNYIKAN sementara (owner minta fokus perbaiki chat dulu) —
// kodenya utuh di ./Dashboard/, aktifkan lagi dengan odkomen baris dashboard.
const VIEWS = [
  { id: 'chat', label: 'Chat Analitik', path: '/chat', icon: MessageSquareText },
  // { id: 'dashboard', label: 'Dashboard', path: '/dashboard', icon: LayoutDashboard },
];

// Rekomendasi kueri analitik awal (Executive Command Deck)
const PROMPT_SUGGESTIONS = [
  {
    category: 'Penjualan Unit',
    icon: Car,
    query: 'Bandingkan tren penjualan unit per bulan tahun ini',
    desc: 'Omzet, unit terjual, dan komparasi bulanan',
  },
  {
    category: 'Layanan Bengkel',
    icon: Wrench,
    query: 'Berapa unit entry WO servis dan mekanik aktif bulan ini?',
    desc: 'Work order, produktivitas SA & teknisi',
  },
  {
    category: 'Suku Cadang & Stok',
    icon: Package,
    query: 'Tampilkan suku cadang dengan stok menipis di gudang',
    desc: 'Inventori part, slow vs fast-moving',
  },
  {
    category: 'Komparasi Kinerja Tahunan',
    icon: BarChart3,
    query: 'Bandingkan performa penjualan unit per tahun',
    desc: 'Perbandingan performa operasional tahun ke tahun',
  },
];

// Tahun berjalan untuk label/kueri cepat (LOW-6) — jangan hardcode tahun.
const tahunIni = new Date().getFullYear();

// Pil Kueri Cepat Operasional (Quick Operational Deck di atas input chat)
const QUICK_OPERATIONAL_DECK = [
  {
    label: `Tren Omzet ${tahunIni}`,
    query: `Bandingkan tren penjualan unit per bulan tahun ${tahunIni}`,
    icon: TrendingUp,
  },
  {
    label: '5 Model Terlaris',
    query: 'Tampilkan 5 model mobil terlaris dengan total penjualan tertinggi',
    icon: Car,
  },
  {
    label: `Pendapatan Bengkel ${tahunIni}`,
    query: `Berapa total pendapatan servis bengkel tahun ${tahunIni}?`,
    icon: Wrench,
  },
  {
    label: 'Suku Cadang Stok Menipis',
    query: 'Tampilkan suku cadang dengan stok menipis di gudang',
    icon: Package,
  },
  {
    label: 'Komparasi Divisi 3S',
    query: 'Bandingkan performa kontribusi omzet antara penjualan unit, servis, dan suku cadang',
    icon: BarChart3,
  },
];

// ID pesan sekuensial untuk pesan baru (riwayat hydrate memakai awalan h-)
let messageSeq = 0;
const nextMessageId = () => {
  messageSeq += 1;
  return `msg-${Date.now()}-${messageSeq}-${Math.random().toString(36).slice(2, 6)}`;
};

/**
 * Pesan error API -> kalimat Indonesia ramah per kode (bentuk detail sesuai
 * routers/chat.py: string untuk sebagian besar kode; OBJEK {message, gate,
 * reason} khusus 422 dari VerifierDitolak).
 */
function pesanErrorChat(error) {
  const status = error?.response?.status;
  const detail = error?.response?.data?.detail;
  if (!status) {
    return 'Tidak dapat terhubung ke server. Periksa koneksi lalu coba lagi.';
  }
  if (status === 422) {
    let sebab = 'verifikasi gagal';
    if (Array.isArray(detail)) {
      sebab = detail.map((d) => d.msg || d.reason || JSON.stringify(d)).join(', ');
    } else if (detail && typeof detail === 'object') {
      sebab = `${detail.gate ?? '-'}: ${detail.reason ?? detail.message ?? '-'}`;
    } else if (typeof detail === 'string') {
      sebab = detail;
    }
    return `Pertanyaan ini tidak dapat dijawab otomatis (${sebab}). `
      + 'Coba ubah kalimat pertanyaan.';
  }
  if (status === 502) {
    return 'AI gagal menyusun rencana — coba ulangi atau ubah kalimat pertanyaan.';
  }
  if (status === 503) {
    if (typeof detail === 'string' && detail.includes('Database tenant')) {
      return 'Database cabang sedang tidak tersedia — coba lagi nanti.';
    }
    return 'AI belum dikonfigurasi — hubungi admin.';
  }
  if (status === 504) return 'Query terlalu lama — persempit pertanyaan.';
  if (status === 429) {
    return typeof detail === 'string' ? detail : 'Terlalu sering, tunggu sebentar.';
  }
  if (status === 403) {
    return typeof detail === 'string' ? detail : 'Anda tidak punya akses ke cabang ini.';
  }
  if (status === 409) {
    return typeof detail === 'string' ? detail : 'Cabang belum siap — hubungi administrator.';
  }
  return 'Maaf, terjadi kesalahan saat memproses pertanyaan. Silakan coba lagi.';
}

/**
 * Pesan riwayat dari GET /chat/history -> bentuk pesan UI.
 * Pesan assistant menyimpan objek jawaban sebagai JSON string (lihat
 * chat_pipeline.simpan_pesan) — parse gagal = tampilkan sebagai teks.
 */
function pesanDariHistory(m, idx, allMsgs = []) {
  const id = m.id ? `h-${m.id}` : `h-${idx}-${m.created_at || ''}`;
  if (m.role === 'user') {
    return { id, role: 'user', text: m.content, createdAt: m.created_at };
  }
  let answer = null;
  try {
    const parsed = JSON.parse(m.content);
    if (parsed && (Array.isArray(parsed.rows) || parsed.source === 'clarification' || parsed.status === 'clarification_needed' || parsed.is_conversational_text || parsed.source === 'conversational')) {
      answer = parsed;
    }
  } catch {
    // konten non-JSON (pesan lama/aset lain) — tampilkan apa adanya
  }
  const prevUserMsg = allMsgs && idx > 0 ? allMsgs[idx - 1] : null;
  const questionText = answer?.question || prevUserMsg?.content || prevUserMsg?.text || '';

  if (answer) {
    return { id, role: 'assistant', status: 'done', answer, question: questionText, createdAt: m.created_at };
  }
  return { id, role: 'assistant', status: 'error', text: m.content, createdAt: m.created_at };
}

/**
 * Indikator berpikir cerdas AI selama menunggu respons.
 * Gaya editorial, tenang, berkelas tanpa checklist eksekusi database kaku.
 */
function ThinkingIndicator({ teks }) {
  return (
    <div className="flex items-center gap-3 py-1 px-1.5 text-xs select-none" aria-live="polite">
      <div className="flex items-center gap-1.5">
        <span className="w-2 h-2 rounded-full bg-primary/80 animate-pulse" style={{ animationDuration: '1.2s' }} />
        <span className="w-2 h-2 rounded-full bg-primary/60 animate-pulse" style={{ animationDuration: '1.2s', animationDelay: '0.2s' }} />
        <span className="w-2 h-2 rounded-full bg-primary/40 animate-pulse" style={{ animationDuration: '1.2s', animationDelay: '0.4s' }} />
      </div>
      <span className="text-body font-sans text-xs">{teks || 'Menganalisis pertanyaan dan menyiapkan jawaban…'}</span>
    </div>
  );
}

/** Satu blok pertukaran pesan: pesan user (kanan) atau dossier jawaban (kiri). */
function MessageBubble({
  message, branchCode, feedbackBusy, onAsk, onFeedback,
}) {
  if (message.role === 'user') {
    return (
      <motion.div
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2 }}
        className="flex justify-end py-1.5"
      >
        <div className="max-w-[85%] sm:max-w-[75%] space-y-1">
          <div className="flex items-center justify-end gap-2 text-[11px] text-muted-soft font-medium pr-1">
            <span>Pertanyaan Anda</span>
            {message.createdAt && (
              <span className="font-mono text-[10px] text-muted-soft tabular-nums">
                {new Date(message.createdAt).toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' })}
              </span>
            )}
          </div>
          <div className="px-4 py-3 bg-surface-cream-strong text-ink rounded-lg text-sm leading-relaxed shadow-2xs border border-hairline font-sans">
            {message.text}
          </div>
        </div>
      </motion.div>
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className="py-2 w-full space-y-1.5"
    >
      <div className="flex items-center gap-2 text-[11px] text-muted-soft font-medium pl-0.5">
        <div className="w-5 h-5 rounded-md bg-primary/10 text-primary flex items-center justify-center shrink-0 border border-primary/20">
          <Bot size={13} />
        </div>
        <span className="font-medium text-ink">Intelijen Dealer AI</span>
        <span className="text-hairline">•</span>
        <span className="font-mono text-[10px] text-muted-soft">Core Engine</span>
        {message.createdAt && (
          <span className="font-mono text-[10px] text-muted-soft ml-auto tabular-nums">
            {new Date(message.createdAt).toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' })}
          </span>
        )}
      </div>

      {message.status === 'processing' ? (
        <div className="bg-canvas border border-hairline rounded-lg p-3 shadow-2xs max-w-sm">
          <ThinkingIndicator teks={message.tahap} />
        </div>
      ) : message.status === 'error' ? (
        <div className="max-w-2xl bg-rose-50/80 border border-rose-200 rounded-lg px-4 py-3.5 shadow-2xs text-xs text-rose-900 leading-relaxed space-y-2">
          <div className="font-semibold flex items-center justify-between gap-1.5 text-red-800">
            <span>Pemeriksaan Gagal</span>
            {message.question && onAsk && (
              <button
                type="button"
                onClick={() => onAsk(message.question)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-rose-100 hover:bg-rose-200 text-rose-900 font-medium text-[11px] transition-colors cursor-pointer"
              >
                <RotateCcw size={11} />
                <span>Coba Lagi</span>
              </button>
            )}
          </div>
          <p>{message.text}</p>
        </div>
      ) : message.answer?.source === 'clarification' || message.answer?.status === 'clarification_needed' ? (
        <div className="w-full min-w-0">
          <ClarificationCard
            answer={message.answer}
            onAsk={onAsk}
          />
        </div>
      ) : (
        <div className="w-full min-w-0">
          <AssistantAnswerCard
            answer={message.answer}
            question={message.question}
            branchCode={branchCode}
            createdAt={message.createdAt}
            memoryStatus={message.memoryStatus}
            feedbackBusy={feedbackBusy}
            onAsk={onAsk}
            onConfirm={() => onFeedback(message.id, 'confirm')}
            onReject={() => onFeedback(message.id, 'reject')}
          />
        </div>
      )}
    </motion.div>
  );
}

/**
 * Halaman chat untuk role `user` — tersambung ke Chat API nyata (F4):
 * POST /chat/query + GET /chat/history + confirm/reject SQL memory.
 */
export default function UserWorkspace({ user, onLogout, view = 'chat' }) {
  const branchCode = cabangPertama(user);
  const navigate = useNavigate();
  const tampilan = view === 'dashboard' ? 'dashboard' : 'chat';
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [feedbackBusy, setFeedbackBusy] = useState(null);
  const bottomRef = useRef(null);
  const mainRef = useRef(null);
  const textareaRef = useRef(null);
  const isAtBottomRef = useRef(true);

  const handleScroll = useCallback(() => {
    if (!mainRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = mainRef.current;
    isAtBottomRef.current = scrollHeight - scrollTop - clientHeight < 100;
  }, []);

  useEffect(() => {
    const label = VIEWS.find((v) => v.id === tampilan)?.label || 'Chat';
    document.title = `${label} · DMS AI Platform`;
  }, [tampilan]);

  const loadConversations = useCallback(async (bCode) => {
    if (!bCode) return [];
    try {
      const data = await api.getConversations(bCode);
      const list = Array.isArray(data) ? data : (data?.conversations || []);
      setConversations(list);
      return list;
    } catch {
      return [];
    }
  }, []);

  // Hydrate percakapan cabang ini saat halaman dibuka
  useEffect(() => {
    if (!branchCode) return undefined;
    let batal = false;
    loadConversations(branchCode).then((list) => {
      if (batal || !list || list.length === 0) return;
      // Aktifkan sesi percakapan terbaru jika ada
      const first = list[0];
      setActiveConversationId(first.id);
      api.getConversationMessages(first.id)
        .then((data) => {
          if (!batal) {
            setMessages((data.messages || []).map((m, idx, arr) => pesanDariHistory(m, idx, arr)));
          }
        })
        .catch(() => {
          if (!batal) toast.error('Riwayat percakapan gagal dimuat.');
        });
    });
    return () => {
      batal = true;
    };
  }, [branchCode, loadConversations]);

  // Auto-scroll pintar: HANYA scroll ke bawah jika user berada di dasar percakapan,
  // mencegah "scroll jumping" ketika user sedang membaca ke atas.
  useEffect(() => {
    if (messages.length > 0 && isAtBottomRef.current) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [messages]);

  // Keyboard shortcut: Ctrl+B atau Cmd+B untuk toggle buka/tutup sidebar
  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        setSidebarOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  const handleSelectConversation = async (convId) => {
    if (isProcessing || convId === activeConversationId) return;
    setActiveConversationId(convId);
    try {
      const data = await api.getConversationMessages(convId);
      setMessages((data.messages || []).map((m, idx, arr) => pesanDariHistory(m, idx, arr)));
    } catch {
      toast.error('Gagal memuat percakapan yang dipilih.');
    }
  };

  const handleNewChat = () => {
    if (isProcessing) return;
    setActiveConversationId(null);
    setMessages([]);
  };

  const handleDeleteConversation = async (convId) => {
    try {
      await api.deleteConversation(convId);
      toast.success('Percakapan dihapus.');
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConversationId === convId) {
        handleNewChat();
      }
    } catch {
      toast.error('Gagal menghapus percakapan.');
    }
  };

  const handleClearAllConversations = async () => {
    if (!branchCode) return;
    try {
      await api.clearAllConversations(branchCode);
      toast.success('Semua riwayat percakapan dihapus.');
      setConversations([]);
      handleNewChat();
    } catch {
      toast.error('Gagal membersihkan riwayat.');
    }
  };

  const handleInputChange = (e) => {
    setInput(e.target.value);
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 160)}px`;
    }
  };

  const handleKeyDownInput = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleSend = async (rawText) => {
    const text = typeof rawText === 'string' ? rawText : input;
    const trimmed = text.trim();
    if (!trimmed || isProcessing || !branchCode) return;

    setInput('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
    isAtBottomRef.current = true;
    setTimeout(() => {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }, 50);

    setIsProcessing(true);
    const assistantId = nextMessageId();
    setMessages((prev) => [
      ...prev,
      { id: nextMessageId(), role: 'user', text: trimmed },
      { id: assistantId, role: 'assistant', status: 'processing' },
    ]);

    try {
      // Streaming dulu (napas progresif); gagal stream non-galat -> fallback query biasa.
      // Galat terstruktur dari stream dilempar langsung ke tampilan error.
      let answer;
      try {
        answer = await api.askAssistantStream({
          branchCode,
          question: trimmed,
          conversationId: activeConversationId,
          onEvent: (ev) => {
            if (ev.jenis === 'status' && ev.pesan) {
              const teks = ev.pesan;
              setMessages((prev) => prev.map((m) => (
                m.id === assistantId ? { ...m, tahap: teks } : m
              )));
            }
          },
        });
      } catch (eStream) {
        if (eStream?.response) throw eStream;
        answer = await api.askAssistant(branchCode, trimmed, activeConversationId);
      }
      setMessages((prev) => prev.map((m) => (
        m.id === assistantId
          ? { ...m, status: 'done', answer, question: trimmed, createdAt: new Date().toISOString() }
          : m
      )));
      if (answer.conversation_id) {
        setActiveConversationId(answer.conversation_id);
      }
      loadConversations(branchCode);
    } catch (error) {
      // Bubble error ikut masuk riwayat lokal
      setMessages((prev) => prev.map((m) => (
        m.id === assistantId
          ? { ...m, status: 'error', text: pesanErrorChat(error) }
          : m
      )));
    } finally {
      setIsProcessing(false);
    }
  };

  /** Tombol "Jawaban benar/salah" -> confirm/reject SQL memory (F4). */
  const handleFeedback = async (messageId, aksi) => {
    const msg = messages.find((m) => m.id === messageId);
    const memoryId = msg?.answer?.memory_id;
    if (!memoryId || !branchCode || feedbackBusy) return;
    setFeedbackBusy(aksi);
    try {
      if (aksi === 'confirm') {
        await api.confirmMemory(branchCode, memoryId);
        toast.success('Jawaban disimpan sebagai memori terverifikasi.');
      } else {
        await api.rejectMemory(branchCode, memoryId);
        toast.success('Jawaban ditandai salah — terima kasih atas koreksinya.');
      }
      // Tombol hilang: memoryStatus terisi -> badge berubah / chip abu.
      setMessages((prev) => prev.map((m) => (
        m.id === messageId
          ? { ...m, memoryStatus: aksi === 'confirm' ? 'confirmed' : 'rejected' }
          : m
      )));
    } catch (error) {
      toast.error(pesanErrorChat(error));
    } finally {
      setFeedbackBusy(null);
    }
  };

  return (
    <div className="h-screen bg-canvas flex flex-col overflow-hidden">
      {/* Header (Top Navigation 64px sesuai DESIGN-claude.md) */}
      <header className="h-16 bg-canvas border-b border-hairline shrink-0 px-4">
        <div className="h-full flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-primary/10 text-primary flex items-center justify-center border border-primary/20 shrink-0 shadow-2xs">
              <Bot size={18} />
            </div>
            <div>
              <h1 className="font-serif text-base sm:text-lg text-ink font-medium tracking-tight leading-none">
                DMS AI Platform
              </h1>
              <p className="text-[11px] text-muted-soft mt-0.5 font-sans">
                Asisten Laporan Dealer
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {branchCode && (
              <div className="hidden sm:inline-flex items-center gap-2 px-3 py-1 rounded-full bg-surface-card border border-hairline text-xs font-medium text-ink">
                <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                <span className="font-mono font-medium">{branchCode}</span>
                <span className="text-hairline text-[10px]">|</span>
                <span className="text-muted text-[11px]">Database Siap</span>
              </div>
            )}

            <div className="h-4 w-[1px] bg-hairline hidden md:block mx-0.5" />

            <span className="hidden md:inline text-xs text-muted-soft font-medium font-mono">{user?.username}</span>

            <button
              onClick={onLogout}
              title="Keluar dari sesi"
              className="h-9 flex items-center gap-1.5 px-2.5 border border-hairline rounded-md text-xs text-muted hover:bg-surface-soft hover:text-ink transition-colors cursor-pointer"
            >
              <LogOut size={13} />
              <span className="hidden sm:inline">Keluar</span>
            </button>
          </div>
        </div>
      </header>

      {/* Navigasi tampilan: tab garis-bawah editorial.
          Disembunyikan otomatis bila cuma 1 tampilan (dashboard off) —
          muncul lagi sendiri saat dashboard diaktifkan. */}
      {VIEWS.length > 1 && (
      <nav className="shrink-0 border-b border-hairline bg-canvas" aria-label="Navigasi workspace">
        <div className="max-w-5xl mx-auto px-4 flex items-center gap-1">
          {VIEWS.map((v) => {
            const Icon = v.icon;
            const aktif = tampilan === v.id;
            return (
              <button
                key={v.id}
                type="button"
                onClick={() => navigate(v.path)}
                aria-current={aktif ? 'page' : undefined}
                className={`relative flex items-center gap-2 px-4 py-3 text-sm font-medium transition-colors cursor-pointer ${
                  aktif ? 'text-ink' : 'text-muted hover:text-ink'
                }`}
              >
                <Icon size={15} className={aktif ? 'text-primary' : 'text-muted-soft'} />
                {v.label}
                {aktif && (
                  <motion.span
                    layoutId="workspace-nav-underline"
                    className="absolute inset-x-3 -bottom-px h-0.5 rounded-full bg-primary"
                    transition={{ type: 'spring', stiffness: 500, damping: 40 }}
                  />
                )}
              </button>
            );
          })}
        </div>
      </nav>
      )}

      {/* Main Container: Sidebar Riwayat (Kiri) + Area Chat (Kanan) / Dashboard */}
      <div className="flex-1 flex overflow-hidden relative">
        {tampilan !== 'chat' && (
          <div className="flex-1 overflow-y-auto">
            <div className="max-w-5xl mx-auto px-4 py-6">
              <DashboardTab branchCode={branchCode} />
            </div>
          </div>
        )}
        {tampilan === 'chat' && (
          <>
        <AnimatePresence initial={false}>
          {sidebarOpen && (
            <ChatHistorySidebar
              conversations={conversations}
              activeId={activeConversationId}
              onSelectConversation={handleSelectConversation}
              onNewChat={handleNewChat}
              onDeleteConversation={handleDeleteConversation}
              onClearAll={handleClearAllConversations}
              isOpen={sidebarOpen}
              onToggleOpen={() => setSidebarOpen(false)}
            />
          )}
        </AnimatePresence>

        <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden relative">
          {/* Floating Edge Handle: Membuka sidebar dari tepi layar tanpa menggeser navbar (Gaya Linear & Cursor) */}
          <AnimatePresence>
            {!sidebarOpen && (
              <motion.button
                initial={{ x: -28, opacity: 0 }}
                animate={{ x: 0, opacity: 1 }}
                exit={{ x: -28, opacity: 0 }}
                transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
                type="button"
                onClick={() => setSidebarOpen(true)}
                title="Buka Riwayat Percakapan (Ctrl+B)"
                aria-label="Buka Riwayat Percakapan"
                className="absolute left-0 top-3 z-30 group flex items-center gap-2 pl-2.5 pr-3 py-1.5 bg-surface-card hover:bg-surface-cream-strong border-y border-r border-hairline rounded-r-lg shadow-xs hover:shadow-sm text-body hover:text-ink transition-colors cursor-pointer select-none"
              >
                <PanelLeftOpen size={14} className="text-primary group-hover:scale-105 transition-transform" />
                <span className="text-xs font-sans font-normal text-body group-hover:text-ink tracking-tight">
                  Riwayat Chat
                </span>
              </motion.button>
            )}
          </AnimatePresence>

          {/* Area percakapan */}
          <main ref={mainRef} onScroll={handleScroll} className="flex-1 overflow-y-auto">
            <div className="max-w-3xl mx-auto px-4 py-6 space-y-4">
              {messages.length === 0 && (
                <motion.div
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.3 }}
                  className="py-6 sm:py-10 space-y-7 select-none"
                >
                  {/* Hero Dossier Header */}
                  <div className="text-center max-w-xl mx-auto space-y-2.5">
                    <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-surface-card border border-hairline text-xs font-medium text-body">
                      <ShieldCheck size={13} className="text-emerald-600" />
                      <span>Terhubung ke Basis Data Dealer ({branchCode || 'Aktif'})</span>
                    </div>
                    <h2 className="font-serif text-3xl sm:text-4xl text-ink font-normal tracking-tight text-balance leading-tight">
                      Eksplorasi Data & Kinerja Dealer
                    </h2>
                    <p className="text-body text-xs sm:text-sm leading-relaxed text-pretty max-w-lg mx-auto font-sans">
                      Analisis performa penjualan unit, operasional servis bengkel, dan ketersediaan stok
                      secara langsung dari database transaksi riil tanpa perlu menyusun SQL manual.
                    </p>
                  </div>

                  {/* Quick Analytical Command Grid (Claude feature-card format) */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-w-2xl mx-auto pt-1">
                    {PROMPT_SUGGESTIONS.map((item, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => handleSend(item.query)}
                        disabled={isProcessing || !branchCode}
                        className="group text-left p-5 rounded-lg bg-surface-card border border-hairline hover:border-primary/50 transition-all cursor-pointer flex flex-col justify-between shadow-2xs"
                      >
                        <div className="flex items-center justify-between mb-1.5">
                          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-ink group-hover:text-primary transition-colors">
                            <item.icon size={14} className="text-primary" />
                            {item.category}
                          </span>
                          <ArrowRight size={13} className="text-muted/40 group-hover:text-primary group-hover:translate-x-0.5 transition-all" />
                        </div>
                        <p className="text-xs text-ink font-sans font-medium mt-1 leading-snug">
                          &ldquo;{item.query}&rdquo;
                        </p>
                        <p className="text-[11px] text-muted mt-1 font-sans">
                          {item.desc}
                        </p>
                      </button>
                    ))}
                  </div>

                  {/* System Telemetry Metadata */}
                  <div className="flex items-center justify-center gap-3 text-[11px] text-muted-soft font-sans pt-3 border-t border-hairline/60 max-w-md mx-auto">
                    <span>Koneksi Cabang Terverifikasi</span>
                    <span>•</span>
                    <span>Akses Read-Only Aman</span>
                    <span>•</span>
                    <span>Siap Menganalisis Data</span>
                  </div>
                </motion.div>
              )}

              {messages.map((m) => (
                <MessageBubble
                  key={m.id}
                  message={m}
                  branchCode={branchCode}
                  feedbackBusy={feedbackBusy}
                  onAsk={handleSend}
                  onFeedback={handleFeedback}
                />
              ))}

              <div ref={bottomRef} />
            </div>
          </main>

          {/* Kolom input console */}
          <footer className="bg-canvas/95 backdrop-blur-xs border-t border-hairline shrink-0">
            <div className="max-w-3xl mx-auto px-4 py-3 space-y-2">
              {/* Quick Operational Dock: Pil Kueri Cepat Siap Klik */}
              <div className="flex items-center gap-1.5 overflow-x-auto pb-1 scrollbar-none">
                <span className="text-[11px] font-mono text-muted uppercase tracking-wider shrink-0 flex items-center gap-1 mr-1">
                  <Compass size={12} className="text-primary" />
                  <span className="hidden sm:inline">Kueri Cepat:</span>
                </span>
                {QUICK_OPERATIONAL_DECK.map((item, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => handleSend(item.query)}
                    disabled={isProcessing || !branchCode}
                    title={item.query}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-surface-card border border-hairline text-body hover:text-ink hover:border-primary/40 hover:bg-surface-soft transition-all whitespace-nowrap shrink-0 cursor-pointer shadow-2xs group disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    <item.icon size={12} className="text-primary group-hover:scale-110 transition-transform shrink-0" />
                    <span>{item.label}</span>
                  </button>
                ))}
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleSend();
                }}
                className="relative flex items-end bg-canvas border border-hairline rounded-md shadow-2xs focus-within:border-primary focus-within:ring-3 focus-within:ring-primary/15 transition-all p-1"
              >
                <textarea
                  ref={textareaRef}
                  id="chat-query"
                  name="chat-query"
                  rows={1}
                  value={input}
                  onChange={handleInputChange}
                  onKeyDown={handleKeyDownInput}
                  disabled={isProcessing || !branchCode}
                  placeholder={
                    !branchCode
                      ? 'Pilih cabang aktif terlebih dahulu…'
                      : isProcessing
                        ? 'Sedang menganalisis basis data dealer…'
                        : `Ajukan pertanyaan analitik untuk cabang ${branchCode}…`
                  }
                  className="flex-1 min-h-[38px] max-h-[160px] pl-3 pr-2 py-2 bg-transparent text-sm text-ink placeholder:text-muted-soft focus:outline-none disabled:opacity-60 font-sans resize-none leading-relaxed"
                  aria-label="Pertanyaan analitik"
                />
                <button
                  type="submit"
                  disabled={isProcessing || !branchCode || !input.trim()}
                  className="p-2 mb-0.5 rounded-md bg-primary hover:bg-primary-active text-on-primary disabled:bg-primary-disabled disabled:text-muted disabled:cursor-not-allowed transition-all active:scale-95 cursor-pointer shadow-2xs shrink-0"
                  title="Kirim Pertanyaan (Enter)"
                  aria-label="Kirim Pertanyaan"
                >
                  {isProcessing ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}
                </button>
              </form>

              <div className="flex items-center justify-between text-[11px] text-muted-soft pt-2 px-1">
                <span className="flex items-center gap-1.5">
                  <ShieldCheck size={12} className="text-emerald-600" />
                  <span>Kueri dieksekusi secara aman dengan verifikasi read-only</span>
                </span>
                <span className="font-mono text-[10px] hidden sm:inline">Enter ↵ kirim · Shift+Enter baris baru</span>
              </div>
            </div>
          </footer>
        </div>
          </>
        )}
      </div>
    </div>
  );
}
