<#
.SYNOPSIS
Installe MACROFLOW dans le dossier .venv. Aucun droit administrateur, aucun compte, aucun cout.
.PARAMETER Dev
Ajoute les outils de test.
#>
param([switch]$Dev)
. (Join-Path $PSScriptRoot 'commun.ps1')
Set-Location $Racine
$py = Get-PythonLocal
if (-not $py) {
    $base = Find-Python
    if (-not $base) { throw 'Python 3.12 est introuvable. Installez-le gratuitement depuis https://www.python.org/downloads/ puis relancez ce script.' }
    $opt = @($base | Select-Object -Skip 1)
    Write-Host 'Creation de l''environnement local .venv ...'
    & $base[0] @opt -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'La creation de l''environnement a echoue.' }
    $py = Get-PythonLocal
}
$liste = if ($Dev) { 'requirements-dev.txt' } else { 'requirements.txt' }
Write-Host "Installation des dependances libres ($liste) ..."
& $py -m pip install --disable-pip-version-check -q -r $liste
if ($LASTEXITCODE -ne 0) { throw 'L''installation des dependances a echoue. Verifiez la connexion Internet puis relancez.' }
if (-not (Test-Path 'web/dist/index.html')) { Write-Warning 'Interface absente : web/dist manque. Reprenez l''archive complete, ou construisez-la avec Node.js (voir README).' }
Write-Host 'Installation terminee. Demarrage : scripts\demarrer.ps1'
