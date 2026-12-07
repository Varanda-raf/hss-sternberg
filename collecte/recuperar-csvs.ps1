$ErrorActionPreference = 'Stop'
$racineDonnees = Join-Path (Split-Path -Parent $PSScriptRoot) 'data'
$configuration = Get-Content -Raw -LiteralPath (Join-Path $racineDonnees '.collector-local.json') | ConvertFrom-Json
$cle = [Net.NetworkCredential]::new('', (ConvertTo-SecureString -String $configuration.admin_protected)).Password
$entetes = @{ 'X-Collector-Key' = $cle }
$encodage = [Text.UTF8Encoding]::new($false)
$participants = [Collections.Generic.List[object]]::new()
$totalNouveaux = 0
$curseur = ''

function Format-TexteTableur([string]$valeur) {
    if ($valeur -match '^\s*[=+\-@]') { return "'" + $valeur }
    return $valeur
}

do {
    $adresse = $configuration.endpoint
    if ($curseur) { $adresse += '?after=' + [uri]::EscapeDataString($curseur) }
    $page = Invoke-RestMethod -Uri $adresse -Headers $entetes -TimeoutSec 20
    foreach ($resultat in $page.results) {
        if ($resultat.file_name -notmatch '^sternberg-(pilot|study)-(presentiel|distance)-(digits|symbols)-[0-9a-f-]{36}\.csv$') {
            throw 'Le collecteur a renvoyé un nom de fichier inattendu.'
        }
        if ($resultat.email) {
            $participants.Add([pscustomobject]@{
                session_id = $resultat.session_id
                nome = Format-TexteTableur $resultat.name
                email = Format-TexteTableur $resultat.email
                email_repetido = if ($resultat.repeated_email) { 'sim' } else { 'não' }
                recebido_em_utc = ([datetimeoffset]$resultat.received_at).UtcDateTime.ToString('o')
            })
        }
        $dossier = if ($resultat.file_name.StartsWith('sternberg-pilot-')) { 'piloto' } else { 'coleta' }
        $destination = Join-Path $racineDonnees $dossier
        New-Item -ItemType Directory -Path $destination -Force | Out-Null
        $chemin = Join-Path $destination $resultat.file_name
        if (!(Test-Path -LiteralPath $chemin)) {
            $temporaire = Join-Path $destination ([guid]::NewGuid().ToString() + '.tmp')
            try {
                [IO.File]::WriteAllText($temporaire, $resultat.csv_text, $encodage)
                [IO.File]::Move($temporaire, $chemin)
                $totalNouveaux++
            } catch [IO.IOException] {
                if (!(Test-Path -LiteralPath $chemin)) { throw }
            } finally {
                if (Test-Path -LiteralPath $temporaire) { Remove-Item -LiteralPath $temporaire }
            }
        }
    }
    $curseur = $page.next
} while ($curseur)

$dossierIdentites = Join-Path $racineDonnees 'identificacao'
if ($participants.Count -or (Test-Path -LiteralPath $dossierIdentites)) {
    New-Item -ItemType Directory -Path $dossierIdentites -Force | Out-Null
    $registre = Join-Path $dossierIdentites 'participantes.tsv'
    $temporaire = Join-Path $dossierIdentites ([guid]::NewGuid().ToString() + '.tmp')
    try {
        if ($participants.Count) {
            $participants | Export-Csv -LiteralPath $temporaire -Delimiter "`t" -Encoding utf8BOM
        } else {
            '"session_id"' + "`t" + '"nome"' + "`t" + '"email"' + "`t" + '"email_repetido"' + "`t" + '"recebido_em_utc"' |
                Set-Content -LiteralPath $temporaire -Encoding utf8BOM
        }
        [IO.File]::Move($temporaire, $registre, $true)
    } finally {
        if (Test-Path -LiteralPath $temporaire) { Remove-Item -LiteralPath $temporaire }
    }
    $doublons = @($participants | Where-Object email_repetido -eq 'sim').Count
    Write-Output "$($participants.Count) identification(s) enregistrée(s). $doublons session(s) avec une adresse e-mail en double."
}

Write-Output "$totalNouveaux nouveau(x) CSV enregistré(s)."
