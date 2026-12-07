$ErrorActionPreference = 'Stop'
$racine = Split-Path -Parent $PSScriptRoot
& (Join-Path $racine 'collecte/recuperar-csvs.ps1')
python (Join-Path $PSScriptRoot 'analyser.py')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
