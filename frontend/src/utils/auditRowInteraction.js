/** Reuse the native opener so keyboard activation and dialog focus restoration stay identical. */
export function activateAuditRow(event,selection) {
  if(event.button!==0 || selection?.isCollapsed===false) return false;
  if(event.target.closest('button,a,input,select,textarea,summary,[role="button"],[contenteditable]:not([contenteditable="false"])')) return false;
  const opener=event.currentTarget.querySelector('button[data-audit-open]');
  if(!opener) return false;
  opener.click();
  return true;
}
