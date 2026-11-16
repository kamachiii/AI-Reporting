import { useMemo, useState } from 'react';
import {
  ShieldCheck, Save, RotateCcw, Loader2, Building, Globe,
  CheckCircle2, ChevronDown, ChevronUp, Clock, Copy
} from 'lucide-react';
import { ROLE_METADATA } from './roleConstants';
import TableChipInput from './TableChipInput';
import ColumnChipInput from './ColumnChipInput';

export default function RoleCard({
  roleData,
  draft,
  onDraftChange,
  onSave,
  onReset,
  isSaving,
  allRoles = [],
  isExpanded,
  onToggleExpand,
}) {
  const [internalExpanded, setInternalExpanded] = useState(true);
  const expanded = isExpanded !== undefined ? isExpanded : internalExpanded;
  const toggleExpand = onToggleExpand ? () => onToggleExpand(roleData.role) : () => setInternalExpanded(!internalExpanded);

  const meta = ROLE_METADATA[roleData.role] || {
    title: roleData.role,
    category: 'Role Bisnis',
    desc: 'Pengaturan izin data kueri AI.',
    badgeClass: 'bg-surface-soft text-body border-hairline',
  };

  const currentDraft = useMemo(() => {
    return draft || {
      permission_mode: roleData.permission_mode || 'allow',
      allowed_tables: roleData.allowed_tables || [],
      denied_tables: roleData.denied_tables || [],
      denied_columns: roleData.denied_columns || [],
      allowed_branches_mode: roleData.allowed_branches_mode || 'own',
    };
  }, [draft, roleData]);

  // Deteksi perubahan (dirty state)
  const isDirty = useMemo(() => {
    if ((roleData.permission_mode || 'allow') !== (currentDraft.permission_mode || 'allow')) return true;

    const origTables = [...(roleData.allowed_tables || [])].sort();
    const currTables = [...(currentDraft.allowed_tables || [])].sort();
    if (origTables.length !== currTables.length || origTables.some((t, i) => t !== currTables[i])) {
      return true;
    }

    const origDeniedTables = [...(roleData.denied_tables || [])].sort();
    const currDeniedTables = [...(currentDraft.denied_tables || [])].sort();
    if (origDeniedTables.length !== currDeniedTables.length || origDeniedTables.some((t, i) => t !== currDeniedTables[i])) return true;

    const origDenied = [...(roleData.denied_columns || [])].sort();
    const currDenied = [...(currentDraft.denied_columns || [])].sort();
    if (origDenied.length !== currDenied.length || origDenied.some((c, i) => c !== currDenied[i])) {
      return true;
    }

    if ((roleData.allowed_branches_mode || 'own') !== (currentDraft.allowed_branches_mode || 'own')) {
      return true;
    }

    return false;
  }, [roleData, currentDraft]);

  const formatTimestamp = (iso) => {
    if (!iso) return 'Bawaan migrasi';
    try {
      const d = new Date(iso);
      if (isNaN(d.getTime())) return 'Bawaan migrasi';
      return d.toLocaleDateString('id-ID', {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch {
      return iso;
    }
  };

  // Salin izin dari role lain
  const handleCopyFromRole = (sourceRoleKey) => {
    if (!sourceRoleKey) return;
    const sourceRole = allRoles.find((r) => r.role === sourceRoleKey);
    if (!sourceRole) return;

    onDraftChange(roleData.role, 'permission_mode', sourceRole.permission_mode || 'allow');
    onDraftChange(roleData.role, 'allowed_tables', [...(sourceRole.allowed_tables || [])]);
    onDraftChange(roleData.role, 'denied_tables', [...(sourceRole.denied_tables || [])]);
    onDraftChange(roleData.role, 'denied_columns', [...(sourceRole.denied_columns || [])]);
    onDraftChange(roleData.role, 'allowed_branches_mode', sourceRole.allowed_branches_mode || 'own');
  };

  const otherRoles = useMemo(() => {
    return allRoles.filter((r) => r.role !== roleData.role);
  }, [allRoles, roleData.role]);

  return (
    <div
      className={`bg-white border rounded-xl shadow-kartu transition-colors overflow-hidden ${
        isDirty ? 'border-primary/60 ring-1 ring-primary/20' : 'border-hairline'
      }`}
    >
      {/* Header */}
      <div
        onClick={toggleExpand}
        onKeyDown={(e) => {
          if (e.key === ' ' || e.key === 'Enter') {
            e.preventDefault();
            toggleExpand();
          }
        }}
        role="button"
        tabIndex={0}
        aria-expanded={expanded}
        className={`p-5 flex flex-col xl:flex-row xl:items-center justify-between gap-4 cursor-pointer hover:bg-canvas/60 transition-colors focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none ${
          expanded ? 'border-b border-hairline/60' : ''
        }`}
      >
        <div className="flex items-start md:items-center gap-3.5">
          <div className="p-2.5 rounded-xl bg-surface-soft border border-hairline text-ink shrink-0">
            <ShieldCheck size={20} className="text-primary" aria-hidden="true" />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h4 className="font-serif text-base text-ink font-semibold">{meta.title}</h4>
              <code className="font-mono text-xs px-2 py-0.5 rounded bg-surface-soft text-muted border border-hairline">
                {roleData.role}
              </code>
              <span className={`text-[11px] font-medium px-2.5 py-0.5 rounded-full border ${meta.badgeClass}`}>
                {meta.category}
              </span>
            </div>
            <p className="text-xs text-muted mt-1 max-w-2xl text-pretty">
              {meta.desc}
            </p>
          </div>
        </div>

        {/* Status indicator & Summary chips */}
        <div className="flex items-center gap-3 shrink-0 self-end xl:self-auto">
          {/* Quick Summary Chips when collapsed or at-a-glance */}
          <div className="hidden xl:flex items-center gap-2 text-xs">
            <span className="px-2.5 py-0.5 rounded-md bg-surface-soft border border-hairline font-mono tabular-nums text-muted">
              {(currentDraft.permission_mode || 'allow') === 'unrestricted'
                ? 'Semua tabel'
                : (currentDraft.permission_mode === 'deny'
                  ? `${currentDraft.denied_tables.length} tabel dilarang`
                  : `${currentDraft.allowed_tables.length} tabel`)}
            </span>
            {currentDraft.denied_columns.length > 0 && (
              <span className="px-2.5 py-0.5 rounded-md bg-surface-card border border-hairline font-mono tabular-nums text-body-strong">
                {currentDraft.denied_columns.length} kolom dibatasi
              </span>
            )}
            <span className="px-2 py-0.5 rounded-md bg-surface-soft border border-hairline text-muted text-[11px]">
              {currentDraft.allowed_branches_mode === 'all' ? 'Semua Cabang' : 'Cabang Sendiri'}
            </span>
          </div>

          {isDirty ? (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-surface-soft text-primary border border-primary/25">
              <span className="w-2 h-2 rounded-full bg-primary animate-pulse" />
              Ada perubahan
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-surface-soft text-body-strong border border-hairline">
              <CheckCircle2 size={13} className="text-success" aria-hidden="true" />
              Tersimpan
            </span>
          )}

          <div className="p-1 rounded-lg text-muted hover:text-ink transition-colors">
            {expanded ? <ChevronUp size={18} aria-hidden="true" /> : <ChevronDown size={18} aria-hidden="true" />}
          </div>
        </div>
      </div>

      {/* Expandable Body */}
      {expanded && (
        <div className="p-5 md:p-6 space-y-6">
          {/* Quick Toolbar: Copy from another role */}
          {otherRoles.length > 0 && (
            <div className="flex flex-col gap-2 pb-3 border-b border-hairline/60 sm:flex-row sm:items-center sm:justify-between">
              <span className="text-xs text-muted">
                Atur konfigurasi izin secara manual atau replikasi dari role lain:
              </span>
              <div className="flex w-full items-center gap-2 sm:w-auto">
                <Copy size={13} className="shrink-0 text-muted" aria-hidden="true" />
                <select
                  defaultValue=""
                  onChange={(e) => {
                    handleCopyFromRole(e.target.value);
                    e.target.value = '';
                  }}
                  className="min-h-11 min-w-0 flex-1 px-2.5 bg-canvas border border-hairline rounded-lg text-xs text-ink focus:outline-none focus:border-primary cursor-pointer sm:h-8 sm:min-h-0 sm:flex-none"
                  aria-label="Salin izin dari role lain"
                >
                  <option value="" disabled>
                    Salin izin dari role lain…
                  </option>
                  {otherRoles.map((other) => {
                    const otherMeta = ROLE_METADATA[other.role];
                    return (
                      <option key={other.role} value={other.role}>
                        {otherMeta?.title || other.role} ({other.allowed_tables?.length || 0} tabel)
                      </option>
                    );
                  })}
                </select>
              </div>
            </div>
          )}

          {/* 1. Branch Mode Selector */}
          <div>
            <label className="text-xs font-medium text-ink block mb-2">
              Cakupan Akses Cabang (Branch Scope)
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3" role="radiogroup" aria-label="Cakupan Akses Cabang">
              {/* Option 1: Cabang Sendiri */}
              <div
                onClick={() => onDraftChange(roleData.role, 'allowed_branches_mode', 'own')}
                onKeyDown={(e) => {
                  if (e.key === ' ' || e.key === 'Enter') {
                    e.preventDefault();
                    onDraftChange(roleData.role, 'allowed_branches_mode', 'own');
                  }
                }}
                role="radio"
                aria-checked={currentDraft.allowed_branches_mode === 'own'}
                tabIndex={0}
                className={`p-3.5 rounded-xl border transition-colors cursor-pointer flex items-start gap-3 select-none focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none ${
                  currentDraft.allowed_branches_mode === 'own'
                    ? 'border-primary bg-primary/5 shadow-kartu'
                    : 'border-hairline bg-white hover:border-hairline-soft hover:bg-canvas'
                }`}
              >
                <div
                  className={`p-2 rounded-lg shrink-0 transition-colors ${
                    currentDraft.allowed_branches_mode === 'own'
                      ? 'bg-primary text-white'
                      : 'bg-surface-soft text-muted'
                  }`}
                  aria-hidden="true"
                >
                  <Building size={16} />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-ink">Cabang Sendiri (own)</span>
                    {currentDraft.allowed_branches_mode === 'own' && (
                      <span className="text-[10px] font-medium bg-primary/10 text-primary border border-primary/20 px-1.5 py-0.5 rounded">
                        Aktif
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] text-muted mt-0.5">
                    Kueri dibatasi ketat hanya pada data cabang dealer tempat user ditugaskan.
                  </p>
                </div>
              </div>

              {/* Option 2: Semua Cabang */}
              <div
                onClick={() => onDraftChange(roleData.role, 'allowed_branches_mode', 'all')}
                onKeyDown={(e) => {
                  if (e.key === ' ' || e.key === 'Enter') {
                    e.preventDefault();
                    onDraftChange(roleData.role, 'allowed_branches_mode', 'all');
                  }
                }}
                role="radio"
                aria-checked={currentDraft.allowed_branches_mode === 'all'}
                tabIndex={0}
                className={`p-3.5 rounded-xl border transition-colors cursor-pointer flex items-start gap-3 select-none focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none ${
                  currentDraft.allowed_branches_mode === 'all'
                    ? 'border-primary bg-primary/5 shadow-kartu'
                    : 'border-hairline bg-white hover:border-hairline-soft hover:bg-canvas'
                }`}
              >
                <div
                  className={`p-2 rounded-lg shrink-0 transition-colors ${
                    currentDraft.allowed_branches_mode === 'all'
                      ? 'bg-primary text-white'
                      : 'bg-surface-soft text-muted'
                  }`}
                  aria-hidden="true"
                >
                  <Globe size={16} />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-ink">Semua Cabang (all)</span>
                    {currentDraft.allowed_branches_mode === 'all' && (
                      <span className="text-[10px] font-medium bg-primary/10 text-primary border border-primary/20 px-1.5 py-0.5 rounded">
                        Aktif
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] text-muted mt-0.5">
                    Akses analitik konsolidasi lintas seluruh cabang (rekomendasi untuk Direksi).
                  </p>
                </div>
              </div>
            </div>
          </div>

          <fieldset className="pt-2 border-t border-hairline/60">
            <legend className="mb-2 text-xs font-medium text-ink">Batas akses tabel</legend>
            <div className="grid gap-2 sm:grid-cols-3">
              {[
                ['unrestricted', 'Semua tabel'],
                ['allow', 'Hanya tabel terpilih'],
                ['deny', 'Semua kecuali pilihan'],
              ].map(([value, label]) => (
                <label key={value} className="flex min-h-11 items-center gap-2 rounded-md border border-hairline px-3 text-xs text-body">
                  <input type="radio" name={`role-mode-${roleData.role}`} checked={(currentDraft.permission_mode || 'allow') === value}
                    onChange={() => onDraftChange(roleData.role, 'permission_mode', value)} className="accent-primary" />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
          {(currentDraft.permission_mode || 'allow') !== 'unrestricted' && (
            <div className="pt-2 border-t border-hairline/60">
              <TableChipInput
                label={currentDraft.permission_mode === 'deny' ? 'Tabel Dilarang' : 'Tabel Diizinkan'}
                tables={currentDraft.permission_mode === 'deny' ? currentDraft.denied_tables : currentDraft.allowed_tables}
                onChange={(newTables) => onDraftChange(roleData.role,
                  currentDraft.permission_mode === 'deny' ? 'denied_tables' : 'allowed_tables', newTables)}
              />
            </div>
          )}

          {/* 3. Denied Columns with Presets */}
          <div className="pt-2 border-t border-hairline/60">
            <ColumnChipInput
              deniedColumns={currentDraft.denied_columns}
              onChange={(newCols) => onDraftChange(roleData.role, 'denied_columns', newCols)}
            />
          </div>

          {/* Footer Actions */}
          <div className="pt-4 border-t border-hairline flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 bg-canvas -mx-5 -mb-5 md:-mx-6 md:-mb-6 p-4 md:px-6">
            <div className="flex items-center gap-1.5 text-[11px] text-muted font-mono tabular-nums">
              <Clock size={13} aria-hidden="true" />
              <span>Terakhir disimpan: {formatTimestamp(roleData.updated_at)}</span>
            </div>

            <div className="flex items-center gap-2 self-end sm:self-auto">
              {isDirty && (
                <button
                  type="button"
                  onClick={() => onReset(roleData.role)}
                  disabled={isSaving}
                  className="px-3 py-1.5 rounded-lg text-xs font-medium text-muted hover:text-ink hover:bg-surface-soft border border-hairline transition-colors flex items-center gap-1.5 cursor-pointer disabled:opacity-50 focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none"
                >
                  <RotateCcw size={13} aria-hidden="true" />
                  <span>Batal</span>
                </button>
              )}

              <button
                type="button"
                onClick={() => onSave(roleData.role)}
                disabled={!isDirty || isSaving || (
                  (currentDraft.permission_mode || 'allow') === 'allow'
                  && currentDraft.allowed_tables.length === 0)}
                className={`px-4 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer shadow-kartu focus-visible:ring-1 focus-visible:ring-primary/40 focus:outline-none ${
                  isDirty && ((currentDraft.permission_mode || 'allow') !== 'allow'
                    || currentDraft.allowed_tables.length > 0)
                    ? 'bg-primary text-white hover:bg-primary-active'
                    : 'bg-surface-soft text-muted border border-hairline cursor-not-allowed opacity-60'
                } disabled:cursor-not-allowed`}
              >
                {isSaving ? (
                  <>
                    <Loader2 size={13} className="animate-spin" aria-hidden="true" />
                    <span>Menyimpan…</span>
                  </>
                ) : (
                  <>
                    <Save size={13} aria-hidden="true" />
                    <span>Simpan Perubahan</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
