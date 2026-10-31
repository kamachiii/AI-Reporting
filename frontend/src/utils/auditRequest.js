// Cancellation and ownership are separate: a transport may finish after abort.
export function auditRequest(load,onSuccess,onError) {
  const controller=new AbortController();let active=true;
  const done=Promise.resolve().then(()=>active ? load(controller.signal) : undefined)
    .then(value=>{if(active)onSuccess(value);})
    .catch(error=>{if(active)onError(error);});
  return {done,cancel:()=>{active=false;controller.abort();}};
}
