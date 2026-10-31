import { auditRequest } from './auditRequest.js';

// One owner per resource. Cancellation alone is insufficient when a transport
// has already completed or does not implement AbortSignal.
export function createResourceStore(load) {
  let snapshot = { data: null, error: null, loading: true };
  let request;
  const listeners = new Set();
  const publish = next => {
    snapshot = next;
    listeners.forEach(listener => listener());
  };
  return {
    getSnapshot: () => snapshot,
    subscribe: listener => { listeners.add(listener); return () => listeners.delete(listener); },
    cancel: () => request?.cancel(),
    updateData: update => publish({ ...snapshot, data: update(snapshot.data) }),
    load: () => {
      request?.cancel();
      publish({ ...snapshot, loading: true, error: null });
      request = auditRequest(load,
        data => publish({ data, error: null, loading: false }),
        error => publish({ ...snapshot, error, loading: false }));
      return request.done.then(() => snapshot);
    },
  };
}

export function requireList(value) {
  if (!Array.isArray(value)) throw new Error('Format daftar tidak valid');
  return value;
}

export function connectionStatuses(items, result, loading) {
  return Object.fromEntries(items.map(item => [String(item.id),
    result?.[String(item.id)] || { status: loading ? 'checking' : 'unknown' },
  ]));
}

export function selectedConnectionReady(items, selectedId) {
  return selectedId != null && items.some(item => item.id === Number(selectedId));
}
