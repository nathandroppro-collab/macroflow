<#
.SYNOPSIS
Efface l'etat de la demo. Les imports, les reglages et les autres modes sont conserves.
#>
. (Join-Path $PSScriptRoot 'commun.ps1')
Set-Location $Racine
$py = Assert-Installe
if (Get-Serveur) { throw 'Arretez d''abord MACROFLOW : scripts\arreter.ps1' }
& $py -m macroflow --reset-demo
exit $LASTEXITCODE
