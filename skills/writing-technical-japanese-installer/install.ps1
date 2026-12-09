# Install writing-technical-japanese for Claude Code and Codex (Windows).
# Run:  powershell -ExecutionPolicy Bypass -File .\install.ps1
# Re-running is safe: the skill is replaced and the instruction block is updated, not duplicated.
$ErrorActionPreference = 'Stop'

$here  = Split-Path -Parent $MyInvocation.MyCommand.Path
$name  = 'writing-technical-japanese'
$begin = "<!-- ${name}:begin -->"
$end   = "<!-- ${name}:end -->"
$utf8  = New-Object System.Text.UTF8Encoding($false)   # UTF-8 without BOM

# 1. Skill folders
foreach ($dir in "$env:USERPROFILE\.claude\skills", "$env:USERPROFILE\.agents\skills") {
    New-Item -ItemType Directory -Force $dir | Out-Null
    $dest = Join-Path $dir $name
    if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
    Copy-Item -Recurse (Join-Path $here $name) $dest
    Write-Host "skill   -> $dest"
}

# 2. Always-on instructions
$codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { "$env:USERPROFILE\.codex" }
$codexFile = Join-Path $codexHome 'AGENTS.md'
$override  = Join-Path $codexHome 'AGENTS.override.md'
if ((Test-Path $override) -and ((Get-Item $override).Length -gt 0)) { $codexFile = $override }

$short = [System.IO.File]::ReadAllText((Join-Path $here 'short.md'), $utf8)
$block = "$begin`n$($short.TrimEnd())`n$end`n"

foreach ($f in "$env:USERPROFILE\.claude\CLAUDE.md", $codexFile) {
    New-Item -ItemType Directory -Force (Split-Path -Parent $f) | Out-Null
    $text = ''
    if (Test-Path $f) { $text = [System.IO.File]::ReadAllText($f, $utf8) }
    $pattern = '(?s)' + [regex]::Escape($begin) + '.*?' + [regex]::Escape($end) + '\r?\n?'
    $text = [regex]::Replace($text, $pattern, '')
    if ($text.Trim().Length -gt 0) { $text = $text.TrimEnd() + "`n`n" } else { $text = '' }
    [System.IO.File]::WriteAllText($f, $text + $block, $utf8)
    Write-Host "rules   -> $f"
}

Write-Host 'Done. Restart Claude Code and Codex.'
