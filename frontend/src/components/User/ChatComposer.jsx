import { useCallback, useEffect, useRef, useState } from 'react';
import { Loader2, Send, Square } from 'lucide-react';

export default function ChatComposer({ branchCode, processing, loading, onSend, onStop }) {
  const [input,setInput]=useState('');
  const textarea=useRef(null);
  const form=useRef(null);
  const frame=useRef(null);
  const resize=useCallback(()=>{
    cancelAnimationFrame(frame.current);
    frame.current=requestAnimationFrame(()=>{
      if (!textarea.current) return;
      textarea.current.style.height='auto';
      const maximum=parseFloat(getComputedStyle(textarea.current).maxHeight) || 160;
      textarea.current.style.height=`${Math.min(textarea.current.scrollHeight,maximum)}px`;
    });
  },[]);
  useEffect(()=>{resize();return ()=>cancelAnimationFrame(frame.current);},[input,resize]);
  useEffect(()=>{
    let previousWidth=-1;
    const observer=new ResizeObserver(entries=>{
      const width=entries[0]?.contentRect.width;
      if(width!==previousWidth){previousWidth=width;resize();}
    });
    if(form.current)observer.observe(form.current);
    return ()=>{observer.disconnect();cancelAnimationFrame(frame.current);};
  },[resize]);
  const send=()=>{
    if (!input.trim() || processing || loading || !branchCode) return;
    const text=input.trim();setInput('');onSend(text);
  };
  return <form ref={form} onSubmit={event=>{event.preventDefault();send();}} className="relative flex min-w-0 items-end bg-surface border border-hairline rounded-xl shadow-kartu focus-within:border-primary/60 focus-within:ring-4 focus-within:ring-primary/10 transition-colors p-1.5">
    <textarea ref={textarea} id="chat-query" name="chat-query" rows={1} value={input} onChange={event=>setInput(event.target.value)} onKeyDown={event=>{if(event.key==='Enter' && !event.shiftKey){event.preventDefault();send();}}} disabled={processing || loading || !branchCode}
      placeholder={loading?'Memuat riwayat…':!branchCode?'Pilih cabang aktif terlebih dahulu…':processing?'Menganalisis pertanyaan…':'Ajukan pertanyaan…'}
      className="flex-1 min-w-0 w-full min-h-10 max-h-32 sm:max-h-40 pl-2 sm:pl-3 pr-2 py-2 bg-transparent text-base sm:text-sm text-ink placeholder:text-muted-soft focus:outline-none disabled:opacity-60 font-sans resize-none leading-relaxed" aria-label="Pertanyaan analitik" />
    {processing && onStop ? (
      <button type="button" onClick={onStop} title="Hentikan jawaban" aria-label="Hentikan jawaban"
        className="h-10 min-w-10 px-3 flex items-center justify-center gap-1.5 rounded-md bg-primary hover:bg-primary-active text-on-primary text-xs font-medium transition-colors active:scale-95 cursor-pointer shadow-kartu shrink-0 focus-visible:ring-2 focus-visible:ring-primary/40">
        <Square size={13} fill="currentColor" aria-hidden="true" /><span className="hidden sm:inline">Berhenti</span>
      </button>
    ) : (
    <button type="submit" disabled={processing || loading || !branchCode || !input.trim()} className="h-10 w-10 flex items-center justify-center rounded-md bg-primary hover:bg-primary-active text-on-primary disabled:bg-surface-soft disabled:text-muted-soft disabled:cursor-not-allowed transition-colors active:scale-95 cursor-pointer shadow-kartu shrink-0" title="Kirim Pertanyaan (Enter)" aria-label="Kirim Pertanyaan">
      {processing?<Loader2 size={15} className="animate-spin"/>:<Send size={15}/>}
    </button>
    )}
  </form>;
}
