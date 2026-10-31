import { useEffect, useMemo, useSyncExternalStore } from 'react';
import { createResourceStore } from '../utils/resourceStore.js';

// Keep loader identity stable (module function or useCallback). A different
// loader is a different resource and must never display the previous scope.
export default function useResource(loader, { autoLoad = true } = {}) {
  const store = useMemo(() => createResourceStore(loader), [loader]);
  const snapshot = useSyncExternalStore(store.subscribe, store.getSnapshot);
  useEffect(() => {
    if (autoLoad) store.load();
    return store.cancel;
  }, [store, autoLoad]);
  return { ...snapshot, reload: store.load, updateData: store.updateData };
}
