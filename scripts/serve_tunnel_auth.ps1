#requires -Version 5.1
param([switch]$CheckOnly, [switch]$Pinggy)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root 'backend\venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw "找不到 Python：$python" }
$arguments = @('-u', (Join-Path $PSScriptRoot 'tunnel_runner.py'))
if ($CheckOnly) { $arguments += '--check' }
if ($Pinggy) { $arguments += '--pinggy' }
& $python @arguments
exit $LASTEXITCODE
