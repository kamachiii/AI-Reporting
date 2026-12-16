/** Timing contract is supplied by the authenticated backend. */
export const DEFAULT_CHAT_BUDGET = { request_timeout_seconds: 300, client_timeout_seconds: 330 };

export function clientBudgetMs(config) {
  const server=Number(config.request_timeout_seconds), client=Number(config.client_timeout_seconds);
  if (!Number.isFinite(server) || server<1 || server>600 || client!==server+30) {
    throw new Error('Konfigurasi batas waktu chat tidak valid.');
  }
  return client*1000;
}

function cancelled(status, detail) { return { response: { status, data: { detail } }, safeFallback: false }; }

/**
 * @param {Function} load
 * @param {Function} run
 * @param {{ signal?: AbortSignal, setTimer?: Function, clearTimer?: Function }} [opsi]
 */
export async function withChatBudget(load, run, { signal, setTimer=setTimeout, clearTimer=clearTimeout }={}) {
  const controller=new AbortController();
  const relay=()=>controller.abort(signal?.reason);
  if (signal?.aborted) throw cancelled(499,'Permintaan dibatalkan.');
  signal?.addEventListener('abort',relay,{once:true});
  let timer, rejectAbort, expired=false;
  const abort=()=>rejectAbort?.(cancelled(expired?504:499,expired
    ? 'Permintaan melewati batas waktu chat. Koneksi dihentikan.' : 'Permintaan dibatalkan.'));
  try {
    const config=await load(controller.signal);
    const timeoutMs=clientBudgetMs(config);
    if (controller.signal.aborted) throw cancelled(499,'Permintaan dibatalkan.');
    const aborted=new Promise((_,reject)=>{rejectAbort=reject;});
    controller.signal.addEventListener('abort',abort,{once:true});
    timer=setTimer(()=>{expired=true;controller.abort();},timeoutMs);
    return await Promise.race([run(controller.signal,timeoutMs),aborted]);
  } finally {
    clearTimer(timer);
    signal?.removeEventListener('abort',relay);
    controller.signal.removeEventListener('abort',abort);
  }
}
