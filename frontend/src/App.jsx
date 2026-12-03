import { useState, useEffect, lazy, Suspense } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { MotionConfig } from 'framer-motion';
import LoginModal from './components/LoginModal';
import { api } from './services/api';
import { hapusSesi, profilTanpaToken } from './utils/sesi';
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
  const [user,setUser]=useState(()=>{
    const token=localStorage.getItem('access_token'),stored=localStorage.getItem('user_data');
    if (!token || !stored) return null;
    try {
      // Sesi lama menyimpan salinan token di user_data: buang salinan itu saat aplikasi dimuat.
      const profil=profilTanpaToken(JSON.parse(stored));
      localStorage.setItem('user_data',JSON.stringify(profil));
      return profil;
    } catch {hapusSesi(localStorage);return null;}
  });
  useEffect(()=>{
    if(sessionStorage.getItem('session_expired')) {sessionStorage.removeItem('session_expired');toast.error('Sesi kamu sudah berakhir. Silakan login kembali.');}
  },[]);

  // Segarkan hak admin dari DB setiap kali aplikasi dimuat. `user_data` di
  // localStorage adalah keadaan saat login, jadi tanpa ini menu panel tetap
  // mengikuti hak lama setelah akses dicabut. Bila token sudah tidak sah atau
  // akun nonaktif, interceptor 401 menangani logout.
  useEffect(()=>{
    if(!localStorage.getItem('access_token'))return;
    let batal=false;
    api.getMe()
      .then((segar)=>{
        if(batal||!segar)return;
        setUser(segar);
        localStorage.setItem('user_data',JSON.stringify(segar));
      })
      .catch(()=>{/* biarkan sesi berjalan; guard server tetap menolak bila hak sudah hilang */});
    return ()=>{batal=true;};
  },[]);

  const handleLogin = (userData) => {
    setUser(userData);
  };

  // Tab pertama yang boleh dibuka akun ini. Admin perusahaan tidak boleh masuk
  // dashboard admin sistem, jadi "/admin" harus mengarah ke tab miliknya.
  const beranda = tabPertama(user, TAB_ADMIN)?.path || 'dashboard';

  const handleLogout = () => {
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
            <ErrorBoundary>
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
              <ErrorBoundary>
                <Suspense fallback={<WorkspaceLoading />}><UserWorkspace user={user} onLogout={handleLogout} /></Suspense>
              </ErrorBoundary>
            } />
          )}
          <Route path="/" element={<Navigate to={`/admin/${beranda}`} replace />} />
          <Route path="/admin/:tabSlug" element={
            <ErrorBoundary>
              <Suspense fallback={<WorkspaceLoading />}><AdminLayout user={user} onLogout={handleLogout} /></Suspense>
            </ErrorBoundary>
          } />
          <Route path="*" element={<Navigate to={`/admin/${beranda}`} replace />} />
        </Routes>
      ) : (
        <Routes>
          <Route path="/" element={<Navigate to="/chat" replace />} />
          <Route path="/chat" element={
            <ErrorBoundary>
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
