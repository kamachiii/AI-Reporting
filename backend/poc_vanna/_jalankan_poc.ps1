# Launcher POC Vanna (M3-A/M3-B).
#
# Tugas:
#   1. Dekripsi kredensial LLM dari core DB `ai_configs` (Fernet) lewat venv backend.
#   2. Suntikkan ke environment variable proses ini (KEY TIDAK PERNAH ditulis ke file).
#   3. Jalankan script POC dengan venv-vanna.
#
# Contoh:
#   .\backend\poc_vanna\_jalankan_poc.ps1 -Script 02b_generate_noverifier.py
#   .\backend\poc_vanna\_jalankan_poc.ps1 -Script 02a_generate_verifier.py -Pertanyaan "berapa total penjualan 2025" -Timeout 180
param(
  [Parameter(Mandatory = $true)][string]$Script,
  [string]$Pertanyaan = "",
  [int]$Timeout = 300,
  [int]$MaxIter = 6,
  [int]$Jeda = 5,
  [string]$Out = "",
  [switch]$TanpaKb
)

$ErrorActionPreference = 'Stop'
$pocDir = $PSScriptRoot
$backend = Split-Path $pocDir -Parent
$root = Split-Path $backend -Parent

$pyBackend = Join-Path $backend ".venv\Scripts\python.exe"
$pyVanna = Join-Path $backend ".venv-vanna\Scripts\python.exe"
$helper = Join-Path $pocDir "_kredensial_llm.py"

foreach ($p in @($pyBackend, $pyVanna, $helper)) {
  if (-not (Test-Path $p)) { throw "Tidak ditemukan: $p" }
}

# --- kredensial: ditangkap ke variabel, TIDAK dicetak ---
$baris = (& $pyBackend $helper) -join ""
if (-not $baris -or $baris -notmatch "`t") { throw "Gagal mengambil kredensial LLM dari ai_configs." }
$bagian = $baris.Trim().Split("`t")
$env:POC_LLM_API_KEY = $bagian[0].Trim()
$env:POC_LLM_BASE_URL = $bagian[1].Trim()
$env:POC_LLM_MODEL = $bagian[2].Trim()
$env:POC_TIMEOUT = "$Timeout"
$env:POC_MAX_ITER = "$MaxIter"
$env:POC_JEDA = "$Jeda"
if ($Pertanyaan) { $env:POC_PERTANYAAN = $Pertanyaan } else { Remove-Item Env:POC_PERTANYAAN -ErrorAction SilentlyContinue }
if ($Out) { $env:POC_OUT = $Out } else { Remove-Item Env:POC_OUT -ErrorAction SilentlyContinue }
if ($TanpaKb) { $env:POC_PAKAI_KB = "0" } else { $env:POC_PAKAI_KB = "1" }

Write-Host "[launcher] script   : $Script"
Write-Host "[launcher] LLM      : $($env:POC_LLM_MODEL) @ $($env:POC_LLM_BASE_URL)"
Write-Host "[launcher] key      : <tersuntik ke env, panjang $($env:POC_LLM_API_KEY.Length), tidak ditulis ke file>"
Write-Host "[launcher] timeout  : ${Timeout}s/pertanyaan, max_iter=$MaxIter"
Write-Host "[launcher] KB       : $(if ($TanpaKb) { 'TIDAK AKTIF (kontrol)' } else { 'AKTIF' })"
Write-Host ""

& $pyVanna (Join-Path $pocDir $Script)
exit $LASTEXITCODE
