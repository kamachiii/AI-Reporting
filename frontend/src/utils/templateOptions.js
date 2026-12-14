export const defaultTemplateSettings = () => ({ period:{ kind:'question' }, grain:'question', question_options:[] });
export const templateControl = 'border border-hairline rounded-lg bg-surface px-3 py-2.5 text-sm text-ink transition-colors hover:border-primary/30 disabled:opacity-40 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40';

const searchText=value=>String(value ?? '').normalize('NFKD').replace(/\p{M}/gu,'').toLocaleLowerCase('id-ID').replace(/[^\p{L}\p{N}]+/gu,' ').trim();

export function filterQuestionTemplates(templates,search) {
  const words=searchText(search).split(/\s+/).filter(Boolean);
  return templates.filter(template=>{
    const text=searchText([template.name,...(template.questions || [])].join(' '));
    return words.every(word=>text.includes(word));
  });
}

export function templateQuestionPreview(template,search,limit=2) {
  const questions=(template.questions || []).map((text,index)=>({text,index}));
  const words=searchText(search).split(/\s+/).filter(Boolean);
  const matches=words.length ? questions.filter(question=>words.every(word=>searchText(question.text).includes(word))) : [];
  return (matches.length ? matches : questions).slice(0,limit);
}

export function moveTemplateQuestion(draft,index,direction) {
  const target=index+direction;
  if (![1,-1].includes(direction) || index<0 || index>=draft.questions.length || target<0 || target>=draft.questions.length) return draft;
  const questions=[...draft.questions];
  const options=draft.questions.map((_,i)=>draft.settings.question_options?.[i] || {});
  [questions[index],questions[target]]=[questions[target],questions[index]];
  [options[index],options[target]]=[options[target],options[index]];
  return {...draft,questions,settings:{...draft.settings,question_options:options}};
}

export function templatePeriodLabel(period) {
  if (period?.kind==='relative') {
    const unit={day:'hari',week:'minggu',month:'bulan',year:'tahun kalender'}[period.unit || 'month'];
    return `${period.amount ?? 2} ${unit}${period.complete ? ' lengkap' : ''} terakhir`;
  }
  return {question:'Sesuai pertanyaan',today:'Hari ini',month:'Bulan ini','3_months':'3 bulan','6_months':'6 bulan','12_months':'12 bulan',custom:'Tanggal tetap'}[period?.kind] || 'Sesuai pertanyaan';
}

export function templateItemStatus(item) {
  return item.status==='completed' && (item.answer?.is_partial===true || item.answer?.failure?.code==='partial_result') ? 'partial' : item.status;
}

export function templateRunSummary(run) {
  const counts={completed:0,partial:0,failed:0,pending:0,running:0,clarification:0};
  let total;
  if (Array.isArray(run.items)) {
    total=run.items.length;
    for (const item of run.items) {const state=templateItemStatus(item);if (Object.hasOwn(counts,state)) counts[state]++;}
  } else if (Number.isInteger(run.question_count) && Object.keys(counts).every(key=>Number.isInteger(run[`${key}_count`]) && run[`${key}_count`]>=0)) {
    total=run.question_count;
    for (const key of Object.keys(counts)) counts[key]=run[`${key}_count`];
  } else return {total:null,...counts,label:'Status belum tersedia',category:'unknown'};
  let label='Status belum lengkap',category='unknown';
  if (counts.running) {label='Diproses';category='active';}
  // Eksekusi berjalan di peramban: sisa pertanyaan sesudah kegagalan tidak akan jalan sendiri, jadi itu perlu tindakan.
  else if (counts.pending && counts.failed) {label='Terhenti setelah gagal';category='attention';}
  else if (counts.pending) {label=counts.pending===total ? 'Belum dijalankan' : 'Belum selesai';category='waiting';}
  else if (counts.failed===total && total>0) {label='Gagal';category='failed';}
  else if (counts.partial || counts.failed) {label='Hasil parsial';category='attention';}
  else if (counts.clarification) {label='Perlu klarifikasi';category='attention';}
  else if (counts.completed===total && total>0) {label='Selesai';category='success';}
  return {total,...counts,label,category};
}

/** Pecah pertanyaan menjadi teks biasa dan isian {{nama}}, agar isian tampil sebagai penanda, bukan kurung kurawal. */
export function bagiIsian(teks) {
  return String(teks || '').split(/(\{\{[a-zA-Z][a-zA-Z0-9_]{0,39}\}\})/).filter(Boolean)
    .map((bagian) => { const m = bagian.match(/^\{\{(.+)\}\}$/); return m ? { isian: m[1] } : { teks: bagian }; });
}

/** Periode cepat untuk menjalankan template. Semuanya dihitung dari hari ini saat dijalankan, bukan tanggal tetap. */
export const PERIODE_CEPAT = [
  { kunci: 'bulan_lalu', label: 'Bulan lalu', period: { kind: 'relative', amount: 1, unit: 'month', complete: true } },
  { kunci: '3_bulan', label: '3 bulan terakhir', period: { kind: 'relative', amount: 3, unit: 'month', complete: true } },
  { kunci: 'tahun_lalu', label: 'Tahun lalu', period: { kind: 'relative', amount: 1, unit: 'year', complete: true } },
];

const samaPeriode = (a, b) => a?.kind === b.kind && a.amount === b.amount && a.unit === b.unit && !!a.complete === !!b.complete;

/** Pilihan periode di panel Jalankan: setelan template lebih dulu (bila bukan salah satu periode cepat), lalu periode cepat. */
export function pilihanPeriodeRun(periodeTemplate) {
  const asli = periodeTemplate || { kind: 'question' };
  const cepat = PERIODE_CEPAT.find((p) => samaPeriode(asli, p.period));
  const daftar = PERIODE_CEPAT.map((p) => ({ kunci: p.kunci, label: p.label, period: p.period }));
  if (asli.kind !== 'custom' && !cepat) {
    daftar.unshift({ kunci: 'asli', label: asli.kind === 'question' ? 'Sesuai pertanyaan' : templatePeriodLabel(asli), period: asli });
  }
  return daftar;
}

export function kunciPeriodeRun(period, pilihan) {
  if (period?.kind === 'custom') return 'tanggal';
  return pilihan.find((p) => samaPeriode(period, p.period) || (p.kunci === 'asli' && period?.kind === p.period.kind))?.kunci || 'asli';
}

/** Tanggal tetap baru bisa dihitung cakupannya bila awal dan akhir terisi. */
export function periodeLengkap(period) {
  return period?.kind !== 'custom' || Boolean(period.start && period.end && period.start <= period.end);
}

/** Petunjuk untuk isian {{nama}}: apa yang diharapkan dan contohnya, supaya isian tidak ambigu bagi AI. */
export function petunjukIsian(nama) {
  const kunci = String(nama || '').toLowerCase();
  if (kunci.startsWith('tahun')) return { petunjuk: 'Tahun 4 angka, misalnya 2024.', contoh: '2024', pola: /^\d{4}$/, galat: 'Tulis tahun dengan 4 angka, misalnya 2024.' };
  if (kunci.startsWith('bulan')) return { petunjuk: 'Bulan dan tahun, misalnya Maret 2024.', contoh: 'Maret 2024', pola: null, galat: '' };
  return { petunjuk: 'Isi nilai yang menggantikan penanda ini.', contoh: '', pola: null, galat: '' };
}

export function isianSah(nama, nilai) {
  const teks = String(nilai || '').trim();
  if (!teks) return false;
  const { pola } = petunjukIsian(nama);
  return pola ? pola.test(teks) : true;
}

export function templateError(detail) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((item) => {
    const loc=item.loc || [];
    const field=loc.includes('start') ? 'Tanggal mulai' : loc.includes('end') ? 'Tanggal akhir' : loc.includes('amount') ? 'Jumlah periode' : loc.includes('period') ? 'Periode' : loc.includes('grain') ? 'Rincian waktu' : loc.includes('name') ? 'Nama template' : loc.includes('questions') ? 'Pertanyaan' : 'Form template';
    const message=loc.includes('amount') ? 'Isi bilangan bulat antara 1 dan 3.660.' : item.type?.startsWith('date_') ? 'Pilih tanggal yang sah.' : item.msg?.replace(/^Value error, /,'') || 'Periksa isian ini.';
    return `${field}: ${message}`;
  }).join('; ');
  return detail?.message || 'Operasi gagal. Muat ulang hasil sebelum mencoba lagi.';
}
export function createSubmissionGuard() {
  let active = false;
  return { enter() { if (active) return false; active = true; return true; }, leave() { active = false; } };
}
