<#
.SYNOPSIS
Demarre le serveur local et ouvre le navigateur. Ctrl+C pour arreter.
#>
param([int]$Port = 8230, [switch]$SansNavigateur)
. (Join-Path $PSScriptRoot 'commun.ps1')
Set-Location $Racine
$py = Assert-Installe
$s = Get-Serveur
if ($s) { Write-Host "MACROFLOW tourne deja : http://127.0.0.1:$($s.Port)"; exit 0 }
$opt = @('--port', $Port)
if ($SansNavigateur) { $opt += '--no-browser' }
& $py -m macroflow @opt
exit $LASTEXITCODE
