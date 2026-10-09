import { useEffect, useRef, useState } from 'react';
import { Loader2, Send } from 'lucide-react';

/** Keystrokes stay local; completed answer cards do not subscribe to this state. */
export default function ChatComposer({ branchCode, processing, loading, onSend }) {
  const [input,setInput]=useState('');
  const textarea=useRef(null);
  useEffect(()=>{
    const frame=requestAnimationFrame(()=>{
      if (!textarea.current) return;
      textarea.current.style.height='auto';
      textarea.current.style.height=`${Math.min(textarea.current.scrollHeight,160)}px`;
    });
    return ()=>cancelAnimationFrame(frame);
  },[input]);
  const send=()=>{
    if (!input.trim() || processing || loading || !branchCode) return;
    const text=input.trim();setInput('');onSend(text);
  };
  return <form onSubmit={event=>{event.preventDefault();send();}} className="relative flex items-end bg-canvas border border-hairline rounded-md shadow-2xs focus-within:border-primary focus-within:ring-3 focus-within:ring-primary/15 transition-all p-1">
    <textarea ref={textarea} id="chat-query" name="chat-query" rows={1} value={input} onChange={event=>setInput(event.target.value)} onKeyDown={event=>{if(event.key==='Enter' && !event.shiftKey){event.preventDefault();send();}}} disabled={processing || loading || !branchCode}
      placeholder={!branchCode?'Pilih cabang aktif terlebih dahulu…':loading?'Sedang memuat riwayat percakapan…':processing?'Sedang menganalisis basis data dealer…':`Ajukan pertanyaan analitik untuk cabang ${branchCode}…`}
      className="flex-1 min-h-[38px] max-h-[160px] pl-3 pr-2 py-2 bg-transparent text-sm text-ink placeholder:text-muted-soft focus:outline-none disabled:opacity-60 font-sans resize-none leading-relaxed" aria-label="Pertanyaan analitik" />
    <button type="submit" disabled={processing || loading || !branchCode || !input.trim()} className="p-2 mb-0.5 rounded-md bg-primary hover:bg-primary-active text-on-primary disabled:bg-primary-disabled disabled:text-muted disabled:cursor-not-allowed transition-all active:scale-95 cursor-pointer shadow-2xs shrink-0" title="Kirim Pertanyaan (Enter)" aria-label="Kirim Pertanyaan">
      {processing?<Loader2 size={15} className="animate-spin"/>:<Send size={15}/>}
    </button>
  </form>;
}
