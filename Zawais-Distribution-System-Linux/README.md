# Awais × Zain Distribution System — Linux package

This edition runs locally on common Linux desktop distributions. It uses Python's standard library, Tkinter and SQLite. No server or internet connection is used during normal operation.

## Start

1. Extract this ZIP.
2. Open a terminal in the extracted folder and run `./Start-Distribution-System-Linux.sh`, or double-click it in a desktop environment that permits shell scripts.
3. The launcher checks Python 3, Tkinter and SQLite first. If those checks pass, it makes no changes and starts the application. If one is missing, it uses the detected package manager (apt, dnf, pacman, zypper or apk) and requests administrator permission only for the missing OS packages. An internet connection may be needed only when the packages are not already cached.
4. Optional: run `./Install-Distribution-System-Linux.sh` to add a desktop-menu shortcut.

Optional MDBTools (`mdb-tables`, `mdb-export`, `mdb-schema`) are needed only for direct `.mdb` migration. Normal software use does not require them.

## Preserve old Access data

Keep the original `Database.mdb` unchanged. In the app choose **File → Import old Access database (.mdb)…**. MDBTools exports every table; the import stores the original MDB file byte-for-byte, its table schema and table rows in the new read-only Legacy data archive. Use the **Legacy data** tab to browse it or export the original MDB. The same `.zdsx` archive can be transferred to Windows and imported there without MDBTools.

The old MDB file itself was not attached to this conversation, so this package does not contain the business records. This migration facility must be run against the real file on the computer where it is stored. It preserves the old data as an archive; it does not yet map unverified historic fields into the new live transaction ledgers.

## Backup and exchange

- File → Export full data package (`.zdsx`) copies all new records and imported legacy data for transfer to another installation.
- File → Import full Distribution System package (`.zdsx`) replaces the active database after asking permission and first creating a safety backup.
- File → Export all tables as CSV (`.zip`) creates spreadsheet-friendly exports. The live user table is excluded and password-like old columns are redacted.

Keep full packages and backups private because they can contain the original MDB and all historical records.

## Login

Initial login: `admin` / `admin`. Change the password from **Security / backup** immediately.

Data is stored in the ZIP's `data/` folder if it is writable; otherwise it uses `~/.local/share/awais-zain/distribution-system` (or `$XDG_DATA_HOME`).

Run the included tests with `python3 -m unittest discover -v`.
