# Derleme kontrolu + pytest. Basarida .claude/.state/tests-ok isaretini yazar (Stop hook'u okur).
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
Set-Location $root
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Write-Output 'HATA: .venv yok (CLAUDE.md > Ortam kurulumu).'; exit 2 }

& $py -m compileall -q film_ajani tests masaustu.py
if ($LASTEXITCODE -ne 0) { Write-Output 'HATA: derleme kontrolu'; exit 1 }
& $py -m pytest -q
if ($LASTEXITCODE -ne 0) { Write-Output 'HATA: pytest'; exit 1 }

New-Item -ItemType Directory -Force (Join-Path $root '.claude\.state') | Out-Null
Set-Content (Join-Path $root '.claude\.state\tests-ok') (Get-Date -Format o)
Write-Output 'TAMAM'
exit 0
