# Temiz derleme + self-test + pencere kontrolu. En fazla $MaxAttempts basarisiz deneme.
# Cikis: 0 basarili, 1 basarisiz, 3 deneme siniri doldu.
param([int]$MaxAttempts = 3, [switch]$Reset)
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
Set-Location $root
$state = Join-Path $root '.claude\.state'
New-Item -ItemType Directory -Force $state | Out-Null
$counter = Join-Path $state 'build-failures'
if ($Reset -and (Test-Path $counter)) { Remove-Item $counter }
$failures = if (Test-Path $counter) { [int](Get-Content $counter) } else { 0 }
if ($failures -ge $MaxAttempts) {
    Write-Output "DUR: $failures basarisiz deneme. Tekrar deneme, kullaniciya bildir (-Reset sayaci sifirlar)."
    exit 3
}

function Stop-Failed([string]$msg) {
    Set-Content $counter ($failures + 1)
    Write-Output "HATA (deneme $($failures + 1)/$MaxAttempts): $msg"
    exit 1
}

$exe = Join-Path $root 'dist\FilmAjani\FilmAjani.exe'
if (Get-Process FilmAjani -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }) {
    Write-Output 'HATA: FilmAjani.exe acik; kapatilmadan dist silinemez (deneme sayilmadi).'
    exit 1
}
foreach ($d in 'dist', 'build') {
    if (Test-Path $d) { Remove-Item -Recurse -Force $d -ErrorAction Stop }
}

$log = Join-Path $state 'pyinstaller.log'
cmd /c ".venv\Scripts\pyinstaller.exe FilmAjani.spec --noconfirm --clean > `"$log`" 2>&1"
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $exe)) {
    Get-Content $log -Tail 25
    Stop-Failed "PyInstaller basarisiz (tam gunluk: $log)"
}

# Self-test: paketlenmis kaynaklar, veritabani, Claude baglantisi ve film araclari (mesaj gonderilmez)
$result = Join-Path $state 'selftest.json'
if (Test-Path $result) { Remove-Item $result }
$p = Start-Process $exe -ArgumentList '--self-test', "`"$result`"" -PassThru
if (-not $p.WaitForExit(240000)) { $p.Kill(); Stop-Failed 'self-test 240 sn icinde bitmedi' }
if (Test-Path $result) { Get-Content $result -Encoding UTF8 }
if ($p.ExitCode -ne 0) { Stop-Failed "self-test cikis kodu $($p.ExitCode)" }

# Pencere: normal acilis, 20 sn sonra ana pencere basligi dogru mu
$p = Start-Process $exe -PassThru
Start-Sleep -Seconds 20
$p.Refresh()
$title = if ($p.HasExited) { '' } else { $p.MainWindowTitle }
if (-not $p.HasExited) {
    $p.CloseMainWindow() | Out-Null
    if (-not $p.WaitForExit(20000)) { $p.Kill() }
}
if ($title -ne 'Film Ajan' + [char]0x0131) { Stop-Failed "pencere acilmadi (baslik: '$title')" }

if (Test-Path $counter) { Remove-Item $counter }
Write-Output "TAMAM: $exe"
exit 0
