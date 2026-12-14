import {notify} from './notification';

// Salin teks ke papan klip dan beri tahu hasilnya; `label` menamai teks yang disalin ("SQL disalin.").
export const salinTeks=async(value,label)=>{try{await navigator.clipboard.writeText(value);notify.success(`${label} disalin.`);}catch{notify.error(`${label} belum berhasil disalin.`);}};
