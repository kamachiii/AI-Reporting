import { useState } from 'react';
import { Bot, Eye, EyeOff } from 'lucide-react';
import { useLogin } from '../hooks/useSesi';
import { notify } from '../utils/notification';
import { profilTanpaToken, simpanSesi } from '../utils/sesi';
import { pesanGalat } from '../utils/pesanGalat';

export default function LoginModal({ onLoginSuccess }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [tampilPassword, setTampilPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const { masuk } = useLogin();

  const handleLogin = async (e) => {
    e.preventDefault();
    setError('');
    setIsLoading(true);

    try {
      const data = await masuk(username, password);
      simpanSesi(localStorage, data);
      notify.success(`Selamat datang, ${data.username}!`);
      onLoginSuccess(profilTanpaToken(data));
    } catch (err) {
      const msg = pesanGalat(err, 'Login gagal. Periksa username & password.');
      setError(msg);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-canvas px-4">
      <div className="w-full max-w-md bg-surface-card rounded-xl border border-hairline p-8 shadow-mengambang space-y-6">
        <div className="text-center">
          <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl bg-primary/10 text-primary mb-4 border border-primary/20 shadow-kartu">
            <Bot className="w-6 h-6 text-primary" />
          </div>
          <h1 className="font-serif text-3xl text-ink font-normal tracking-tight">
            DMS AI Platform
          </h1>
          <p className="text-muted text-xs mt-1.5 font-sans">
            Asisten Laporan Dealer
          </p>
        </div>

        {error && (
          <div role="alert" className="p-3 bg-danger-50/80 border border-error/20 rounded-md text-error text-xs leading-relaxed">
            {error}
          </div>
        )}

        <form id="login-form" onSubmit={handleLogin} className="space-y-4">
          <div>
            <label htmlFor="login-username" className="block text-xs font-medium text-body-strong mb-1.5">
              Username
            </label>
            <input
              id="login-username"
              name="username"
              type="text"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full h-10 px-3.5 text-sm bg-canvas border border-hairline rounded-md text-ink placeholder:text-muted focus:outline-none focus:border-primary focus:ring-3 focus:ring-primary/15 transition-all font-sans"
              placeholder="Masukkan username Anda…"
              disabled={isLoading}
              required
            />
          </div>
          <div>
            <label htmlFor="login-password" className="block text-xs font-medium text-body-strong mb-1.5">
              Password
            </label>
            <div className="relative">
            <input
              id="login-password"
              name="password"
              type={tampilPassword ? 'text' : 'password'}
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full h-10 pl-3.5 pr-11 text-sm bg-canvas border border-hairline rounded-md text-ink placeholder:text-muted focus:outline-none focus:border-primary focus:ring-3 focus:ring-primary/15 transition-all font-sans"
              placeholder="••••••••"
              disabled={isLoading}
              required
            />
            <button
              type="button"
              onClick={() => setTampilPassword((nilai) => !nilai)}
              aria-pressed={tampilPassword}
              aria-label={tampilPassword ? 'Sembunyikan password' : 'Tampilkan password'}
              title={tampilPassword ? 'Sembunyikan password' : 'Tampilkan password'}
              className="absolute right-0.5 top-0.5 flex size-9 items-center justify-center rounded-md text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-primary/40 cursor-pointer"
            >
              {tampilPassword ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />}
            </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="w-full h-10 px-5 bg-primary hover:bg-primary-active text-on-primary rounded-md text-sm font-medium transition-colors shadow-kartu cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed mt-2"
          >
            {isLoading ? 'Memvalidasi Kredensial…' : 'Masuk ke Platform'}
          </button>
        </form>
      </div>
    </div>
  );
}