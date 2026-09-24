# Launcher DEMO Vanna POC (M11) - membungkus `run_demo.py`.
#
# Tugas:
#   1. Dekripsi kredensial LLM dari core DB `ai_configs` (Fernet) lewat venv backend.
#   2. Suntikkan kredensial + konfigurasi demo ke environment variable proses ini.
#      KEY TIDAK PERNAH ditulis ke file.
#   3. Jalankan `run_demo.py` dengan venv-vanna (port terpisah dari platform 8000).
#
# Contoh:
#   pwsh -NoProfile -File backend\poc_vanna\_jalankan_demo.ps1
#   pwsh -NoProfile -File backend\poc_vanna\_jalankan_demo.ps1 -Port 9100 -Cek
#   pwsh -NoProfile -File backend\poc_vanna\_jalankan_demo.ps1 -User budi -Password 'rahasia-ku'
#
# CATATAN KEAMANAN: default user/sandi di bawah HANYA untuk demo lokal
# (server bind 127.0.0.1). Untuk demo yang bisa diakses jaringan lain, WAJIB
# lewatkan -User/-Password eksplisit.
param(
  [string]$BindHost = "127.0.0.1",
  [int]$Port = 9000,
  [string]$User = "demo",
  [string]$Password = "",
  [int]$Konkurensi = 1,
  [int]$Timeout = 300,
  [int]$MaxIter = 6,
  [switch]$Cek
)

$ErrorActionPreference = 'Stop'
$pocDir = $PSScriptRoot
$backend = Split-Path $pocDir -Parent
$root = Split-Path $backend -Parent

$pyBackend = Join-Path $backend ".venv\Scripts\python.exe"
$pyVanna = Join-Path $backend ".venv-vanna\Scripts\python.exe"
$helper = Join-Path $pocDir "_kredensial_llm.py"
$script = Join-Path $pocDir "run_demo.py"

foreach ($p in @($pyBackend, $pyVanna, $helper, $script)) {
  if (-not (Test-Path $p)) { throw "Tidak ditemukan: $p" }
}

if (-not $Password) {
  # Default demo (lokal saja). Ganti lewat -Password untuk demo terbuka.
  $Password = "demo-vanna-2025"
  Write-Host "[demo] PERINGATAN: memakai sandi demo bawaan. Untuk akses non-lokal, lewatkan -Password." -ForegroundColor Yellow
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
$env:POC_PAKAI_KB = "1"        # KB wajib aktif untuk demo
$env:POC_VERIFIER = "1"        # verifier 6 gerbang wajib aktif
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
Write-Host ""

if ($Cek) {
  & $pyVanna $script --cek
} else {
  & $pyVanna $script
}
exit $LASTEXITCODE
