@echo off
rem MACROFLOW : installe au premier lancement, puis demarre. Aucun PowerShell ni droit administrateur requis.
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto lancer

set "PY="
where py >nul 2>&1
if errorlevel 1 goto essai_python
py -3.12 -c "import sys" >nul 2>&1
if errorlevel 1 goto essai_python
set "PY=py -3.12"
goto creer

:essai_python
python -c "import sys; sys.exit(sys.version_info[:2] < (3, 12))" >nul 2>&1
if errorlevel 1 goto absent
set "PY=python"

:creer
echo Premiere installation dans le dossier .venv ...
%PY% -m venv .venv
if not exist ".venv\Scripts\python.exe" goto absent
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto echec
echo Installation terminee.

:lancer
set "PYTHONPATH=%~dp0server"
".venv\Scripts\python.exe" -m macroflow %*
set "CODE=%errorlevel%"
if not "%CODE%"=="0" pause
exit /b %CODE%

:absent
echo Python 3.12 est introuvable. Installez-le gratuitement depuis https://www.python.org/downloads/ puis relancez.
pause
exit /b 1

:echec
echo L'installation des dependances a echoue. Verifiez la connexion Internet puis relancez.
rmdir /s /q ".venv"
pause
exit /b 1
