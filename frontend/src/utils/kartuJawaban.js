// Logika murni kartu jawaban asisten (AssistantAnswerCard): pemilihan tab, deteksi mode rincian transaksi, jawaban
// percakapan, penyusunan teks TSV, dan pesan galat ekspor Excel. Tanpa React dan tanpa pemanggilan backend.
import { periodLabelForRow } from './periodLabels.js';

/** Tab yang ditampilkan kartu satu hasil: satu-satunya tab berisi, tab pertama, atau jawaban mentahnya. */
export function pilihTabAktif({ validTabs, answer }) {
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
