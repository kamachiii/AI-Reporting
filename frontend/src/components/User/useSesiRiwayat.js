import { useCallback, useEffect, useRef, useState } from 'react';
import toast from 'react-hot-toast';
import useRiwayatPercakapan from './useRiwayatPercakapan';
import useResource from '../../hooks/useResource';
import { requireList } from '../../utils/resourceStore';
import { readActiveConversation, saveActiveConversation } from '../../utils/activeConversation';
import { createHistoryRequestGate } from '../../utils/historyRequestGate';
import { historyScrollTarget } from '../../utils/historyScroll';
import { pesanDariRiwayat, gabungPesanLama } from '../../utils/pesanChat';

const EMPTY_CONVERSATIONS = [];

/**
 * Riwayat percakapan di layar chat: katalog percakapan, percakapan aktif, pesan yang tampil, pemuatan awal per
 * cabang, ganti/hapus/baru, dan "muat pesan sebelumnya". Semua pemuatan pesan lewat `historyGate`
 * (createHistoryRequestGate) supaya respons lama tidak menimpa pilihan yang lebih baru. `gulir` berisi
 * `mainRef` dan `isAtBottomRef` dari useGulirPercakapan; `isProcessing` memblokir aksi yang mengubah percakapan.
 */
export default function useSesiRiwayat({ userKey, branchCode, isProcessing, gulir }) {
  const { mainRef, isAtBottomRef } = gulir;
  const riwayat = useRiwayatPercakapan();
  const loadCatalog = useCallback(async signal => {
    if (!branchCode || !userKey) return [];
    const result = await riwayat.daftar(branchCode, signal);
    return requireList(Array.isArray(result) ? result : result?.conversations);
  }, [branchCode, userKey, riwayat]);
  const { data: catalog, error: catalogError, loading: catalogLoading, reload: reloadCatalog, updateData: updateCatalog } = useResource(loadCatalog, { autoLoad: false });
  const conversations = catalog || EMPTY_CONVERSATIONS;
  const setConversations = update => updateCatalog(previous => typeof update === 'function' ? update(previous || EMPTY_CONVERSATIONS) : update);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [historyError, setHistoryError] = useState(false);
  const [historyReload, setHistoryReload] = useState(0);
  const historyGate = useRef(createHistoryRequestGate());
  const [historyCursor, setHistoryCursor] = useState(null);
  const [loadingOlder, setLoadingOlder] = useState(false);

  const loadConversations = useCallback(async (bCode) => {
    if (!bCode || bCode !== branchCode) return null;
    const snapshot = await reloadCatalog();
    return snapshot.error ? null : snapshot.data;
  }, [branchCode, reloadCatalog]);

  useEffect(() => {
    if (!branchCode) return undefined;
    let cancelled=false;
    const gate=historyGate.current, requestId=gate.begin();
    // Pemuatan awal per cabang menyetel ulang tampilan secara sinkron sebelum respons tiba (perilaku asli).
    // eslint-disable-next-line react-hooks/set-state-in-effect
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
        const data=await riwayat.pesan(id);
        if(cancelled || !gate.isCurrent(requestId)) return;
        setMessages(pesanDariRiwayat(data));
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
  },[branchCode,userKey,loadConversations,historyReload,riwayat]);

  const handleSelectConversation = async (convId) => {
    if (isProcessing || convId === activeConversationId && !historyError) return;
    const gate = historyGate.current;
    const requestId = gate.begin();
    setIsLoadingHistory(true);setHistoryError(false);setLoadingOlder(false);setMessages([]);setHistoryCursor(null);
    setActiveConversationId(convId);
    try {
      const data = await riwayat.pesan(convId);
      if (gate.isCurrent(requestId)) {
        setMessages(pesanDariRiwayat(data));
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
    // Jawaban yang sedang berjalan akan menulis ke percakapan ini: hapus setelah selesai atau dibatalkan.
    if (isProcessing && activeConversationId === convId) {
      toast.error('Tunggu jawaban selesai atau batalkan dulu sebelum menghapus percakapan ini.');
      return;
    }
    try {
      await riwayat.hapus(convId);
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
    if (isProcessing) {
      toast.error('Tunggu jawaban selesai atau batalkan dulu sebelum menghapus semua riwayat.');
      return;
    }
    try {
      await riwayat.hapusSemua(branchCode);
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
      const data=await riwayat.pesan(id,historyCursor);
      if(!historyGate.current.isCurrent(revision)) return;
      isAtBottomRef.current=false;
      setMessages(previous=>gabungPesanLama(previous,data));
      setHistoryCursor(data.next_before_id || null);
      requestAnimationFrame(()=>{if(element && historyGate.current.isCurrent(revision)) element.scrollTop=historyScrollTarget(previousTop,previousHeight,element.scrollHeight);});
    } catch {toast.error('Pesan sebelumnya gagal dimuat.');}
    finally {if(historyGate.current.finish(revision)) setLoadingOlder(false);}
  };

  // Tombol "Muat ulang riwayat": ulangi pemuatan percakapan terpilih, atau pemuatan awal bila belum ada.
  const muatUlangRiwayat = () => (activeConversationId ? handleSelectConversation(activeConversationId) : setHistoryReload(n => n + 1));

  return {
    conversations, catalogLoading, catalogError, reloadCatalog, loadConversations,
    activeConversationId, setActiveConversationId, messages, setMessages,
    isLoadingHistory, historyError, historyCursor, loadingOlder, historyGate,
    handleSelectConversation, handleNewChat, handleDeleteConversation, handleClearAllConversations,
    loadOlder, muatUlangRiwayat,
  };
}
