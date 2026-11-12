import { useEffect, useRef, useState, useCallback, memo, lazy, Suspense } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import toast from 'react-hot-toast';
import {
  LogOut, Bot, RotateCcw,
  PanelLeftOpen, MessageSquareText,
  Car, Wrench, Package, BarChart3, ShieldCheck, ArrowRight,
  TrendingUp, Compass, LayoutTemplate, Gauge,
} from 'lucide-react';

import AssistantAnswerCard from './AssistantAnswerCard';
import ClarificationCard from './ClarificationCard';
import ChatComposer from './ChatComposer';
import QuestionTemplates from './QuestionTemplates';
import UsageModal from './UsageModal';
import UsageSummary from './UsageSummary';
import { readActiveConversation, saveActiveConversation } from '../../utils/activeConversation';
import ChatHistorySidebar from './ChatHistorySidebar';
import HistoryDrawer from './HistoryDrawer';
const DashboardTab = lazy(() => import('./Dashboard/DashboardTab'));
import { api } from '../../services/api';
import { pesanErrorChat, debugVerifierChat, kategoriErrorChat, failureChat, failureHeading } from '../../utils/errorChat';
import { createHistoryRequestGate } from '../../utils/historyRequestGate';
import { historyFailureMessage } from '../../utils/historyFailure';
import { historyScrollTarget } from '../../utils/historyScroll';
import useResource from '../../hooks/useResource';
import { requireList } from '../../utils/resourceStore';

const EMPTY_CONVERSATIONS = [];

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
    const failure = historyFailureMessage(parsed, id, m.created_at);
    if (failure) return failure;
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
      <span className="text-body font-sans text-xs">{(teks || 'Menganalisis pertanyaan dan menyiapkan jawaban…').replace(/\bVanna(?: SDK)?\b/gi, 'AI')}</span>
    </div>
  );
}

/** Satu blok pertukaran pesan: pesan user (kanan) atau dossier jawaban (kiri). */
const MessageBubble = memo(function MessageBubble({
  message, branchCode, onAsk,
}) {
  // HIGH-5/T-2: panel "Detail Teknis" (gate/reason mentah) khusus verifier 422.
  const [showDebug, setShowDebug] = useState(false);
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
        <span className="font-mono text-[10px] text-muted-soft">
          {message.answer?.metode?.startsWith('vanna_sdk') || message.mode === 'vanna'
            ? 'AI' : 'Core Engine'}
        </span>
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
            <span>{failureHeading(message.failure)}</span>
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
          {message.failure?.audit_id && <p className="font-mono text-[10px] tabular-nums">Referensi pemeriksaan: #{message.failure.audit_id}</p>}
          {message.debugDetail && (
            <div className="pt-0.5">
              <button
                type="button"
                onClick={() => setShowDebug((v) => !v)}
                className="inline-flex items-center gap-1 text-[11px] font-medium text-rose-900/80 hover:text-rose-900 underline underline-offset-2 cursor-pointer transition-colors"
              >
                {showDebug ? 'Sembunyikan Detail Teknis' : 'Detail Teknis'}
              </button>
              {showDebug && (
                <pre className="mt-1.5 overflow-x-auto rounded-md bg-rose-100/70 border border-rose-200 px-2.5 py-2 text-[10.5px] font-mono text-rose-900/90 whitespace-pre-wrap">
                  {JSON.stringify(message.debugDetail, null, 2)}
                </pre>
              )}
            </div>
          )}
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
            onAsk={onAsk}
          />
        </div>
      )}
      {(message.status === 'error' || message.answer?.source === 'clarification') && <UsageSummary usage={message.usage || message.answer?.usage} />}
    </motion.div>
  );
});

/**
 * Halaman chat untuk role `user` — tersambung ke Chat API nyata (F4):
 * POST /chat/query + GET /chat/history + confirm/reject SQL memory.
 */
const reportToolButton = 'flex h-10 sm:h-9 min-w-10 items-center justify-center gap-2 rounded-md border border-primary/25 bg-primary/5 px-2 sm:px-3 text-xs font-medium text-ink hover:bg-primary/10 transition-colors focus-visible:ring-2 focus-visible:ring-primary/40';

export default function UserWorkspace({ user, onLogout, view = 'chat' }) {
  const branchCode = cabangPertama(user);
  const navigate = useNavigate();
  const tampilan = view === 'dashboard' ? 'dashboard' : 'chat';
  const userKey=String(user.user_id || user.id || user.username);
  const loadCatalog = useCallback(async signal => {
    if (!branchCode || !userKey) return [];
    const result = await api.getConversations(branchCode, signal);
    return requireList(Array.isArray(result) ? result : result?.conversations);
  }, [branchCode, userKey]);
  // Restoration owns the first load; an additional automatic load could cancel
  // the promise restoration is waiting for and falsely report missing history.
  const { data: catalog, error: catalogError, loading: catalogLoading, reload: reloadCatalog, updateData: updateCatalog } = useResource(loadCatalog, { autoLoad: false });
  const conversations = catalog || EMPTY_CONVERSATIONS;
  const setConversations = update => updateCatalog(previous => typeof update === 'function' ? update(previous || EMPTY_CONVERSATIONS) : update);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [compact,setCompact]=useState(()=>window.matchMedia('(max-width: 767px)').matches);
  const [sidebarOpen, setSidebarOpen] = useState(()=>!window.matchMedia('(max-width: 767px)').matches);
  useEffect(()=>{
    const media=window.matchMedia('(max-width: 767px)');
    const change=()=>{setCompact(media.matches);setSidebarOpen(!media.matches);};
    media.addEventListener('change',change);
    return ()=>media.removeEventListener('change',change);
  },[]);
  const [messages, setMessages] = useState([]);
  const requestAbort = useRef(null);
  useEffect(()=>()=>requestAbort.current?.abort(),[branchCode]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [templateWorking, setTemplateWorking] = useState(false);
  const [templateOpen,setTemplateOpen] = useState(false);
  const [usageOpen,setUsageOpen] = useState(false);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [historyError,setHistoryError]=useState(false);
  const [historyReload,setHistoryReload]=useState(0);
  const historyGate = useRef(createHistoryRequestGate());
  const bottomRef = useRef(null);
  const mainRef = useRef(null);
  const [historyCursor,setHistoryCursor]=useState(null);
  const [loadingOlder,setLoadingOlder]=useState(false);
  const sendRef=useRef(null);
  const askFromMessage=useCallback(text=>sendRef.current?.(text),[]);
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
    if (!bCode || bCode !== branchCode) return null;
    const snapshot = await reloadCatalog();
    return snapshot.error ? null : snapshot.data;
  }, [branchCode, reloadCatalog]);

  // Restore a choice, including an explicit new chat. Authorization stays server-side.
  useEffect(() => {
    if (!branchCode) return undefined;
    let cancelled=false;
    const gate=historyGate.current, requestId=gate.begin();
    setIsLoadingHistory(true);setHistoryError(false);setLoadingOlder(false);
    setMessages([]);setHistoryCursor(null);
    const choice=readActiveConversation(sessionStorage,userKey,branchCode);
    loadConversations(branchCode).then(async list=>{
      if(cancelled || !gate.isCurrent(requestId)) return;
      if(!list && !choice) {setHistoryError(true);return;}
      const id=choice?.kind==='new'?null:choice?.id || list?.[0]?.id || null;
      setActiveConversationId(id);
      if(!id) return;
      try {
        const data=await api.getConversationMessages(id);
        if(cancelled || !gate.isCurrent(requestId)) return;
        setMessages((data.messages || []).map((m,i,arr)=>pesanDariHistory(m,i,arr)));
        setHistoryCursor(data.next_before_id || null);
        saveActiveConversation(sessionStorage,userKey,branchCode,id);
      } catch(error) {
        if(cancelled || !gate.isCurrent(requestId)) return;
        if([403,404].includes(error?.response?.status)) {
          setActiveConversationId(null);saveActiveConversation(sessionStorage,userKey,branchCode,null);
        }
        else setHistoryError(true);
        toast.error('Riwayat percakapan gagal dimuat.');
      }
    }).finally(()=>{if(!cancelled && gate.finish(requestId)) setIsLoadingHistory(false);});
    return ()=>{cancelled=true;gate.cancel();};
  },[branchCode,userKey,loadConversations,historyReload]);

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
    if (isProcessing || convId === activeConversationId && !historyError) return;
    const gate = historyGate.current;
    const requestId = gate.begin();
    setIsLoadingHistory(true);setHistoryError(false);setLoadingOlder(false);setMessages([]);setHistoryCursor(null);
    setActiveConversationId(convId);
    try {
      const data = await api.getConversationMessages(convId);
      if (gate.isCurrent(requestId)) {
        setMessages((data.messages || []).map((m, idx, arr) => pesanDariHistory(m, idx, arr)));
        setHistoryCursor(data.next_before_id || null);
        saveActiveConversation(sessionStorage,userKey,branchCode,convId);
      }
    } catch {
      if (gate.isCurrent(requestId)) {setHistoryError(true);toast.error('Gagal memuat percakapan yang dipilih.');}
    } finally {
      if (gate.finish(requestId)) setIsLoadingHistory(false);
    }
  };

  const handleNewChat = () => {
    if (isProcessing) return;
    historyGate.current.cancel();
    setIsLoadingHistory(false);
    setHistoryError(false);setLoadingOlder(false);
    setActiveConversationId(null);
    setMessages([]);setHistoryCursor(null);
    saveActiveConversation(sessionStorage,userKey,branchCode,null);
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

  const loadOlder=async()=>{
    if(!historyCursor || loadingOlder || isProcessing) return;
    const id=activeConversationId, revision=historyGate.current.begin();
    const element=mainRef.current, previousHeight=element?.scrollHeight || 0, previousTop=element?.scrollTop || 0;
    setLoadingOlder(true);
    try {
      const data=await api.getConversationMessages(id,historyCursor);
      if(!historyGate.current.isCurrent(revision)) return;
      isAtBottomRef.current=false;
      setMessages(previous=>{
        const seen=new Set(previous.map(m=>m.id));
        return [...(data.messages || []).map((m,i,arr)=>pesanDariHistory(m,i,arr)).filter(m=>!seen.has(m.id)),...previous];
      });
      setHistoryCursor(data.next_before_id || null);
      requestAnimationFrame(()=>{if(element && historyGate.current.isCurrent(revision)) element.scrollTop=historyScrollTarget(previousTop,previousHeight,element.scrollHeight);});
    } catch {toast.error('Pesan sebelumnya gagal dimuat.');}
    finally {if(historyGate.current.finish(revision)) setLoadingOlder(false);}
  };

  const handleSend = useCallback(async (rawText) => {
    const trimmed = typeof rawText==='string'?rawText.trim():'';
    if (!trimmed || isProcessing || templateWorking || historyError || historyGate.current.isPending() || !branchCode) return;

    isAtBottomRef.current = true;
    setTimeout(() => {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }, 50);

    setIsProcessing(true);
    const controller=new AbortController();
    requestAbort.current=controller;
    const assistantId = nextMessageId();
    setMessages((prev) => [
      ...prev,
      { id: nextMessageId(), role: 'user', text: trimmed },
      { id: assistantId, role: 'assistant', status: 'processing', mode: 'vanna' },
    ]);

    try {
      // REST fallback is safe only when SSE is explicitly unsupported.
      // Galat terstruktur dari stream dilempar langsung ke tampilan error.
      let answer;
      try {
        answer = await api.askAssistantStream({
          branchCode,
          question: trimmed,
          conversationId: activeConversationId,
          signal: controller.signal,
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
        if (!eStream?.safeFallback || controller.signal.aborted) throw eStream;
        answer = await api.askAssistant(branchCode, trimmed, activeConversationId, controller.signal);
      }
      if(controller.signal.aborted)return;
      setMessages((prev) => prev.map((m) => (
        m.id === assistantId
          ? { ...m, status: 'done', answer, question: trimmed, createdAt: new Date().toISOString() }
          : m
      )));
      if (answer.conversation_id) {
        setActiveConversationId(answer.conversation_id);
        saveActiveConversation(sessionStorage,userKey,branchCode,answer.conversation_id);
      }
      loadConversations(branchCode);
    } catch (error) {
      if(controller.signal.aborted)return;
      // Bubble error ikut masuk riwayat lokal
      const failedId=error?.response?.data?.conversation_id;
      if(Number.isSafeInteger(failedId) && failedId>0){setActiveConversationId(failedId);saveActiveConversation(sessionStorage,userKey,branchCode,failedId);loadConversations(branchCode);}
      setMessages((prev) => prev.map((m) => (
        m.id === assistantId
          ? { ...m, status: 'error', question:trimmed, text: pesanErrorChat(error),
              errorKind: kategoriErrorChat(error),
              failure:failureChat(error),
              debugDetail: debugVerifierChat(error), usage:error?.response?.data?.usage }
          : m
      )));
    } finally {
      if(requestAbort.current===controller){requestAbort.current=null;setIsProcessing(false);}
    }
  },[isProcessing,templateWorking,historyError,branchCode,activeConversationId,loadConversations,userKey]);
  useEffect(()=>{sendRef.current=handleSend;},[handleSend]);

  return (
    <div className="h-dvh min-h-0 bg-canvas flex flex-col overflow-hidden">
      <QuestionTemplates key={`templates:${userKey}:${branchCode}`} open={templateOpen} onClose={() => setTemplateOpen(false)} branchCode={branchCode} busy={isProcessing} onBusy={setTemplateWorking} onOpenConversation={handleSelectConversation} onRefreshHistory={() => loadConversations(branchCode)} />
      <UsageModal key={`usage:${userKey}:${branchCode}`} open={usageOpen} onClose={() => setUsageOpen(false)} branchCode={branchCode} />
      {/* Header (Top Navigation 64px sesuai DESIGN-claude.md) */}
      <header className="h-14 sm:h-16 bg-canvas border-b border-hairline shrink-0 px-2 sm:px-4">
        <div className="h-full flex items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <button type="button" onClick={()=>setSidebarOpen(true)} aria-label="Buka riwayat percakapan" title="Riwayat percakapan" aria-expanded={sidebarOpen} className="md:hidden h-10 w-10 shrink-0 inline-flex items-center justify-center rounded-md border border-hairline text-primary hover:bg-surface-soft"><PanelLeftOpen size={18}/></button>
            <div className="hidden sm:flex w-8 h-8 rounded-lg bg-primary/10 text-primary items-center justify-center border border-primary/20 shrink-0 shadow-2xs">
              <Bot size={18} />
            </div>
            <div className="min-w-0">
              <h1 className="truncate font-serif text-base sm:text-lg text-ink font-medium tracking-tight leading-none">
                DMS AI Platform
              </h1>
              <p className="hidden sm:block truncate text-[11px] text-muted-soft mt-0.5 font-sans">
                Asisten Laporan Dealer
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1 sm:gap-2">
            <nav aria-label="Alat laporan" className="flex items-center gap-1 sm:gap-2">
              <button type="button" aria-label={templateWorking ? 'Template · berjalan' : 'Template'} title="Template pertanyaan" className={reportToolButton} onClick={() => setTemplateOpen(true)}><LayoutTemplate size={15} aria-hidden="true" /><span className="hidden sm:inline">Template</span>{templateWorking && <span className="h-1.5 w-1.5 rounded-full bg-primary" aria-label="Sedang berjalan" />}</button>
              <button type="button" aria-label="Pemakaian" title="Pemakaian token dan biaya" className={reportToolButton} onClick={() => setUsageOpen(true)}><Gauge size={15} aria-hidden="true" /><span className="hidden sm:inline">Pemakaian</span></button>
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
      <div className="flex-1 min-h-0 flex overflow-hidden relative">
        {tampilan !== 'chat' && (
          <div className="flex-1 overflow-y-auto">
            <div className="max-w-5xl mx-auto px-4 py-6">
              <Suspense fallback={<p role="status" className="text-sm text-muted">Memuat dashboard…</p>}><DashboardTab branchCode={branchCode} /></Suspense>
            </div>
          </div>
        )}
        {tampilan === 'chat' && (
          <>
        <AnimatePresence initial={false}>
          {sidebarOpen && (
            <HistoryDrawer compact={compact} onClose={()=>setSidebarOpen(false)}>
            <ChatHistorySidebar
              conversations={conversations}
              loading={catalogLoading}
              error={!!catalogError}
              onRetry={reloadCatalog}
              activeId={activeConversationId}
              onSelectConversation={id=>{if(compact)setSidebarOpen(false);handleSelectConversation(id);}}
              onNewChat={()=>{if(compact)setSidebarOpen(false);handleNewChat();}}
              onDeleteConversation={handleDeleteConversation}
              onClearAll={handleClearAllConversations}
              isOpen={sidebarOpen}
              onToggleOpen={() => setSidebarOpen(false)}
            />
            </HistoryDrawer>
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
                className="absolute left-0 top-3 z-30 group hidden md:flex items-center gap-2 pl-2.5 pr-3 py-1.5 bg-surface-card hover:bg-surface-cream-strong border-y border-r border-hairline rounded-r-lg shadow-xs hover:shadow-sm text-body hover:text-ink transition-colors cursor-pointer select-none"
              >
                <PanelLeftOpen size={14} className="text-primary group-hover:scale-105 transition-transform" />
                <span className="text-xs font-sans font-normal text-body group-hover:text-ink tracking-tight">
                  Riwayat Chat
                </span>
              </motion.button>
            )}
          </AnimatePresence>

          {/* Area percakapan */}
          <main ref={mainRef} onScroll={handleScroll} className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden overscroll-contain scroll-pt-20">
            <div className="max-w-3xl min-w-0 mx-auto px-3 sm:px-4 py-4 sm:py-6 space-y-4">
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

              {historyCursor && <button type="button" onClick={loadOlder} disabled={loadingOlder || isProcessing || isLoadingHistory} className="text-xs text-primary border border-hairline rounded-md px-3 py-2">{loadingOlder?'Memuat pesan…':'Muat pesan sebelumnya'}</button>}
              {historyError && <div className="text-sm text-body border border-hairline p-3 rounded-md">Riwayat belum berhasil dimuat. <button type="button" className="text-primary underline" onClick={()=>activeConversationId?handleSelectConversation(activeConversationId):setHistoryReload(n=>n+1)}>Muat ulang riwayat</button></div>}
              {messages.map((m) => (
                <MessageBubble
                  key={m.id}
                  message={m}
                  branchCode={branchCode}
                        onAsk={askFromMessage}
                />
              ))}

              <div ref={bottomRef} />
            </div>
          </main>

          {/* Kolom input console */}
          <footer className="bg-canvas/95 backdrop-blur-xs border-t border-hairline shrink-0 pb-[env(safe-area-inset-bottom)]">
            <div className="max-w-3xl min-w-0 mx-auto px-3 sm:px-4 py-2 sm:py-3 space-y-2">
              {/* Quick Operational Dock: Pil Kueri Cepat Siap Klik */}
              <div className="flex items-center gap-1.5 overflow-x-auto sm:flex-wrap sm:overflow-visible pb-1 scrollbar-none">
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

              <ChatComposer key={`${userKey}:${branchCode}:${activeConversationId || 'new'}`} branchCode={branchCode} processing={isProcessing || templateWorking} loading={isLoadingHistory || loadingOlder || historyError} onSend={askFromMessage} />

              <div className="flex items-center justify-between text-[11px] text-muted-soft pt-2 px-1">
                <span className="flex items-center gap-1.5">
                  <ShieldCheck size={12} className="text-emerald-600" />
                  <span><span className="sm:hidden">Akses data baca-saja</span><span className="hidden sm:inline">Kueri dieksekusi secara aman dengan verifikasi read-only</span></span>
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
