export default function KpiCard({ label, nilai, sub, icon: Icon, aksen = 'text-primary bg-primary/10 border-primary/20' }) {
  return (
    <div className="bg-surface-card border border-hairline rounded-lg p-4 shadow-kartu flex items-start gap-3">
      {Icon && (
        <div className={`w-9 h-9 rounded-lg flex items-center justify-center border shrink-0 ${aksen}`}>
          <Icon size={17} />
        </div>
      )}
      <div className="min-w-0">
        <p className="text-[11px] font-medium text-muted uppercase tracking-wide font-sans">{label}</p>
        <p className="text-xl sm:text-2xl font-semibold text-ink tabular-nums leading-tight mt-0.5 truncate" title={nilai}>
          {nilai}
        </p>
        {sub && <p className="text-[11px] text-muted-soft mt-0.5 tabular-nums">{sub}</p>}
      </div>
    </div>
  );
}
