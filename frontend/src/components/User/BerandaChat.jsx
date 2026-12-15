import { motion } from 'framer-motion';
import { Car, Wrench, Package, BarChart3, ShieldCheck, ArrowRight } from 'lucide-react';

import { labelCabangChat } from '../../utils/cabangChat';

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

/** Layar sambutan percakapan kosong: status sumber data, judul, dan empat pertanyaan contoh (`onKirim(teks)`). */
export default function BerandaChat({ branchCode, infoCabang, cabangMemuat, isProcessing, onKirim }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="py-6 sm:py-10 space-y-7 select-none"
    >
      {/* Hero Dossier Header */}
      <div className="text-center max-w-xl mx-auto space-y-2.5">
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-surface-card border border-hairline text-xs font-medium text-body">
          <ShieldCheck size={13} className="text-positive-600" />
          <span>{branchCode
            ? `Terhubung ke ${infoCabang ? labelCabangChat(infoCabang) : `Basis Data Dealer (${branchCode})`}`
            : cabangMemuat ? 'Memuat sumber data…'
            : 'Akun ini belum ditugaskan ke cabang untuk chat. Hubungi admin perusahaan.'}</span>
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
            onClick={() => onKirim(item.query)}
            disabled={isProcessing || !branchCode}
            className="group text-left p-5 rounded-lg bg-surface-card border border-hairline hover:border-primary/50 transition-all cursor-pointer flex flex-col justify-between shadow-kartu"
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
    </motion.div>
  );
}
