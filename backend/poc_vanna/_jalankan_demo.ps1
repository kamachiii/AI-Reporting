# Launcher DEMO Vanna POC (M11) - membungkus `run_demo.py`.
#
# Tugas:
#   1. Dekripsi kredensial LLM dari core DB `ai_configs` (Fernet) lewat venv backend.
#   2. Suntikkan kredensial + konfigurasi demo ke environment variable proses ini.
#      KEY TIDAK PERNAH ditulis ke file.
#   3. Jalankan `run_demo.py` dengan .venv backend (port terpisah dari platform 8000).
#
# Contoh:
#   pwsh -NoProfile -File backend\poc_vanna\_jalankan_demo.ps1
#   pwsh -NoProfile -File backend\poc_vanna\_jalankan_demo.ps1 -Port 9100 -Cek
#   pwsh -NoProfile -File backend\poc_vanna\_jalankan_demo.ps1 -User budi -Password 'rahasia-ku'
#
# CATATAN KEAMANAN: server HTTP demo hanya boleh bind ke loopback.
# Akses jaringan memerlukan terminasi TLS di depan server dan tidak didukung
# oleh launcher ini.
param(
  [string]$BindHost = "127.0.0.1",
  [int]$Port = 9000,
  [string]$User = "demo",
  [string]$Password = "",
  [int]$Konkurensi = 1,
  [int]$Timeout = 300,
  [int]$MaxIter = 6,
  [ValidateRange(0.0, 2.0)][double]$Temperature = 0.0,
  [switch]$GunakanMasterTST01,
  [switch]$Cek
)

$ErrorActionPreference = 'Stop'
$BindHost = $BindHost.Trim().ToLowerInvariant()
if ($BindHost -notin @('127.0.0.1', '::1', 'localhost')) {
  throw "Vanna demo hanya boleh bind ke localhost/loopback karena belum menyediakan TLS. Host '$BindHost' ditolak."
}
$pocDir = $PSScriptRoot
$backend = Split-Path $pocDir -Parent
$root = Split-Path $backend -Parent

$pyBackend = Join-Path $backend ".venv\Scripts\python.exe"
$helper = Join-Path $pocDir "_kredensial_llm.py"
$helperTenant = Join-Path $pocDir "_kredensial_tst01.py"
$script = Join-Path $pocDir "run_demo.py"

foreach ($p in @($pyBackend, $helper, $helperTenant, $script)) {
  if (-not (Test-Path $p)) { throw "Tidak ditemukan: $p" }
}

if (-not $Password) {
  # Kredensial demo (loopback saja; bind ke host jaringan akan ditolak).
  $Password = "demo-vanna-2025"
  Write-Host "[demo] PERINGATAN: memakai sandi demo bawaan untuk localhost." -ForegroundColor Yellow
}

# --- kredensial LLM: ditangkap ke variabel, TIDAK dicetak ---
$baris = (& $pyBackend $helper) -join ""
if (-not $baris -or $baris -notmatch "`t") { throw "Gagal mengambil kredensial LLM dari ai_configs." }
$bagian = $baris.Trim().Split("`t")
$env:POC_LLM_API_KEY = $bagian[0].Trim()
$env:POC_LLM_BASE_URL = $bagian[1].Trim()
$env:POC_LLM_MODEL = $bagian[2].Trim()

# --- konfigurasi POC ---
$env:POC_TIMEOUT = "$Timeout"
$env:POC_MAX_ITER = "$MaxIter"
$env:POC_TEMPERATURE = "$Temperature"
$env:POC_PAKAI_KB = "1"        # KB wajib aktif untuk demo
$env:POC_VERIFIER = "1"        # verifier 6 gerbang wajib aktif
if ($GunakanMasterTST01) {
  # Akses hanya backup lokal yang dipakai tenant TST_01; mode baca-saja di runner.
  $rawTenant = (& $pyBackend $helperTenant) -join ""
  if ($LASTEXITCODE -ne 0 -or -not $rawTenant) { throw "Gagal mengambil koneksi TST_01 lokal." }
  $tenantCfg = $rawTenant | ConvertFrom-Json
  $env:POC_DATA_TARGET = "master_tst01_readonly"
  $env:POC_MASTER_TST01_HOST = [string]$tenantCfg.host
  $env:POC_MASTER_TST01_PORT = [string]$tenantCfg.port
  $env:POC_MASTER_TST01_DATABASE = [string]$tenantCfg.database
  $env:POC_MASTER_TST01_USER = [string]$tenantCfg.user
  $env:POC_MASTER_TST01_PASSWORD = [string]$tenantCfg.password
  $tenantCfg = $null
  $rawTenant = $null
  Write-Host "[demo] dataset    : database lokal master TST_01 (read-only)"
} else {
  $env:POC_DATA_TARGET = "clone"
  Remove-Item Env:POC_MASTER_TST01_HOST, Env:POC_MASTER_TST01_PORT, Env:POC_MASTER_TST01_DATABASE, Env:POC_MASTER_TST01_USER, Env:POC_MASTER_TST01_PASSWORD -ErrorAction SilentlyContinue
}
Remove-Item Env:POC_PERTANYAAN -ErrorAction SilentlyContinue
Remove-Item Env:POC_OUT -ErrorAction SilentlyContinue

# --- konfigurasi demo (auth + port) ---
$env:VANNA_DEMO_HOST = $BindHost
$env:VANNA_DEMO_PORT = "$Port"
$env:VANNA_DEMO_USER = $User
$env:VANNA_DEMO_PASSWORD = $Password
$env:VANNA_DEMO_CONCURRENCY = "$Konkurensi"

Write-Host "[demo] script     : run_demo.py"
Write-Host "[demo] bind       : http://${BindHost}:${Port}"
Write-Host "[demo] basic auth : user='$User' (sandi tidak dicetak)"
Write-Host "[demo] LLM        : $($env:POC_LLM_MODEL) @ $($env:POC_LLM_BASE_URL)"
Write-Host "[demo] key        : <tersuntik ke env, panjang $($env:POC_LLM_API_KEY.Length), tidak ditulis ke file>"
Write-Host "[demo] KB/verifier: AKTIF / AKTIF (6 gerbang)"
Write-Host "[demo] temperature: $Temperature"
Write-Host ""

if ($Cek) {
  & $pyBackend $script --cek
} else {
  & $pyBackend $script
}
exit $LASTEXITCODE
