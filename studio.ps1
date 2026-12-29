# Studio launcher for Windows PowerShell. Usage: .\studio.ps1 [start|build|status|stop|legacy] [--dev] [--no-browser]
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"
Set-Location -LiteralPath $PSScriptRoot
$candidates = @(
    (Join-Path $PSScriptRoot ".venv\Scripts\python.exe"),
    (Join-Path $PSScriptRoot ".venv\bin\python")
)
$py = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $py) {
    Write-Host "Chưa có môi trường Python của dự án (.venv)."
    Write-Host "Chạy: uv sync --frozen   (xem docs\migration\WINDOWS_HANDOFF.md)"
    exit 1
}
& $py -X utf8 -m app.studio.launcher @args
exit $LASTEXITCODE
