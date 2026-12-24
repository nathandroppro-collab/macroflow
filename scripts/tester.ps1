<#
.SYNOPSIS
Installe les outils de test puis execute les verifications.
.PARAMETER Rapport
Reecrit docs/RAPPORT_VALIDATION.md.
#>
param([switch]$Rapport)
. (Join-Path $PSScriptRoot 'commun.ps1')
Set-Location $Racine
$py = Assert-Installe
& $py -m pip install --disable-pip-version-check -q -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw 'L''installation des outils de test a echoue.' }
if ($Rapport) { & $py scripts/rapport.py } else { & $py -m pytest -n auto }
exit $LASTEXITCODE
