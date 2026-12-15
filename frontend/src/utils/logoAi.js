// Peta nama provider/model ke logo vendor AI.
//
// Berkas gambar ada di `src/assets/logo-ai/<slug>.svg` (bentuk monokrom, satu
// warna, sehingga tampil konsisten di lingkaran terang). Modul ini sengaja
// tidak mengimpor aset apa pun supaya aturan pencocokan bisa diuji tanpa Vite;
// komponen `LogoAi` yang memasangkan slug ke berkasnya.
//
// Pencocokan memakai label provider DAN id model: router seperti "bynara"
// tidak punya logo, tetapi modelnya ("deepseek-v4.1-flash", "claude-sonnet",
// "gpt-4o") menunjukkan vendornya.

export const LABEL_LOGO = {
  openai: 'OpenAI',
  anthropic: 'Anthropic',
  claude: 'Claude',
  gemini: 'Google Gemini',
  google: 'Google',
  meta: 'Meta',
  mistral: 'Mistral',
  deepseek: 'DeepSeek',
  qwen: 'Qwen',
  stepfun: 'StepFun',
  groq: 'Groq',
  xai: 'xAI',
  cohere: 'Cohere',
  perplexity: 'Perplexity',
  huggingface: 'Hugging Face',
  ollama: 'Ollama',
  openrouter: 'OpenRouter',
  nvidia: 'NVIDIA',
  microsoft: 'Microsoft',
  azure: 'Azure',
  aws: 'AWS',
  bytedance: 'ByteDance',
  moonshot: 'Moonshot',
  minimax: 'MiniMax',
  baidu: 'Baidu',
  tencent: 'Tencent',
  huawei: 'Huawei',
  yi: 'Yi',
  zhipu: 'Zhipu AI',
  together: 'Together AI',
  fireworks: 'Fireworks AI',
};

// Urutan menentukan pemenang saat beberapa pola cocok. Yang lebih khusus
// diletakkan lebih dulu (claude sebelum anthropic, meta-llama sebelum llama,
// azure sebelum microsoft).
/** @type {Array<[RegExp, string]>} */
const POLA = [
  [/claude|anthropic/i, 'claude'],
  [/\bopenai\b|\bchatgpt\b|\bgpt\b|\bgpt-|\bo[1-4][-_ ]/i, 'openai'],
  [/gemini|vertex|\bbard\b|google/i, 'gemini'],
  [/\bmeta\b|llama/i, 'meta'],
  [/mistral|mixtral|codestral|devstral|magistral/i, 'mistral'],
  [/deepseek/i, 'deepseek'],
  [/qwen|tongyi|dashscope/i, 'qwen'],
  [/stepfun|step[-_]\d/i, 'stepfun'],
  [/\bgroq\b/i, 'groq'],
  [/\bxai\b|\bgrok\b/i, 'xai'],
  [/cohere|command[-_]r/i, 'cohere'],
  [/perplexity|\bsonar\b/i, 'perplexity'],
  [/hugging\s?face|\bhf\b/i, 'huggingface'],
  [/ollama/i, 'ollama'],
  [/openrouter/i, 'openrouter'],
  [/nvidia|nemotron/i, 'nvidia'],
  [/azure/i, 'azure'],
  [/microsoft|\bphi[-_]?\d/i, 'microsoft'],
  [/\baws\b|bedrock|nova[-_](micro|pro|lite|premier)/i, 'aws'],
  [/bytedance|doubao|seed[-_]?\d/i, 'bytedance'],
  [/moonshot|\bkimi\b/i, 'moonshot'],
  [/minimax|abab/i, 'minimax'],
  [/baidu|ernie|wenxin/i, 'baidu'],
  [/tencent|hunyuan/i, 'tencent'],
  [/huawei|pangu/i, 'huawei'],
  [/\byi\b|01\.?ai/i, 'yi'],
  [/zhipu|\bglm\b|chatglm/i, 'zhipu'],
  [/together/i, 'together'],
  [/fireworks/i, 'fireworks'],
];

// Kembalikan { slug, label } atau null bila tidak dikenali. Dahulukan label
// provider, lalu id model — banyak router memberi label generik.
export function cariLogo(...teks) {
  const gabung = teks.filter(Boolean).join(' ').trim();
  if (!gabung) return null;
  for (const [pola, slug] of POLA) {
    if (pola.test(gabung)) return { slug, label: LABEL_LOGO[slug] || slug };
  }
  return null;
}