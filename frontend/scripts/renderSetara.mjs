// Uji render setara 4.4: render SSR AssistantAnswerCard untuk sampel jawaban nyata, tulis markup per sampel.
// Pakai (dari frontend/): node scripts/renderSetara.mjs . <sampel.json> <keluar.json>
// Sampel = [{id, question, answer}] dari messages.content asisten di core DB lokal (baca-saja, tidak di-commit).
// Jalankan sebelum dan sesudah refaktor kartu jawaban, lalu bandingkan berkas keluaran (cmp). Review 4.4.
import { createRequire } from 'node:module';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [, , FRONT, SAMPEL, KELUAR] = process.argv;
const req = createRequire(join(FRONT, 'package.json'));
const imp = (m) => import(pathToFileURL(req.resolve(m)).href);
const { createServer } = await imp('vite');
const React = await imp('react');
const { prerenderToNodeStream } = await imp('react-dom/static');

globalThis.window ??= undefined;
const server = await createServer({ root: FRONT, logLevel: 'error', server: { middlewareMode: true, hmr: false }, appType: 'custom' });
const mod = await server.ssrLoadModule('/src/components/User/AssistantAnswerCard.jsx');
const Kartu = mod.default;

async function render(el) {
  const { prelude } = await prerenderToNodeStream(el);
  let html = '';
  for await (const c of prelude) html += c;
  return html;
}

const sampel = JSON.parse(readFileSync(SAMPEL, 'utf8'));
const hasil = {};
let gagal = 0;
for (const s of sampel) {
  try {
    hasil[s.id] = await render(React.createElement(Kartu, { answer: s.answer, question: s.question, branchCode: 'TST_01', onAsk: () => {}, onPilihKlarifikasi: () => {} }));
  } catch (e) {
    gagal += 1;
    hasil[s.id] = 'GALAT: ' + String(e && e.message).slice(0, 200);
  }
}
writeFileSync(KELUAR, JSON.stringify(hasil));
const panjang = Object.values(hasil).reduce((a, h) => a + h.length, 0);
console.log(`sampel ${sampel.length}, galat ${gagal}, total markup ${panjang}`);
await server.close();
