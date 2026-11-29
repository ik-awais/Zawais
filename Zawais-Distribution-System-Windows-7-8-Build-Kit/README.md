# Awais × Zain Distribution System — Windows 7 / 8 build kit

**This ZIP is the complete application source and native Windows build kit. It does not contain a precompiled `AwaisZainDistributionSystem.exe` or `Setup.exe`.** The current artifact-building environment is Linux, and Windows executables must be built on Windows with PyInstaller; it is not a cross-compiler.

## Build the end-user installer

On a Windows build computer:

1. Install 32-bit Python 3.8.10 with Tcl/Tk. On Windows 7, the Python runtime may require Microsoft update KB2533623.
2. Install Inno Setup 6.
3. Run `Build-Windows-7-8.cmd` from this folder.
4. The build produces the app folder in `dist/AwaisZainDistributionSystem`. If Inno Setup's compiler is found, it also produces `Output/Awais-Zain-Distribution-System-Setup.exe`.

The compiled 32-bit build is intended for 32-bit and 64-bit Windows 7/8. Windows 7 is unsupported by Microsoft and this combination still requires testing on the actual target OS. PyInstaller says it should work on Windows 7 or newer but its official support starts at Windows 8.

Once produced, end users can run the installer without installing Python: PyInstaller bundles the runtime and GUI components. The Inno Setup definition requests administrator permission, installs application files, and adds Start Menu and optional desktop shortcuts. App data is kept in the user's local application-data folder and is not deleted on uninstall.

## Data migration

Do not delete the old `Database.mdb`. Windows can import a `.zdsx` legacy archive made from the MDB on Linux: **File → Import preserved legacy archive (.zdsx)…**. Direct MDB extraction on Windows requires MDBTools, so the supplied workflow is to create the `.zdsx` on Linux and move it to Windows.

The legacy archive preserves every source table and row and contains the original MDB file byte-for-byte. It is browsable under **Legacy data**. Exact field mapping into the new live sales/stock/account tables remains separate until the actual MDB schema and business rules are validated.

## Application data and backups

Initial login: `admin` / `admin`; change it immediately. Use File → Export full data package to transfer the complete database between installations. Importing a full package replaces the current database after a safety backup. CSV export is provided for reports and external analysis.

The application has no network features during normal use. The build computer needs Python and Inno Setup only to create the installer; end users do not.
