<#
.SYNOPSIS
Arrete le serveur local proprement : l'etat est enregistre avant la fermeture.
#>
. (Join-Path $PSScriptRoot 'commun.ps1')
$s = Get-Serveur
if (-not $s) { Write-Host 'MACROFLOW ne tourne pas.'; exit 0 }
try {
    Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$($s.Port)/shutdown" -TimeoutSec 5 | Out-Null
} catch {
    Write-Warning 'Le serveur ne repond pas : arret du processus.'
    Stop-Process -Id $s.Id
}
if ($s.Processus.WaitForExit(15000)) { Write-Host 'MACROFLOW est arrete.' } else { Write-Warning "Le processus $($s.Id) est encore actif."; exit 1 }
