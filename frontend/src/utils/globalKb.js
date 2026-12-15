// Logika murni untuk Global Knowledge Base: urutan tabel, isian form, validasi, dan payload simpan.
// Dipakai GlobalKbManager dan useFormItemKb; tanpa React dan tanpa pemanggilan backend.

/** Isian form item baru (jenis teks, semua kolom kosong). */
export function nilaiFormKosong() {
  return { kind: 'text', content: '', question: '', sql_example: '' };
}

/** Isian form untuk mengedit `item`; kolom yang kosong atau tidak ada jadi string kosong, jenis bawaan 'text'. */
export function nilaiFormDariItem(item) {
  return {
    kind: item.kind || 'text',
    content: item.content || '',
    question: item.question || '',
    sql_example: item.sql_example || '',
  };
}

/** Konfigurasi urutan berikutnya bila kolom `key` diklik: kolom yang sama dan sedang naik jadi turun, selain itu naik. */
export function urutBerikut(sortConfig, key) {
  let direction = 'asc';
  if (sortConfig.key === key && sortConfig.direction === 'asc') direction = 'desc';
  return { key, direction };
}

/** Salinan `items` terurut menurut `sortConfig`. Kolom id dibandingkan sebagai angka, lainnya sebagai teks huruf kecil. */
export function urutkanItemKb(items, sortConfig) {
  const sorted = [...items];
  return sorted.sort((a, b) => {
    let aVal = a[sortConfig.key] ?? '';
    let bVal = b[sortConfig.key] ?? '';

    if (sortConfig.key === 'id') {
      const av = Number(a.id) || 0;
      const bv = Number(b.id) || 0;
      return sortConfig.direction === 'asc' ? av - bv : bv - av;
    }

    if (typeof aVal === 'string') aVal = aVal.toLowerCase();
    if (typeof bVal === 'string') bVal = bVal.toLowerCase();

    if (aVal < bVal) return sortConfig.direction === 'asc' ? -1 : 1;
    if (aVal > bVal) return sortConfig.direction === 'asc' ? 1 : -1;
    return 0;
  });
}

/** Pesan galat pertama yang gagal pada isian form, atau null bila isian sah. Jenis 'example' mewajibkan pertanyaan dan SQL. */
export function galatFormKb(values) {
  if (!values.content.trim()) return 'Konten tidak boleh kosong';
  if (values.kind === 'example' && !values.question?.trim()) {
    return 'Pertanyaan wajib diisi untuk jenis Example';
  }
  if (values.kind === 'example' && !values.sql_example?.trim()) {
    return 'Contoh SQL wajib diisi untuk jenis Example';
  }
  return null;
}

/** Badan permintaan simpan dari isian form yang sudah sah; pertanyaan dan SQL hanya ikut untuk jenis 'example'. */
export function payloadItemKb(values) {
  return {
    kind: values.kind,
    content: values.content.trim(),
    question: values.kind === 'example' ? values.question.trim() : null,
    sql_example: values.kind === 'example' ? values.sql_example.trim() : null,
  };
}

/** Rentang yang ditampilkan di kaki tabel: nomor item pertama, terakhir, dan jumlah halaman (minimal 1). */
export function rentangHalaman(page, total, pageSize) {
  return {
    dari: total === 0 ? 0 : (page - 1) * pageSize + 1,
    sampai: Math.min(page * pageSize, total),
    totalHalaman: Math.max(1, Math.ceil(total / pageSize)),
  };
}
