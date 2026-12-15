import { useEffect, useRef, useState, useMemo } from 'react';
import { AnimatePresence } from 'framer-motion';

import QuestionTemplates from './QuestionTemplates';
import UsageModal from './UsageModal';
import BranchPickerModal from './BranchPickerModal';
import ChatHistorySidebar from './ChatHistorySidebar';
import HistoryDrawer from './HistoryDrawer';
import HeaderWorkspace from './HeaderWorkspace';
import TepiRiwayat from './TepiRiwayat';
import AreaPercakapan from './AreaPercakapan';
import FooterChat from './FooterChat';
import useSumberChat from './useSumberChat';
import usePanelRiwayat from './usePanelRiwayat';
import useGulirPercakapan, { useGulirKePesanBaru } from './useGulirPercakapan';
import useSesiRiwayat from './useSesiRiwayat';
import useSesiKirim from './useSesiKirim';
import { useLayananAi } from '../../hooks/useLayananAi';
import { saranTerakhirDariPesan } from '../../utils/pesanChat';

export default function UserWorkspace({ user, onLogout }) {
  const userKey=String(user.user_id || user.id || user.username);
  const { cabangServer, kodeTersedia, branchCode, cabangMemuat, infoCabang, gantiCabang } = useSumberChat(user, userKey);
  const { compact, sidebarOpen, setSidebarOpen } = usePanelRiwayat();
  const [isProcessing, setIsProcessing] = useState(false);
  const [templateWorking, setTemplateWorking] = useState(false);
  const [templateOpen,setTemplateOpen] = useState(false);
  const [usageOpen,setUsageOpen] = useState(false);
  const [cabangOpen,setCabangOpen] = useState(false);
  const gulir = useGulirPercakapan();
  const layanan = useLayananAi(branchCode);
  const requestAbort = useRef(null);
  useEffect(()=>()=>requestAbort.current?.abort(),[branchCode]);

  useEffect(() => {
    document.title = 'Chat Analitik · DMS AI Platform';
  }, []);

  const riwayat = useSesiRiwayat({ userKey, branchCode, isProcessing, gulir });
  const {
    conversations, catalogLoading, catalogError, reloadCatalog, loadConversations, activeConversationId, messages,
    isLoadingHistory, historyError, historyCursor, loadingOlder,
    handleSelectConversation, handleNewChat, handleDeleteConversation, handleClearAllConversations, loadOlder, muatUlangRiwayat,
  } = riwayat;
  useGulirKePesanBaru(gulir, messages);
  const { handleSend, handleStop, askFromMessage } = useSesiKirim({
    userKey, branchCode, riwayat, gulir, layanan, requestAbort, isProcessing, setIsProcessing, templateWorking,
  });
  // Saran hanya di bawah jawaban data terakhir yang lengkap; hilang saat memproses.
  const saranTerakhir = useMemo(() => saranTerakhirDariPesan(messages, isProcessing, branchCode), [messages, isProcessing, branchCode]);

  return (
    <div className="h-dvh min-h-0 bg-canvas flex flex-col overflow-hidden">
      <QuestionTemplates key={`templates:${userKey}:${branchCode}`} open={templateOpen} onClose={() => setTemplateOpen(false)} branchCode={branchCode} busy={isProcessing} onBusy={setTemplateWorking} onOpenConversation={handleSelectConversation} onRefreshHistory={() => loadConversations(branchCode)} />
      <BranchPickerModal open={cabangOpen} onClose={() => setCabangOpen(false)} kodeTersedia={kodeTersedia} cabangServer={cabangServer} aktif={branchCode} onPilih={gantiCabang} />
      <UsageModal key={`usage:${userKey}:${branchCode}`} open={usageOpen} onClose={() => setUsageOpen(false)} branchCode={branchCode} />
      <HeaderWorkspace
        user={user} onLogout={onLogout} sidebarOpen={sidebarOpen} onBukaRiwayat={() => setSidebarOpen(true)}
        kodeTersedia={kodeTersedia} branchCode={branchCode} infoCabang={infoCabang} cabangMemuat={cabangMemuat}
        sibuk={isProcessing || templateWorking} templateWorking={templateWorking}
        onBukaCabang={() => setCabangOpen(true)} onBukaTemplate={() => setTemplateOpen(true)} onBukaPemakaian={() => setUsageOpen(true)}
      />

      {/* Sidebar riwayat (kiri) + area chat (kanan). */}
      <div className="flex-1 min-h-0 flex overflow-hidden relative">
        <AnimatePresence initial={false}>
          {sidebarOpen && (
            <HistoryDrawer compact={compact} onClose={()=>setSidebarOpen(false)}>
            <ChatHistorySidebar
              conversations={conversations}
              loading={catalogLoading || cabangMemuat}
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
          <TepiRiwayat sidebarOpen={sidebarOpen} onBuka={() => setSidebarOpen(true)} />
          <AreaPercakapan
            mainRef={gulir.mainRef} bottomRef={gulir.bottomRef} onScroll={gulir.handleScroll}
            messages={messages} branchCode={branchCode} infoCabang={infoCabang} cabangMemuat={cabangMemuat}
            isProcessing={isProcessing} templateWorking={templateWorking}
            historyCursor={historyCursor} loadingOlder={loadingOlder} isLoadingHistory={isLoadingHistory} onMuatLama={loadOlder}
            historyError={historyError} onMuatUlang={muatUlangRiwayat}
            saranTerakhir={saranTerakhir} onAsk={askFromMessage} onKirimContoh={handleSend}
          />
          <FooterChat
            composerKey={`${userKey}:${branchCode}:${activeConversationId || 'new'}`} branchCode={branchCode}
            sibuk={isProcessing || templateWorking} onStop={isProcessing ? handleStop : undefined}
            loading={cabangMemuat || isLoadingHistory || loadingOlder || historyError}
            onSend={askFromMessage} layananBermasalah={layanan.bermasalah}
          />
        </div>
      </div>
    </div>
  );
}
