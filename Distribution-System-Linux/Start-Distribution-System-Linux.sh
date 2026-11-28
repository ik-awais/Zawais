#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$APP_DIR"
PYTHON_BIN="${PYTHON:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Python 3 was not found. Install Python 3 and Tk/Tcl for your distribution."
  exit 1
fi
if ! "$PYTHON_BIN" -c 'import tkinter, sqlite3' >/dev/null 2>&1; then
  echo "Python's Tkinter GUI module is missing. Install the Tk package for your distribution."
  echo "Ubuntu/Debian/Kali: sudo apt install python3-tk"
  echo "Fedora:             sudo dnf install python3-tkinter"
  echo "Arch:               sudo pacman -S tk"
  exit 1
fi
exec "$PYTHON_BIN" run.py
