# Stop: kod son basarili testten sonra degistiyse bitirmeyi BIR KEZ engeller.
# Durma kosulu: stop_hook_active true ise (zaten bir kez engellendi) her durumda izin verir.
# Basari isareti: .claude/.state/tests-ok (quality-check.ps1 yazar).
$ErrorActionPreference = 'Stop'
try {
    $data = [Console]::In.ReadToEnd() | ConvertFrom-Json
    if ($data.stop_hook_active) { exit 0 }

    $root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
    $marker = Join-Path $root '.claude\.state\tests-ok'
    $since = if (Test-Path $marker) { (Get-Item $marker).LastWriteTimeUtc } else { $null }
    # Isaret hic yoksa (taze kopya) engelleme: degisiklik olup olmadigi bilinemez.
    if (-not $since) { exit 0 }

    $changed = Get-ChildItem (Join-Path $root 'film_ajani'), (Join-Path $root 'tests'), (Join-Path $root 'ajan') -Recurse -File |
        Where-Object { $_.FullName -notmatch '__pycache__' -and $_.LastWriteTimeUtc -gt $since } |
        Select-Object -First 1
    if ($changed) {
        @{ decision = 'block'
           reason = "Kod son basarili testten sonra degisti ($($changed.Name)). code-quality-check skill'ini calistir; basarisizsa duzeltip en fazla 3 kez dene, olmazsa kullaniciya bildir." } |
            ConvertTo-Json -Compress
    }
} catch {
    [Console]::Error.WriteLine("require-tests: $($_.Exception.Message)")
}
exit 0
