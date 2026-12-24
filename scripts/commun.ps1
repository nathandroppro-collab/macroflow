# Fonctions partagees par les scripts. Compatible Windows PowerShell 5.1 et PowerShell 7.
$ErrorActionPreference = 'Stop'
$Racine = Split-Path -Parent $PSScriptRoot

function Get-PythonLocal {
    # Python de l'environnement .venv, ou $null
    foreach ($p in @('.venv/Scripts/python.exe', '.venv/bin/python')) {
        $f = Join-Path $Racine $p
        if (Test-Path $f) { return $f }
    }
    return $null
}

function Find-Python {
    # Commande Python 3.12 ou plus recente, sous forme de tableau
    foreach ($c in @(@('py', '-3.12'), @('python3.12'), @('python'), @('python3'))) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $opt = @($c | Select-Object -Skip 1)
        try {
            & $c[0] @opt -c 'import sys; sys.exit(sys.version_info[:2] < (3, 12))' 2>$null
            if ($LASTEXITCODE -eq 0) { return ,$c }          # la virgule garde un tableau, meme d'un seul element
        } catch { }
    }
    return $null
}

function Assert-Installe {
    $py = Get-PythonLocal
    if (-not $py) { throw "MACROFLOW n'est pas installe. Lancez d'abord : scripts\installer.ps1" }
    $env:PYTHONPATH = Join-Path $Racine 'server'
    return $py
}

function Get-Serveur {
    # Serveur en cours, d'apres var/macroflow.pid ; $null s'il n'existe plus
    $f = Join-Path $Racine 'var/macroflow.pid'
    if (-not (Test-Path $f)) { return $null }
    $x = (Get-Content $f -Raw).Trim() -split ' '
    $p = Get-Process -Id ([int]$x[0]) -ErrorAction SilentlyContinue
    if (-not $p -or $p.ProcessName -notmatch 'python') { return $null }
    return [pscustomobject]@{ Id = [int]$x[0]; Port = [int]$x[1]; Processus = $p }
}
