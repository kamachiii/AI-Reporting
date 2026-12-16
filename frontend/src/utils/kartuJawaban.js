// Logika murni kartu jawaban asisten (AssistantAnswerCard): pemilihan tab, deteksi mode rincian transaksi, jawaban
// percakapan, tampilan aktif, label jumlah baris, dan penyusunan teks TSV serta badan permintaan ekspor Excel.
// Tanpa React dan tanpa pemanggilan backend.
import { periodLabelForRow } from './periodLabels.js';

/** Tab yang sedang ditampilkan: tab pilihan pengguna bila >= 2 tab berisi, satu-satunya tab berisi, atau tab/jawaban mentah. */
export function pilihTabAktif({ isMultiTab, validTabs, activeDomainTab, answer }) {
  if (isMultiTab) {
    return validTabs[activeDomainTab] || validTabs[0];
  }
  if (validTabs.length === 1) {
    return validTabs[0];
  }
  return (answer.tabs && answer.tabs[0]) || answer;
}

/**
 * Mode Buku Rincian Transaksi: tiap baris adalah faktur/transaksi perorangan. Benar bila judul menyebut rincian/detail,
 * total penuh melebihi baris tampil, atau kolom bercirikan nomor transaksi tanpa kolom agregat.
 * Argumen: title, label, totalFullCount (tab aktif), jumlahBaris (baris tampil), columns (nama kolom).
 */
export function deteksiRincianTransaksi({ title, label, totalFullCount, jumlahBaris, columns }) {
  const judul = String(title || label || '').toLowerCase();
  if (judul.includes('rincian') || judul.includes('detail')) {
    return true;
  }
  if (totalFullCount && totalFullCount > jumlahBaris) {
    return true;
  }
  const colStr = columns.map((c) => String(c).toLowerCase()).join(' ');
  const hasTxIdentifier = /nomor|norangka|nopolisi|invoice|nomor_pesanan|nomor_wo/.test(colStr);
  const hasNoAggregateCol = !columns.some((c) => /total_|jumlah_|rata_|kontribusi/.test(String(c).toLowerCase()));
  return hasTxIdentifier && hasNoAggregateCol;
}

/**
 * Tampilan hasil yang berlaku: 'hybrid' | 'chart' | 'table'. Tanpa grafik yang cocok selalu 'table'; pilihan pengguna
 * (bila ada) menang atas bawaan, bawaannya 'hybrid' bila grafik layak jadi tampilan utama.
 */
export function tampilanAktif(grafikConfig, userTabPreference) {
  if (!grafikConfig.cocok) return 'table';
  if (userTabPreference !== null) return userTabPreference;
  return grafikConfig.shouldDefaultChart ? 'hybrid' : 'table';
}

/**
 * Hasil SATU baris yang hanya menghasilkan kurang dari dua titik grafik tidak ditawarkan grafik: grafik satu titik
 * tidak menambah apa pun dari tabel, dan pemilih tampilan/grafik di atasnya tidak bermakna. Hasil lebih dari satu
 * baris tidak disentuh (beberapa baris bisa diringkas menjadi satu titik dengan beberapa deret, itu perbandingan
 * sungguhan), begitu pula konfigurasi tanpa `chartData`. `jumlahBaris` adalah jumlah baris sumber yang tampil.
 */
export function grafikBermakna(grafikConfig, jumlahBaris) {
  if (jumlahBaris === 1 && grafikConfig.cocok && Array.isArray(grafikConfig.chartData) && grafikConfig.chartData.length < 2) {
    return { cocok: false, shouldDefaultChart: false };
  }
  return grafikConfig;
}

/** Isi lencana jumlah baris pada tab domain: "tampil / total" bila hasil terpotong, selain itu jumlah baris tampil. */
export function labelJumlahTab(tab) {
  const tampil = tab.row_count ?? tab.rows?.length ?? 0;
  return tab.total_full_count && tab.total_full_count > tampil
    ? `${tampil} / ${tab.total_full_count.toLocaleString('id-ID')}`
    : tampil;
}

/** Hasil SQL basa-basi: satu kolom bernama pesan/message/greeting (sapaan yang dibungkus sebagai tabel). */
export function isDummySqlResponse(columns) {
  return Boolean(
    columns.length === 1 &&
    (String(columns[0]).toLowerCase() === 'pesan' || String(columns[0]).toLowerCase() === 'message' || String(columns[0]).toLowerCase() === 'greeting')
  );
}

/** Jawaban percakapan (teks saja, tanpa tabel): ditandai backend lewat is_conversational_text/source/metode, atau hasil SQL basa-basi. */
export function isJawabanPercakapan(answer, columns) {
  return Boolean(
    answer?.is_conversational_text ||
    answer?.source === 'conversational' ||
    answer?.source === 'audit_verification' ||
    answer?.metode === 'conversational' ||
    answer?.metode === 'conversational_explanation' ||
    answer?.metode === 'conversational_guide' ||
    answer?.metode === 'meta_verification' ||
    isDummySqlResponse(columns)
  );
}

/**
 * Teks jawaban percakapan sebelum dirapikan format angkanya: ringkasan; bila berbentuk "Ditemukan N baris hasil (pesan: ...)"
 * atau hasil SQL basa-basi, isi pesannya yang dipakai. Emoji dibuang.
 */
export function teksMentahPercakapan(answer, rows, columns) {
  let rawText = answer.ringkasan || '';
  const dummyMatch = rawText.match(/Ditemukan \d+ baris hasil \(pesan:\s*(.*?)\)\.?$/i);
  if (dummyMatch && dummyMatch[1]) {
    rawText = dummyMatch[1];
  } else if (isDummySqlResponse(columns) && rows?.[0]) {
    const firstVal = Array.isArray(rows[0]) ? rows[0][0] : Object.values(rows[0])[0];
    if (firstVal && typeof firstVal === 'string') {
      rawText = firstVal;
    }
  }
  return rawText.replace(/[\u{1F300}-\u{1F9FF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}]/gu, '').trim();
}

/**
 * Tabel jadi teks TSV untuk papan klip: baris judul lalu satu baris per baris data. Sel kosong jadi string kosong;
 * sel periode dan tanggal/waktu diformat seperti di layar. `formatHeader` dan `formatTanggalWaktu` disuntikkan
 * (null dari formatTanggalWaktu berarti bukan tanggal).
 */
export function susunTsvTabel(columns, rows, { formatHeader, formatTanggalWaktu }) {
  const headerLine = columns.map(formatHeader).join('\t');
  const rowLines = rows.map((row) => {
    const cells = Array.isArray(row) ? row : columns.map((c) => row[c]);
    return cells.map((c, index) => {
      if (c === null || c === undefined) return '';
      const period = periodLabelForRow(columns, row, index);
      if (period !== null) return period;
      const tglWaktu = formatTanggalWaktu(c);
      if (tglWaktu !== null) return tglWaktu;
      return String(c);
    }).join('\t');
  });
  return [headerLine, ...rowLines].join('\n');
}

/** Badan ekspor Excel multi-sheet: satu lembar per tab berisi; baris/kolom/SQL utama dari tab aktif. */
export function susunEksporMulti({ branchCode, question, answer, validTabs, activeRows, activeColumns, activeSql }) {
  const tabsPayload = validTabs.map((t) => ({
    tab_name: t.title || t.label,
    rows: t.rows || [],
    columns: t.columns || [],
    sql: t.sql || '',
    id: t.id,
  }));
  return {
    branchCode,
    question: question || answer.question || 'Laporan Multi-Divisi',
    tabName: 'Multi-Divisi',
    rows: activeRows,
    columns: activeColumns,
    sql: activeSql,
    tabs: tabsPayload,
    queryId: answer.query_id,
    conversationId: answer.conversation_id,
  };
}

/** Badan ekspor Excel satu lembar dari tab aktif. */
export function susunEksporTunggal({ branchCode, question, answer, currentTab, activeRows, activeColumns, activeSql }) {
  const tabLabel = currentTab ? (currentTab.label || currentTab.title) : null;
  return {
    branchCode,
    question: question || answer.question || 'Laporan Data Dealer',
    tabName: tabLabel,
    tabId: currentTab?.id,
    rows: activeRows,
    columns: activeColumns,
    sql: activeSql,
    queryId: answer.query_id,
    conversationId: answer.conversation_id,
  };
}

/** Pesan galat dari respons API ekspor (termasuk respons bertipe Blob); bawaan "Gagal mengekspor file Excel". */
export async function pesanGalatEkspor(err) {
  let errorMessage = 'Gagal mengekspor file Excel';
  const formatDetail = (detail) => {
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail.map((d) => (typeof d === 'string' ? d : d.msg || JSON.stringify(d))).join(', ');
    }
    if (detail && typeof detail === 'object') return JSON.stringify(detail);
    return null;
  };

  if (err.response?.data instanceof Blob) {
    try {
      const text = await err.response.data.text();
      const json = JSON.parse(text);
      const detail = formatDetail(json.detail || json.message);
      if (detail) errorMessage = detail;
    } catch (decodeErr) {
      console.warn('Gagal membaca respons error blob:', decodeErr);
    }
  } else if (err.response?.data) {
    const detail = formatDetail(err.response.data.detail || err.response.data.message);
    if (detail) errorMessage = detail;
  } else if (err.message) {
    errorMessage = err.message;
  }
  return errorMessage;
}
