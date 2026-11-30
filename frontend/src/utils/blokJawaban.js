// Jawaban beberapa blok: tiap blok ditampilkan dengan kartu jawaban yang sudah ada.
// Fungsi di sini murni agar bisa diuji tanpa DOM.

/** True bila respons membawa daftar blok yang layak ditampilkan berurutan. */
export function punyaBlok(answer) {
  return Boolean(
    answer && answer.is_multi_block && Array.isArray(answer.blocks)
    && answer.blocks.length > 1
    && answer.blocks.every((b) => b && typeof b === 'object' && Array.isArray(b.columns) && Array.isArray(b.rows)),
  );
}

/**
 * Satu blok menjadi objek jawaban bergaya lama agar tabel, grafik, KPI dan ekspor yang ada dipakai
 * apa adanya. Daftar blok dan tab induk tidak ikut; id blok dipakai ekspor untuk memilih lembar.
 */
export function blokSebagaiJawaban(blok, answer) {
  const { blocks, is_multi_block, tabs, is_multi_tab, ...induk } = answer || {};
  return {
    ...induk,
    id: blok.id,
    title: blok.title,
    columns: blok.columns,
    rows: blok.rows,
    row_count: blok.row_count ?? blok.rows.length,
    truncated: Boolean(blok.truncated),
    is_truncated: Boolean(blok.truncated),
    sql: blok.sql || '',
    column_metadata: blok.column_metadata || {},
    result_metadata: undefined,
    ringkasan: blok.ringkasan || '',
    is_comparison: blok.type === 'comparison',
    comparison_meta: null,
  };
}

/** Penanda kecil di judul blok. */
export function labelJenisBlok(blok) {
  return blok?.type === 'comparison' ? 'Perbandingan' : 'Hasil';
}
