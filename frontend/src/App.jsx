import { useState, useEffect, lazy, Suspense } from 'react';
import { Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { MotionConfig } from 'framer-motion';
import LoginModal from './components/LoginModal';
import useSesi from './hooks/useSesi';
import { bacaProfilTersimpan, hapusSesi } from './utils/sesi';
import { bolehChat, bolehPanelAdmin, tabPertama } from './utils/aksesAdmin';
import { TAB_ADMIN } from './utils/tabAdmin';
const AdminLayout=lazy(()=>import('./components/Admin/AdminLayout'));
const UserWorkspace=lazy(()=>import('./components/User/UserWorkspace'));
import ErrorBoundary from './components/ErrorBoundary';
import toast, { Toaster } from 'react-hot-toast';

function WorkspaceLoading() {
  return <main className="flex min-h-screen items-center justify-center bg-canvas text-sm text-muted" role="status">Memuat halaman…</main>;
}

function App() {
  const { pathname } = useLocation();
  // Token sesi ada di cookie HttpOnly (review 4.5); localStorage hanya profil tampilan tanpa token.
  const [user,setUser]=useState(()=>bacaProfilTersimpan(localStorage));
  useEffect(()=>{
    if(sessionStorage.getItem('session_expired')) {sessionStorage.removeItem('session_expired');toast.error('Sesi kamu sudah berakhir. Silakan login kembali.');}
  },[]);

  // Segarkan hak admin dari DB setiap kali aplikasi dimuat (lihat useSesi).
  const { keluar } = useSesi(setUser);

  const handleLogin = (userData) => {
    setUser(userData);
  };

  // Tab pertama yang boleh dibuka akun ini. Admin perusahaan tidak boleh masuk
  // dashboard admin sistem, jadi "/admin" harus mengarah ke tab miliknya.
  const beranda = tabPertama(user, TAB_ADMIN)?.path || 'dashboard';

  const handleLogout = () => {
    keluar();
    hapusSesi(localStorage);
    setUser(null);
    toast('Anda telah logout.');
  };

  return (
    <MotionConfig reducedMotion="user">
      <Toaster position="top-right" toastOptions={{
        className: 'app-toast',
        style: { maxWidth: 'min(420px, calc(100vw - 32px))', minWidth: 0,
          overflowWrap: 'anywhere', fontSize: '13px', lineHeight: 1.5,
          background: 'var(--color-canvas)', color: 'var(--color-ink)',
          border: '1px solid var(--color-hairline)' },
        ariaProps: { role: 'status', 'aria-live': 'polite' },
      }} />
      {!user ? (
        <Routes>
          <Route path="*" element={
            <ErrorBoundary resetKeys={[pathname]}>
              <LoginModal onLoginSuccess={handleLogin} />
            </ErrorBoundary>
          } />
        </Routes>
      ) : bolehPanelAdmin(user) ? (
        <Routes>
          <Route path="/admin" element={<Navigate to={`/admin/${beranda}`} replace />} />
          {/* Admin perusahaan/cabang juga pengguna data perusahaannya: chat
              tetap tersedia, cakupannya diputuskan guard chat di server. */}
          {bolehChat(user) && (
            <Route path="/chat" element={
              <ErrorBoundary resetKeys={[pathname]}>
                <Suspense fallback={<WorkspaceLoading />}><UserWorkspace user={user} onLogout={handleLogout} /></Suspense>
              </ErrorBoundary>
            } />
          )}
          <Route path="/" element={<Navigate to={`/admin/${beranda}`} replace />} />
          <Route path="/admin/:tabSlug/*" element={
            <ErrorBoundary resetKeys={[pathname]}>
              <Suspense fallback={<WorkspaceLoading />}><AdminLayout user={user} onLogout={handleLogout} /></Suspense>
            </ErrorBoundary>
          } />
          <Route path="*" element={<Navigate to={`/admin/${beranda}`} replace />} />
        </Routes>
      ) : (
        <Routes>
          <Route path="/" element={<Navigate to="/chat" replace />} />
          <Route path="/chat" element={
            <ErrorBoundary resetKeys={[pathname]}>
              <Suspense fallback={<WorkspaceLoading />}><UserWorkspace user={user} onLogout={handleLogout} /></Suspense>
            </ErrorBoundary>
          } />
          <Route path="*" element={<Navigate to="/chat" replace />} />
        </Routes>
      )}
    </MotionConfig>
  );
}


export default App;
