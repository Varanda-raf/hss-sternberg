[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param (
    [Parameter(Mandatory)]
    [ValidatePattern('^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')]
    [string]$SessionId
)

$ErrorActionPreference = 'Stop'
$SessionId = $SessionId.ToLowerInvariant()
if (!$PSCmdlet.ShouldProcess($SessionId, 'Effacer cette session de la collecte et des copies locales')) { return }

$dataRoot = Join-Path (Split-Path -Parent $PSScriptRoot) 'data'
$configuration = Get-Content -Raw -LiteralPath (Join-Path $dataRoot '.collector-local.json') | ConvertFrom-Json
$key = [Net.NetworkCredential]::new('', (ConvertTo-SecureString -String $configuration.admin_protected)).Password
$address = $configuration.endpoint + '?sessionId=' + $SessionId
Invoke-RestMethod -Uri $address -Method Delete -Headers @{ 'X-Collector-Key' = $key } -TimeoutSec 20 | Out-Null

foreach ($folder in @('piloto', 'coleta')) {
    $directory = Join-Path $dataRoot $folder
    if (Test-Path -LiteralPath $directory) {
        Get-ChildItem -LiteralPath $directory -File -Filter "sternberg-*-${SessionId}.csv" |
            ForEach-Object { Remove-Item -LiteralPath $_.FullName }
    }
}
& (Join-Path $PSScriptRoot 'recuperar-csvs.ps1')
