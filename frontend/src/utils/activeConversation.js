const key=(user,branch)=>`dms.active-conversation.v1:${encodeURIComponent(user)}:${encodeURIComponent(branch)}`;
export function readActiveConversation(storage,user,branch) {
  try {
    const value=JSON.parse(storage.getItem(key(user,branch)));
    if (value?.kind==='new') return {kind:'new'};
    if (value?.kind==='saved' && Number.isSafeInteger(value.id) && value.id>0) return value;
  } catch { /* Invalid or unavailable browser storage is not authoritative. */ }
  return null;
}
export function saveActiveConversation(storage,user,branch,id) {
  try {storage.setItem(key(user,branch),JSON.stringify(id===null?{kind:'new'}:{kind:'saved',id}));} catch { /* Chat still works without persistence. */ }
}

// Server mengirim id percakapan sebelum model dipanggil. Pengguna yang menekan Berhenti tidak menerima jawaban
// akhir, jadi id ini satu-satunya cara mencoba ulang di percakapan yang sama.
export function idPercakapanDariEvent(event) {
  const id=event?.jenis==='percakapan' ? event.conversation_id : null;
  return Number.isSafeInteger(id) && id>0 ? id : null;
}
