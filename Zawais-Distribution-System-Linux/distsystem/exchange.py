"""Offline import/export helpers for portable databases and legacy Access tables."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
from zipfile import ZIP_DEFLATED, ZipFile

PACKAGE_FORMAT = "awais-zain-distribution-data"
LEGACY_FORMAT = "awais-zain-legacy-mdb"
PACKAGE_VERSION = 1


def _safe_member(name: str) -> str:
    name = name.replace("\\", "/")
    if name.startswith("/") or ".." in Path(name).parts:
        raise ValueError("The import package contains an unsafe file path.")
    return name


def _run_mdbtools(command: List[str]) -> bytes:
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    except FileNotFoundError as exc:
        raise RuntimeError(
            "MDBTools are not installed. On Ubuntu/Debian/Kali run: "
            "sudo apt install mdbtools. On Fedora: sudo dnf install mdbtools. "
            "On Arch: sudo pacman -S mdbtools. Then import the .mdb again. "
            "On Windows, create a .zdsx legacy archive on Linux first, then import that archive here."
        ) from exc
    if result.returncode:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(detail or f"Command failed: {' '.join(command)}")
    return result.stdout


def create_legacy_mdb_package(mdb_path: os.PathLike[str] | str,
                              output_path: os.PathLike[str] | str) -> Dict[str, Any]:
    """Export every table from an MDB/ACCDB using MDBTools into a portable .zdsx."""
    source = Path(mdb_path).expanduser().resolve()
    target = Path(output_path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Access database not found: {source}")
    if source.suffix.lower() not in {".mdb", ".accdb"}:
        raise ValueError("Choose an Access .mdb or .accdb database.")

    raw_names = _run_mdbtools(["mdb-tables", "-1", str(source)]).decode("utf-8", "replace")
    table_names = [line.strip() for line in raw_names.splitlines() if line.strip()]
    if not table_names:
        raise ValueError("No tables were found in this Access database.")

    manifest: Dict[str, Any] = {
        "format": LEGACY_FORMAT,
        "format_version": PACKAGE_VERSION,
        "source_filename": source.name,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "extraction_method": "MDBTools mdb-tables/mdb-export",
        "tables": [],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=6) as bundle:
        original_member = f"legacy/original{source.suffix.lower()}"
        bundle.write(source, original_member)
        manifest["original_file"] = original_member
        manifest["original_size_bytes"] = source.stat().st_size
        try:
            schema = _run_mdbtools(["mdb-schema", str(source)]).decode("utf-8", "replace")
            bundle.writestr("legacy/schema.sql", schema)
        except Exception as exc:
            bundle.writestr("legacy/schema-export-error.txt", str(exc))

        used = set()
        for index, table_name in enumerate(table_names, start=1):
            safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", table_name).strip("._") or f"table_{index}"
            if safe_name.casefold() in used:
                safe_name = f"{safe_name}_{index}"
            used.add(safe_name.casefold())
            member = f"legacy/tables/{safe_name}.csv"
            csv_bytes = _run_mdbtools(["mdb-export", str(source), table_name])
            decoded = csv_bytes.decode("utf-8-sig", "replace")
            reader = csv.reader(io.StringIO(decoded, newline=""))
            try:
                columns = next(reader)
            except StopIteration:
                columns = []
            row_count = sum(1 for _ in reader)
            bundle.writestr(member, csv_bytes)
            manifest["tables"].append({
                "table_name": table_name,
                "member": member,
                "columns": columns,
                "row_count": row_count,
            })
        bundle.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return manifest


def import_legacy_package(db, package_path: os.PathLike[str] | str) -> Dict[str, Any]:
    """Store all source MDB table rows in the new DB's read-only legacy archive."""
    path = Path(package_path)
    with ZipFile(path, "r") as bundle:
        try:
            manifest = json.loads(bundle.read("manifest.json").decode("utf-8"))
        except Exception as exc:
            raise ValueError("This is not a valid Distribution System legacy data package.") from exc
        if manifest.get("format") != LEGACY_FORMAT or manifest.get("format_version") != PACKAGE_VERSION:
            raise ValueError("Unsupported legacy data package format or version.")
        table_descriptions = manifest.get("tables")
        if not isinstance(table_descriptions, list) or not table_descriptions:
            raise ValueError("The legacy package does not contain any table definitions.")
        available = set(bundle.namelist())
        for item in table_descriptions:
            member = _safe_member(str(item.get("member", "")))
            if member not in available:
                raise ValueError(f"A table file is missing from the package: {member}")

        with db.connect() as con:
            cur = con.execute(
                "INSERT INTO legacy_archives(source_filename, imported_at, metadata_json) VALUES(?,?,?)",
                (str(manifest.get("source_filename") or path.name),
                 datetime.now().astimezone().isoformat(timespec="seconds"),
                 json.dumps(manifest, ensure_ascii=False)),
            )
            archive_id = int(cur.lastrowid)
            original_member = manifest.get("original_file")
            if original_member:
                original_member = _safe_member(str(original_member))
                if original_member in available:
                    original_name = Path(str(manifest.get("source_filename") or "original.mdb")).name
                    con.execute(
                        "INSERT INTO legacy_archive_files(archive_id,file_name,content) VALUES(?,?,?)",
                        (archive_id, original_name, bundle.read(original_member)),
                    )
            total_rows = 0
            for item in table_descriptions:
                table_name = str(item.get("table_name") or "Unknown table")
                member = _safe_member(str(item["member"]))
                columns = [str(value) for value in (item.get("columns") or [])]
                table_cur = con.execute(
                    "INSERT INTO legacy_tables(archive_id,table_name,row_count,columns_json) VALUES(?,?,?,?)",
                    (archive_id, table_name, 0, json.dumps(columns, ensure_ascii=False)),
                )
                table_id = int(table_cur.lastrowid)
                raw = bundle.read(member).decode("utf-8-sig", "replace")
                reader = csv.DictReader(io.StringIO(raw, newline=""))
                row_count = 0
                for row in reader:
                    row_count += 1
                    con.execute(
                        "INSERT INTO legacy_rows(table_id,row_number,data_json) VALUES(?,?,?)",
                        (table_id, row_count, json.dumps(row, ensure_ascii=False, separators=(",", ":"))),
                    )
                con.execute("UPDATE legacy_tables SET row_count=? WHERE id=?", (row_count, table_id))
                total_rows += row_count
    return {"archive_id": archive_id, "tables": len(table_descriptions), "rows": total_rows,
            "source_filename": manifest.get("source_filename") or path.name}


def export_data_package(db, output_path: os.PathLike[str] | str) -> None:
    """Create a complete, portable backup that includes active data and legacy archives."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="distsystem-export-") as tmp:
        snapshot = Path(tmp) / "database.sqlite3"
        db.backup_to(snapshot)
        manifest = {
            "format": PACKAGE_FORMAT,
            "format_version": PACKAGE_VERSION,
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "database_file": "database.sqlite3",
            "note": "Complete local database backup; includes imported legacy MDB archives.",
        }
        with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=6) as bundle:
            bundle.write(snapshot, "database.sqlite3")
            bundle.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))


def inspect_data_package(package_path: os.PathLike[str] | str) -> Dict[str, Any]:
    with ZipFile(package_path, "r") as bundle:
        try:
            manifest = json.loads(bundle.read("manifest.json").decode("utf-8"))
        except Exception as exc:
            raise ValueError("Could not read the package manifest.") from exc
        if manifest.get("format") != PACKAGE_FORMAT or manifest.get("format_version") != PACKAGE_VERSION:
            raise ValueError("This is not a supported full Distribution System backup package.")
        member = _safe_member(str(manifest.get("database_file", "database.sqlite3")))
        if member not in bundle.namelist():
            raise ValueError("The package does not contain its database file.")
    return manifest


def import_data_package(db, package_path: os.PathLike[str] | str) -> None:
    """Replace the active DB with a verified full package. Caller should backup first."""
    path = Path(package_path)
    with ZipFile(path, "r") as bundle, tempfile.TemporaryDirectory(prefix="distsystem-import-") as tmp:
        manifest = json.loads(bundle.read("manifest.json").decode("utf-8"))
        if manifest.get("format") != PACKAGE_FORMAT or manifest.get("format_version") != PACKAGE_VERSION:
            raise ValueError("Unsupported data package format.")
        member = _safe_member(str(manifest.get("database_file", "database.sqlite3")))
        tmp_db = Path(tmp) / "incoming.sqlite3"
        with bundle.open(member) as src, tmp_db.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        with sqlite3.connect(str(tmp_db)) as check:
            result = check.execute("PRAGMA quick_check").fetchone()[0]
            if result != "ok":
                raise ValueError(f"The package database failed its integrity check: {result}")
            names = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            required = {"companies", "products", "sales_invoices", "purchase_invoices", "legacy_archives"}
            missing = sorted(required - names)
            if missing:
                raise ValueError("This database package is missing required tables: " + ", ".join(missing))
        with sqlite3.connect(str(tmp_db)) as source, sqlite3.connect(str(db.path)) as destination:
            source.backup(destination)


def export_csv_bundle(db, output_path: os.PathLike[str] | str) -> Dict[str, int]:
    """Export operational tables and every imported legacy table to human-readable CSV."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    counts: Dict[str, int] = {}
    with tempfile.TemporaryDirectory(prefix="distsystem-csv-") as tmp:
        stage = Path(tmp)
        with db.connect() as con:
            table_names = [row[0] for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                "AND name NOT IN ('users') ORDER BY name"
            )]
            for table_name in table_names:
                if table_name in {"legacy_rows", "legacy_tables", "legacy_archives", "legacy_archive_files"}:
                    continue
                rows = con.execute(f' SELECT * FROM "{table_name}"').fetchall()
                columns = [d[0] for d in con.execute(f'PRAGMA table_info("{table_name}")')]
                out = stage / "application" / f"{table_name}.csv"
                out.parent.mkdir(parents=True, exist_ok=True)
                with out.open("w", encoding="utf-8-sig", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow(columns)
                    writer.writerows([tuple(row) for row in rows])
                counts[f"application/{table_name}.csv"] = len(rows)

            archives = con.execute("SELECT id,source_filename,imported_at FROM legacy_archives ORDER BY id").fetchall()
            for archive in archives:
                legacy_tables = con.execute(
                    "SELECT id,table_name,columns_json,row_count FROM legacy_tables WHERE archive_id=? ORDER BY id",
                    (archive[0],),
                ).fetchall()
                for table in legacy_tables:
                    columns = json.loads(table[2] or "[]")
                    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", table[1]).strip("._") or f"table_{table[0]}"
                    out = stage / "legacy" / f"archive_{archive[0]}" / f"{safe}.csv"
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with out.open("w", encoding="utf-8-sig", newline="") as f:
                        writer = csv.writer(f)
                        writer.writerow(columns)
                        legacy_rows = con.execute(
                            "SELECT data_json FROM legacy_rows WHERE table_id=? ORDER BY row_number", (table[0],)
                        ).fetchall()
                        for row in legacy_rows:
                            value = json.loads(row[0])
                            exported = []
                            for column in columns:
                                cell = value.get(column, "")
                                if any(token in str(column).casefold() for token in ("password", "passwd", "pwd", "secret")):
                                    cell = "[REDACTED]" if cell else ""
                                exported.append(cell)
                            writer.writerow(exported)
                    counts[f"legacy/archive_{archive[0]}/{safe}.csv"] = int(table[3])

        manifest = {
            "format": "awais-zain-csv-export",
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "files": counts,
            "security_note": "The current users table is omitted and password-like legacy columns are redacted in CSV exports. Full .zdsx backups retain all original data and should be stored privately.",
        }
        with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=6) as bundle:
            for file in stage.rglob("*.csv"):
                bundle.write(file, file.relative_to(stage).as_posix())
            bundle.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return counts
