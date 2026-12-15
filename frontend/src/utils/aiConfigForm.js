// Isi awal modal Konfigurasi AI.
//
// Modal selalu ter-mount (agar animasi tutup berjalan), jadi isi form tidak
// boleh hanya diambil saat mount: saat itu `editing` masih null, dan membuka
// Edit setelahnya menampilkan nilai bawaan (scope global, mata uang USD).
// Pemanggil memuat ulang isi ini setiap kali modal dibuka.

export function formAwalAiConfig(editing) {
  if (!editing) {
    return {
      scope: 'global', target_id: '', provider: '', api_key: '', model: '',
      temperature: 0.7, api_type: 'openai',
      base_url: '', // kosong: wajib diisi sesuai provider (default OpenAI menyesatkan utk provider lain)
    };
  }
  const apiType = editing.api_type || 'openai';
  return {
    scope: editing.scope || 'global',
    target_id: editing.target_id || '',
    provider: editing.provider || '',
    api_key: '', // kosong = tidak diubah
    model: editing.model || '',
    temperature: editing.temperature ?? 0.7,
    api_type: apiType,
    // Anthropic tanpa URL memakai akar resmi di backend; jangan isi URL OpenAI.
    base_url: editing.base_url || (apiType === 'anthropic' ? '' : 'https://api.openai.com/v1'),
  };
}

export function tarifAwalAiConfig(editing) {
  let tarif = editing?.manual_pricing;
  if (typeof tarif === 'string') {
    try { tarif = JSON.parse(tarif); } catch { tarif = null; }
  }
  return {
    input_per_million: tarif?.input_per_million ?? '',
    output_per_million: tarif?.output_per_million ?? '',
    cached_input_per_million: tarif?.cached_input_per_million ?? '',
    currency: tarif?.currency ?? 'USD',
  };
}

// Kunci sesi modal: berubah setiap kali modal dibuka untuk konfigurasi lain.
export function kunciSesiAiConfig(isOpen, editing) {
  if (!isOpen) return null;
  return editing ? `edit:${editing.id}` : 'baru';
}

// Contoh isi kolom Base URL sesuai jenis API (hanya teks bantu; kolom kosong tetap kosong).
export function placeholderBaseUrl(apiType) {
  return apiType === 'anthropic' ? 'Kosongkan untuk https://api.anthropic.com' : 'https://openai.com/v1';
}
