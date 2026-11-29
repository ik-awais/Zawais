#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$APP_DIR"
MODE="${1:-run}"
PYTHON_BIN="${PYTHON:-python3}"

# Dependency preflight. No sudo, package-manager update, or install is invoked
# when Python + Tkinter + SQLite are already usable.
need_install=0
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  need_install=1
elif ! "$PYTHON_BIN" -c 'import tkinter, sqlite3' >/dev/null 2>&1; then
  need_install=1
fi

if [[ "$MODE" == "--check-only" ]]; then
  (( need_install == 0 )) || exit 1
  echo "Python, Tkinter and SQLite checks passed. No installation is required."
  exit 0
fi

if (( need_install )); then
  echo "Python 3 and/or its Tk GUI module is missing."
  echo "The installer will use this distribution's package manager."
  echo "This step may require an internet connection if packages are not cached."
  case "$MODE" in
    --no-install)
      echo "Automatic installation was disabled. Install Python 3, Tkinter and SQLite support, then run this script again."
      exit 2
      ;;
  esac
  if command -v apt-get >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y python3 python3-tk
  elif command -v dnf >/dev/null 2>&1; then
    sudo dnf install -y python3 python3-tkinter
  elif command -v pacman >/dev/null 2>&1; then
    sudo pacman -S --needed --noconfirm python tk
  elif command -v zypper >/dev/null 2>&1; then
    sudo zypper --non-interactive install python3 python3-tk
  elif command -v apk >/dev/null 2>&1; then
    sudo apk add python3 py3-tkinter
  else
    echo "Could not identify a supported package manager."
    echo "Install Python 3 with Tkinter (tk/tcl) and SQLite support using your distribution's package manager."
    exit 3
  fi
fi

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1 || ! "$PYTHON_BIN" -c 'import tkinter, sqlite3' >/dev/null 2>&1; then
  echo "Dependency verification failed. Please install Python 3, Tkinter and SQLite support manually."
  exit 4
fi

if [[ "$MODE" == "--install-only" || "$MODE" == "--no-install" ]]; then
  echo "Dependencies verified. No application data was changed."
  exit 0
fi
exec "$PYTHON_BIN" run.py
