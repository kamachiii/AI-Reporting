/**
 * Smart Insights & Follow-up Suggestions Engine (Zero-Token).
 *
 * Melakukan kalkulasi analitik matematis langsung di browser (tanpa LLM):
 * 1. Pertumbuhan / Perubahan tren (Δ%)
 * 2. Nilai Tertinggi & Terendah (Peak & Bottom performers)
 * 3. Total & Rata-rata
 * 4. Rekomendasi 3 pertanyaan lanjutan kontekstual berbasis domain otomotif
 *
 * Pintu tunggal; isinya dipecah menurut tanggung jawab:
 *   smartInsightsKolom.js        heuristik nama kolom (uang, kuantitas, identifier) dan pemformat angka
 *   smartInsightsPilih.js        pilih kolom kategori dan kolom metrik utama
 *   smartInsightsTren.js         deret waktu: pengelompokan per periode, kelayakan tren, Δ%
 *   smartInsightsHitung.js       hitungSmartInsights (merangkai semuanya)
 *   smartInsightsRekomendasi.js  rekomendasi pertanyaan lanjutan
 */

export { isKolomUang, parseAngkaLokal, isPerbandinganTahunan } from './smartInsightsKolom.js';
export { hitungSmartInsights } from './smartInsightsHitung.js';
export { buatRekomendasiPertanyaan } from './smartInsightsRekomendasi.js';
