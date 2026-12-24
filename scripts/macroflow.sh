#!/usr/bin/env sh
# Linux et macOS : ./scripts/macroflow.sh [options]. Installe au premier lancement, puis démarre.
set -e
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ]; then
  P=$(command -v python3.12 || command -v python3 || true)
  [ -n "$P" ] && "$P" -c 'import sys; sys.exit(sys.version_info[:2] < (3, 12))' || { echo "Python 3.12 ou plus récent est nécessaire : https://www.python.org/downloads/"; exit 1; }
  "$P" -m venv .venv
  .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt || { rm -rf .venv; exit 1; }
fi
PYTHONPATH="$PWD/server" exec .venv/bin/python -m macroflow "$@"
