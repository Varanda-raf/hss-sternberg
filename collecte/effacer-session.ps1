[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param (
    [Parameter(Mandatory)]
    [ValidatePattern('^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')]
    [string]$SessionId
)

$ErrorActionPreference = 'Stop'
$SessionId = $SessionId.ToLowerInvariant()
if (!$PSCmdlet.ShouldProcess($SessionId, 'Effacer cette session de la collecte et des copies locales')) { return }

$racineDonnees = Join-Path (Split-Path -Parent $PSScriptRoot) 'data'
$configuration = Get-Content -Raw -LiteralPath (Join-Path $racineDonnees '.collector-local.json') | ConvertFrom-Json
$cle = [Net.NetworkCredential]::new('', (ConvertTo-SecureString -String $configuration.admin_protected)).Password
$adresse = $configuration.endpoint + '?sessionId=' + $SessionId
Invoke-RestMethod -Uri $adresse -Method Delete -Headers @{ 'X-Collector-Key' = $cle } -TimeoutSec 20 | Out-Null

foreach ($dossier in @('piloto', 'coleta')) {
    $repertoire = Join-Path $racineDonnees $dossier
    if (Test-Path -LiteralPath $repertoire) {
        Get-ChildItem -LiteralPath $repertoire -File -Filter "sternberg-*-${SessionId}.csv" |
            ForEach-Object { Remove-Item -LiteralPath $_.FullName }
    }
}
& (Join-Path $PSScriptRoot 'recuperar-csvs.ps1')
