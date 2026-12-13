param([switch]$InstallHook)

$ErrorActionPreference = 'Stop'
$helper = Join-Path $PSScriptRoot '../scripts/quality/restore-skills.cjs'
if ($InstallHook) {
    & node $helper --install-hook
} else {
    & node $helper
}
if ($LASTEXITCODE -ne 0) { throw 'Could not restore all project skill links.' }
