import { lazy, Suspense, useState, useEffect } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { MotionConfig } from 'framer-motion';
import LoginModal from './components/LoginModal';
import ErrorBoundary from './components/ErrorBoundary';
import toast, { Toaster } from 'react-hot-toast';

const AdminLayout = lazy(() => import('./components/Admin/AdminLayout'));
const UserWorkspace = lazy(() => import('./components/User/UserWorkspace'));

function bacaUserTersimpan() {
  const token = localStorage.getItem('access_token');
  const userData = localStorage.getItem('user_data');
  if (!token || !userData) return null;
  try {
    return JSON.parse(userData);
  } catch {
    localStorage.removeItem('access_token');
    localStorage.removeItem('user_data');
    return null;
  }
}

function RouteFallback() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-canvas text-ink" role="status" aria-live="polite">
      Memuat halaman...
    </div>
  );
}

function App() {
  const [user, setUser] = useState(bacaUserTersimpan);

  useEffect(() => {
    // Notifikasi sesi kadaluarsa (di-set oleh interceptor api.js)
    if (sessionStorage.getItem('session_expired')) {
      sessionStorage.removeItem('session_expired');
      toast.error('Sesi kamu sudah berakhir. Silakan login kembali.');
    }
  }, []);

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
      <Toaster position="top-right" />
      <Suspense fallback={<RouteFallback />}>
        {!user ? (
          <Routes>
            <Route path="*" element={
              <ErrorBoundary>
                <LoginModal onLoginSuccess={handleLogin} />
              </ErrorBoundary>
            } />
          </Routes>
        ) : user.role === 'admin' ? (
          <Routes>
            <Route path="/admin" element={<Navigate to="/admin/perusahaan-cabang" replace />} />
            <Route path="/" element={<Navigate to="/admin/perusahaan-cabang" replace />} />
            <Route path="/admin/:tabSlug" element={
              <ErrorBoundary>
                <AdminLayout user={user} onLogout={handleLogout} />
              </ErrorBoundary>
            } />
            <Route path="*" element={<Navigate to="/admin/perusahaan-cabang" replace />} />
          </Routes>
        ) : (
          <Routes>
            <Route path="/" element={<Navigate to="/chat" replace />} />
            <Route path="/chat" element={
              <ErrorBoundary>
                <UserWorkspace user={user} onLogout={handleLogout} view="chat" />
              </ErrorBoundary>
            } />
            {/* Dashboard disembunyikan sementara -> alihkan ke /chat */}
            <Route path="/dashboard" element={<Navigate to="/chat" replace />} />
            <Route path="*" element={<Navigate to="/chat" replace />} />
          </Routes>
        )}
      </Suspense>
    </MotionConfig>
  );
}


export default App;
