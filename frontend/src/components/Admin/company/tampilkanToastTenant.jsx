import toast from 'react-hot-toast';

// Toast untuk galat hapus perusahaan yang masih punya tenant: pesan server plus tombol ke menu Tenant
// (lewat peristiwa 'dms-navigate' yang didengar AdminLayout).
export default function tampilkanToastTenant(detail) {
  toast.custom((t) => (
    <div className="bg-surface border border-hairline shadow-lg rounded-lg p-4 flex items-start gap-3 max-w-md">
      <div className="flex-1 text-sm text-body">{detail}</div>
      <button
        onClick={() => { toast.dismiss(t.id); window.dispatchEvent(new CustomEvent('dms-navigate', { detail: 'tenants' })); }}
        className="px-3 py-1.5 bg-primary text-on-primary rounded-md text-xs font-medium hover:bg-primary-active whitespace-nowrap"
      >
        Ke menu Tenant
      </button>
    </div>
  ), { duration: 8000 });
}
