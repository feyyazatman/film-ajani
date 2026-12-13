# PreToolUse (Bash|PowerShell): geri donusu olmayan komutlari engeller.
# Girdi: stdin'de hook JSON'u. Engellemek icin permissionDecision=deny yazar; aksi halde sessiz cikar.
# Kural tabanli bir emniyet agidir, guvenlik siniri degildir.
# (PowerShell 5.1 BOM'suz dosyayi ANSI okudugu icin mesajlar ASCII.)
$ErrorActionPreference = 'Stop'
try {
    $raw = New-Object IO.StreamReader([Console]::OpenStandardInput(), [Text.Encoding]::UTF8)
    $data = $raw.ReadToEnd() | ConvertFrom-Json
    $cmd = [string]$data.tool_input.command
} catch {
    [Console]::Error.WriteLine('block-destructive: hook girdisi okunamadi, komut engellendi.')
    exit 2
}

function Deny-Command([string]$reason) {
    @{ hookSpecificOutput = @{ hookEventName = 'PreToolUse'; permissionDecision = 'deny'
        permissionDecisionReason = "block-destructive: $reason" } } | ConvertTo-Json -Compress -Depth 4
    exit 0
}

$always = @{
    'git\s+reset\s+.*--hard'                   = 'git reset --hard kaydedilmemis isi siler.'
    'git\s+push\s+.*(--force(?!-with)|\s-f\b)' = 'zorla push yasak.'
    'git\s+clean\s+.*-[a-z]*f'                 = 'git clean -f izlenmeyen dosyalari siler.'
    'git\s+checkout\s+--\s'                    = 'git checkout -- degisiklikleri siler.'
    '\b(Format-Volume|Clear-Disk|diskpart)\b'  = 'disk islemleri yasak.'
}
foreach ($pattern in $always.Keys) {
    if ($cmd -match $pattern) { Deny-Command $always[$pattern] }
}

# Her alt komut ayri incelenir: ozyinelemeli silme yalnizca uretilen klasorlerde serbesttir.
$verb = '(?:^|[\s({])(Remove-Item|rm|ri|rmdir|rd|del|erase)(?=\s|$)'
$recursive = '(\s-r[a-z]*\b|\s/s\b|\s--recursive\b)'
$generated = '^(\.\\)?(dist|build|\.venv|\.pytest_cache|__pycache__|\.claude\\\.state)(\\[^*]*)?$'
foreach ($part in ($cmd -split '(?:;|&&|\|\||\||\r?\n)')) {
    if ($part -notmatch $verb) { continue }
    if ($part -notmatch $recursive) { continue }
    $rest = $part.Substring($part.IndexOf($Matches[0]))
    $rest = ($part -split $verb, 2)[-1]
    $targets = @($rest -split '[\s,]+' |
        ForEach-Object { $_.Trim('"', "'", ')', '}').Replace('/', '\') } |
        Where-Object { $_ -and $_ -notmatch '^(-|\\[sqf]$|SilentlyContinue$|Stop$|\$(true|false)$)' })
    if ($targets.Count -eq 0) { Deny-Command 'hedefi acikca yazilmamis ozyinelemeli silme (pipe/degisken) yasak.' }
    foreach ($t in $targets) {
        if ($t -match '\.\.' -or $t -notmatch $generated) {
            Deny-Command "'$t' ozyinelemeli silinemez. Yalnizca dist, build, .venv, .pytest_cache, __pycache__ serbest."
        }
    }
}
exit 0
