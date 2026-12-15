import { motion, AnimatePresence } from 'framer-motion';
import { PanelLeftOpen } from 'lucide-react';

/** Pegangan di tepi kiri (layar lebar, gaya Linear/Cursor) untuk membuka panel riwayat tanpa menggeser navbar saat panel tertutup. */
export default function TepiRiwayat({ sidebarOpen, onBuka }) {
  return (
    <AnimatePresence>
      {!sidebarOpen && (
        <motion.button
          initial={{ x: -28, opacity: 0 }}
          animate={{ x: 0, opacity: 1 }}
          exit={{ x: -28, opacity: 0 }}
          transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
          type="button"
          onClick={onBuka}
          title="Buka Riwayat Percakapan (Ctrl+B)"
          aria-label="Buka Riwayat Percakapan"
          className="absolute left-0 top-3 z-30 group hidden md:flex items-center gap-2 pl-2.5 pr-3 py-1.5 bg-surface-card hover:bg-surface-cream-strong border-y border-r border-hairline rounded-r-lg shadow-kartu hover:shadow-kartu text-body hover:text-ink transition-colors cursor-pointer select-none"
        >
          <PanelLeftOpen size={14} className="text-primary group-hover:scale-105 transition-transform" />
          <span className="text-xs font-sans font-normal text-body group-hover:text-ink tracking-tight">
            Riwayat Chat
          </span>
        </motion.button>
      )}
    </AnimatePresence>
  );
}
