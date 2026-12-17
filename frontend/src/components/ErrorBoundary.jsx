import { Component } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    console.error('[ErrorBoundary]', error, errorInfo);
    this.props.onError?.(error, errorInfo);
  }

  // Berpindah halaman (resetKeys berubah) membersihkan galat lama: boundary tidak boleh menempel di rute baru.
  componentDidUpdate(prevProps) {
    if (!this.state.hasError) return;
    const lama = prevProps.resetKeys || [];
    const baru = this.props.resetKeys || [];
    if (lama.length !== baru.length || lama.some((nilai, i) => !Object.is(nilai, baru[i]))) {
      this.handleReset();
    }
  }

  handleReset = () => {
    this.setState({ hasError: false, error: null });
  };

  render() {
    if (this.state.hasError) {
      // Pesan teknis hanya untuk pengembangan; pengguna produksi tidak perlu melihat isi galat mentah.
      const message = import.meta.env.DEV
        ? String(this.state.error?.message || this.state.error || 'Unknown error')
        : null;
      return (
        <div role="alert" className="min-h-screen bg-canvas flex items-center justify-center p-6">
          <div className="bg-surface rounded-xl border border-hairline shadow-kartu max-w-md w-full p-8">
            <div className="flex items-center gap-3 mb-4">
              <span className="w-10 h-10 rounded-full bg-error/10 text-error flex items-center justify-center shrink-0">
                <AlertTriangle size={20} />
              </span>
              <h1 className="font-serif text-lg text-ink leading-snug">
                Terjadi kesalahan tak terduga
              </h1>
            </div>
            <p className="text-muted text-sm mb-4">
              Bagian aplikasi gagal ditampilkan. Coba lagi atau muat ulang halaman; bila berulang, hubungi admin.
            </p>
            {message && (
              <pre className="text-xs bg-surface-soft rounded-md p-3 overflow-x-auto text-body whitespace-pre-wrap break-words max-h-32 overflow-y-auto">
                {message}
              </pre>
            )}
            <div className="flex gap-2 mt-6">
              <button
                type="button"
                onClick={this.handleReset}
                className="px-4 py-2 border border-hairline rounded-md text-sm hover:bg-surface-soft transition-colors"
              >
                Coba Lagi
              </button>
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="px-4 py-2 bg-primary text-on-primary rounded-md text-sm hover:bg-primary-active transition-colors flex items-center gap-2"
              >
                <RefreshCw size={14} /> Muat Ulang Halaman
              </button>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

export default ErrorBoundary;
