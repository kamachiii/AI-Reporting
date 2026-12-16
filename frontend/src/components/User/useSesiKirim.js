import { useCallback, useEffect, useRef } from 'react';
import useKirimPertanyaan from './useKirimPertanyaan';
import { saveActiveConversation, idPercakapanDariEvent } from '../../utils/activeConversation';
import { kegagalanProvider } from '../../utils/layananAi';
import { failureChat } from '../../utils/errorChat';
import { nextMessageId, pesanKirim, tandaiTahap, tandaiSelesai, tandaiGagal, tandaiDihentikan } from '../../utils/pesanChat';

/**
 * Kirim pertanyaan dan hentikan jawaban yang berjalan. `riwayat` adalah hasil useSesiRiwayat, `gulir` hasil
 * useGulirPercakapan, `layanan` hasil useLayananAi. `requestAbort` (ref AbortController permintaan berjalan) dan
 * `isProcessing` dipegang pemanggil karena dipakai juga oleh riwayat dan tampilan.
 * `askFromMessage` stabil (membaca handleSend terbaru lewat ref) untuk gelembung pesan dan komposer.
 */
export default function useSesiKirim({
  userKey, branchCode, riwayat, gulir, layanan, requestAbort, isProcessing, setIsProcessing, templateWorking,
}) {
  const {
    historyError, historyGate, activeConversationId, setActiveConversationId, setMessages, loadConversations,
  } = riwayat;
  const { bottomRef, isAtBottomRef } = gulir;
  const { periksa: periksaLayanan, tandaiBermasalah: tandaiLayananBermasalah } = layanan;
  const { tanyaAsisten } = useKirimPertanyaan();
  const percakapanBerjalan = useRef(null);
  const sendRef = useRef(null);
  const askFromMessage = useCallback(text => sendRef.current?.(text), []);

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
    percakapanBerjalan.current=null;
    const assistantId = nextMessageId();
    setMessages((prev) => [...prev, ...pesanKirim(trimmed, assistantId)]);

    let gagalProvider = false;
    try {
      const answer = await tanyaAsisten({
        branchCode,
        question: trimmed,
        conversationId: activeConversationId,
        signal: controller.signal,
        onEvent: (ev) => {
          const idAwal = idPercakapanDariEvent(ev);
          if (idAwal) percakapanBerjalan.current = idAwal;
          if (ev.jenis === 'status' && ev.pesan) {
            const teks = ev.pesan;
            setMessages((prev) => tandaiTahap(prev, assistantId, teks));
          }
        },
      });
      if(controller.signal.aborted)return;
      setMessages((prev) => tandaiSelesai(prev, assistantId, answer, trimmed));
      if (answer.conversation_id) {
        setActiveConversationId(answer.conversation_id);
        saveActiveConversation(sessionStorage,userKey,branchCode,answer.conversation_id);
      }
      loadConversations(branchCode);
    } catch (error) {
      if(controller.signal.aborted)return;
      if(kegagalanProvider(failureChat(error))){gagalProvider=true;tandaiLayananBermasalah();}
      // Bubble error ikut masuk riwayat lokal
      const failedId=error?.response?.data?.conversation_id;
      if(Number.isSafeInteger(failedId) && failedId>0){setActiveConversationId(failedId);saveActiveConversation(sessionStorage,userKey,branchCode,failedId);loadConversations(branchCode);}
      setMessages((prev) => tandaiGagal(prev, assistantId, trimmed, error));
    } finally {
      if(requestAbort.current===controller){requestAbort.current=null;setIsProcessing(false);}
      // Sesudah kegagalan penyedia, pemeriksaan segera belum bisa menjadi bukti pulih (insiden bisa belum tercatat):
      // peringatan menunggu pemeriksaan berkala atau pertanyaan berikutnya yang berhasil.
      if(!controller.signal.aborted && !gagalProvider)periksaLayanan();
    }
  },[isProcessing,templateWorking,historyError,branchCode,activeConversationId,loadConversations,userKey,periksaLayanan,tandaiLayananBermasalah,tanyaAsisten,
    historyGate,isAtBottomRef,bottomRef,requestAbort,setIsProcessing,setMessages,setActiveConversationId]);
  useEffect(()=>{sendRef.current=handleSend;},[handleSend]);

  // Menutup koneksi stream membuat server membatalkan tugasnya (kerja model berhenti).
  const handleStop = useCallback(() => {
    const controller = requestAbort.current;
    if (!controller) return;
    requestAbort.current = null;
    controller.abort();
    setIsProcessing(false);
    setMessages(tandaiDihentikan);
    // Percakapan sudah dibuat server; "Tanya lagi" harus melanjutkannya, bukan membuat salinan baru.
    const idBerjalan = percakapanBerjalan.current;
    if (idBerjalan) {
      setActiveConversationId(idBerjalan);
      saveActiveConversation(sessionStorage, userKey, branchCode, idBerjalan);
    }
    loadConversations(branchCode);
  }, [branchCode, loadConversations, userKey, requestAbort, setIsProcessing, setMessages, setActiveConversationId]);

  return { handleSend, handleStop, askFromMessage };
}
