/** Only the latest history request may replace the visible conversation. */
export function createHistoryRequestGate() {
  let revision = 0;
  let pending = false;
  return {
    begin() { pending = true; revision += 1; return revision; },
    isCurrent(id) { return id === revision; },
    isPending() { return pending; },
    finish(id) {
      if (id !== revision) return false;
      pending = false;
      return true;
    },
    cancel() { revision += 1; pending = false; },
  };
}
