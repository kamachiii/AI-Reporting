import { useState, useEffect, lazy, Suspense } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { MotionConfig } from 'framer-motion';
import LoginModal from './components/LoginModal';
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
    try {return JSON.parse(stored);} catch {localStorage.removeItem('access_token');localStorage.removeItem('user_data');return null;}
  });
  useEffect(()=>{
    if(sessionStorage.getItem('session_expired')) {sessionStorage.removeItem('session_expired');toast.error('Sesi kamu sudah berakhir. Silakan login kembali.');}
  },[]);

  const handleLogin = (userData) => {
    setUser(userData);
  };

  const handleLogout = () => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('user_data');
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
      ) : (user.role === 'admin' || user.is_platform_admin || user.is_company_admin) ? (
        <Routes>
          <Route path="/admin" element={<Navigate to="/admin/dashboard" replace />} />
          <Route path="/" element={<Navigate to="/admin/dashboard" replace />} />
          <Route path="/admin/:tabSlug" element={
            <ErrorBoundary>
              <Suspense fallback={<WorkspaceLoading />}><AdminLayout user={user} onLogout={handleLogout} /></Suspense>
            </ErrorBoundary>
          } />
          <Route path="*" element={<Navigate to="/admin/dashboard" replace />} />
        </Routes>
      ) : (
        <Routes>
          <Route path="/" element={<Navigate to="/chat" replace />} />
          <Route path="/chat" element={
            <ErrorBoundary>
              <Suspense fallback={<WorkspaceLoading />}><UserWorkspace user={user} onLogout={handleLogout} view="chat" /></Suspense>
            </ErrorBoundary>
          } />
          {/* Dashboard disembunyikan sementara -> alihkan ke /chat */}
          <Route path="/dashboard" element={<Navigate to="/chat" replace />} />
          <Route path="*" element={<Navigate to="/chat" replace />} />
        </Routes>
      )}
    </MotionConfig>
  );
}


export default App;
