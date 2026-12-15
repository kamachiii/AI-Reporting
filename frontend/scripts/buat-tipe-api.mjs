// Membuat src/types/api.generated.ts dari skema OpenAPI backend, TANPA menjalankan server dan tanpa menyentuh database:
// app.openapi() dibaca langsung dari kode FastAPI. Jalankan dari frontend/: npm run tipe:api
// Hasilnya di-commit; jalankan ulang bila model request/response backend berubah.
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import openapiTS, { astToString } from 'openapi-typescript'

const akar = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const backend = resolve(akar, '..', 'backend')
const python = process.platform === 'win32' ? join(backend, '.venv', 'Scripts', 'python.exe') : join(backend, '.venv', 'bin', 'python')

const kerja = mkdtempSync(join(tmpdir(), 'openapi-'))
const berkasSkema = join(kerja, 'openapi.json')
try {
  execFileSync(python, ['-c', 'import json,sys; from app.main import app; json.dump(app.openapi(), open(sys.argv[1], "w", encoding="utf-8"))', berkasSkema], {
    cwd: backend,
    stdio: ['ignore', 'ignore', 'inherit'],
  })
  const skema = JSON.parse(readFileSync(berkasSkema, 'utf8'))
  const ast = await openapiTS(pathToFileURL(berkasSkema))
  const kepala = '// BERKAS HASIL GENERATE: jangan diubah tangan. Buat ulang dengan `npm run tipe:api` (lihat scripts/buat-tipe-api.mjs).\n'
  writeFileSync(join(akar, 'src', 'types', 'api.generated.ts'), kepala + astToString(ast), 'utf8')
  const operasi = Object.values(skema.paths).flatMap((p) => Object.keys(p).filter((m) => ['get', 'post', 'put', 'patch', 'delete'].includes(m)))
  console.log(`ok: ${operasi.length} operasi, ${Object.keys(skema.components?.schemas ?? {}).length} skema`)
} finally {
  rmSync(kerja, { recursive: true, force: true })
}
