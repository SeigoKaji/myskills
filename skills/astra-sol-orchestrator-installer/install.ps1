# Windows PowerShell 5.1+ / PowerShell 7+. Run without administrator privileges.
[CmdletBinding()]
param(
    [ValidateSet('install', 'status', 'uninstall', 'restore')]
    [string]$Action = 'install',
    [switch]$DryRun,
    [switch]$ReplaceModified,
    [string]$BackupId,
    [ValidateRange(1, 8)]
    [int]$MaxParallel,
    [string]$PythonExe,
    [switch]$DiagnosePython
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$arguments = @((Join-Path $PSScriptRoot 'install.py'), '--action', $Action)
if ($DryRun) { $arguments += '--dry-run' }
if ($ReplaceModified) { $arguments += '--replace-modified' }
if ($BackupId) { $arguments += @('--backup-id', $BackupId) }
if ($PSBoundParameters.ContainsKey('MaxParallel')) { $arguments += @('--max-parallel', [string]$MaxParallel) }
$probeFile = Join-Path $PSScriptRoot 'tools/probe_python.py'
if (-not (Test-Path -LiteralPath $probeFile -PathType Leaf)) {
    throw 'tools/probe_python.py is missing. Extract the complete ZIP. No Codex files were changed.'
}

function Test-AstraPython {
    param([string]$Executable, [string[]]$Prefix = @())
    # Capture native stderr for diagnosis rather than hiding every failure.
    $ErrorActionPreference = 'Continue'
    $PSNativeCommandUseErrorActionPreference = $false
    try {
        $lines = @(& $Executable @Prefix -I -B $probeFile 2>&1)
        $exitCode = $LASTEXITCODE
    } catch {
        return [pscustomobject]@{ Ok = $false; Detail = $_.Exception.Message; Info = $null }
    }
    $info = $null
    foreach ($line in $lines) {
        $text = [string]$line
        if ($text.StartsWith('ASTRA_PYTHON_PROBE:')) {
            try { $info = $text.Substring(19) | ConvertFrom-Json -ErrorAction Stop }
            catch { $info = $null }
        }
    }
    try {
        if ($null -ne $info) {
            $detail = 'Python {0}; {1}; {2}' -f ($info.version -join '.'), $info.executable, $info.reason
            $ok = ($exitCode -eq 0 -and $info.ok -eq $true)
            if ([Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT -and $info.platform -ne 'win32') {
                $ok = $false
                $detail += '; a Windows interpreter is required here, not a WSL interpreter.'
            }
            return [pscustomobject]@{ Ok = $ok; Detail = $detail; Info = $info }
        }
    } catch {
        # Unexpected probe output must not be mistaken for a valid interpreter.
    }
    $detail = 'Probe failed (exit {0}): {1}' -f $exitCode, (($lines | ForEach-Object { [string]$_ }) -join ' | ')
    return [pscustomobject]@{ Ok = $false; Detail = $detail; Info = $null }
}

# Process-local only. Restore on all exits. Do not enable runtime downloads or
# persist any environment, PATH, execution-policy or registry changes.
$envNames = @('PYTHON_MANAGER_AUTOMATIC_INSTALL', 'PYLAUNCHER_ALLOW_INSTALL')
$savedEnv = @{}
foreach ($name in $envNames) { $savedEnv[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
try {
    [Environment]::SetEnvironmentVariable('PYTHON_MANAGER_AUTOMATIC_INSTALL', '0', 'Process')
    [Environment]::SetEnvironmentVariable('PYLAUNCHER_ALLOW_INSTALL', $null, 'Process')

    $candidates = @()
    $seen = @{}
    if ($PythonExe) {
        if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
            throw "PythonExe does not name an existing file: $PythonExe. No Codex files were changed."
        }
        $resolved = Resolve-Path -LiteralPath $PythonExe
        if ($resolved.Provider.Name -ne 'FileSystem') { throw 'PythonExe must be a filesystem path.' }
        $candidates += @{ Executable = $resolved.ProviderPath; Prefix = @() }
    } else {
        foreach ($name in @('py', 'python', 'python3')) {
            $commands = @(Get-Command $name -CommandType Application -All -ErrorAction SilentlyContinue)
            if ($DiagnosePython -and $commands.Count -eq 0) { Write-Host "NOT FOUND on PATH: $name" }
            foreach ($cmd in $commands) {
                if ($seen.ContainsKey($cmd.Source)) { continue }
                $seen[$cmd.Source] = $true
                $prefix = @()
                if ($name -eq 'py') { $prefix = @('-3') }
                $candidates += @{ Executable = $cmd.Source; Prefix = $prefix }
            }
        }
    }

    if ($DiagnosePython) { Write-Host ('PowerShell: {0}' -f $PSVersionTable.PSVersion) }
    $chosen = $null
    $failures = @()
    foreach ($candidate in $candidates) {
        $prefix = @($candidate.Prefix)
        $result = Test-AstraPython -Executable $candidate.Executable -Prefix $prefix
        $label = '{0} {1}' -f $candidate.Executable, ($prefix -join ' ')
        if ($DiagnosePython) {
            $status = if ($result.Ok) { 'OK' } else { 'NOT USABLE' }
            Write-Host ("{0}: {1}`n  {2}" -f $status, $label.Trim(), $result.Detail)
        }
        if ($result.Ok) {
            if ($null -eq $chosen) { $chosen = $candidate; $chosen['Info'] = $result.Info }
            if (-not $DiagnosePython) { break }
        } else { $failures += ('{0}: {1}' -f $label.Trim(), $result.Detail) }
    }

    if ($null -eq $chosen) {
        foreach ($failure in $failures) { Write-Host $failure }
        throw @'
No usable Python 3.11+ was detected through the tested commands.
This does not prove Python is absent from this PC.
Use -DiagnosePython to inspect failures, or -PythonExe with an approved python.exe path.
No Codex files were changed. This installer does not install Python.
'@
    }
    Write-Host ('Using Python {0}: {1}' -f ($chosen.Info.version -join '.'), $chosen.Info.executable)
    if ($DiagnosePython) {
        Write-Host 'Diagnosis only. The installer was not run; no Codex files were changed.'
        return
    }
    $prefix = @($chosen.Prefix)
    & $chosen.Executable @prefix -I -B @arguments
    $code = $LASTEXITCODE
    if ($code -ne 0) {
        throw "Installer returned exit code $code. Read the preceding ERROR; do not assume installation succeeded."
    }
} finally {
    foreach ($name in $envNames) { [Environment]::SetEnvironmentVariable($name, $savedEnv[$name], 'Process') }
}
