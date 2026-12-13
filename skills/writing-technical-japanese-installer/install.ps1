# Windows PowerShell 5.1 or PowerShell 7. All arguments are passed to install.py.
$ErrorActionPreference = 'Stop'
$oldAutoInstall = $env:PYTHON_MANAGER_AUTOMATIC_INSTALL
$oldAllowInstall = $env:PYLAUNCHER_ALLOW_INSTALL
$oldAlwaysInstall = $env:PYLAUNCHER_ALWAYS_INSTALL
try {
    $env:PYTHON_MANAGER_AUTOMATIC_INSTALL = '0'
    $env:PYLAUNCHER_ALLOW_INSTALL = $null
    $env:PYLAUNCHER_ALWAYS_INSTALL = $null
    foreach ($name in @('py', 'python', 'python3')) {
        $runner = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $runner) { continue }
        $prefix = @()
        if ($name -eq 'py') { $prefix = @('-3') }
        & $runner.Source @prefix -I -B -c 'import sys; sys.exit(sys.version_info < (3, 8))' *> $null
        if ($LASTEXITCODE -eq 0) {
            & $runner.Source @prefix -I -B (Join-Path $PSScriptRoot 'install.py') @args
            exit $LASTEXITCODE
        }
    }
    Write-Error 'Python 3.8 or newer is required. Check py or python on PATH.'
    exit 1
} finally {
    $env:PYTHON_MANAGER_AUTOMATIC_INSTALL = $oldAutoInstall
    $env:PYLAUNCHER_ALLOW_INSTALL = $oldAllowInstall
    $env:PYLAUNCHER_ALWAYS_INSTALL = $oldAlwaysInstall
}
