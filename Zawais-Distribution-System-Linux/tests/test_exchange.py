import csv
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from distsystem.database import Database
from distsystem.exchange import (
    export_csv_bundle,
    export_data_package,
    import_data_package,
    import_legacy_package,
    LEGACY_FORMAT,
    PACKAGE_VERSION,
)


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = Database(self.root / "live.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def test_import_legacy_package_preserves_table_headers_and_values(self):
        source = self.root / "legacy.zdsx"
        manifest = {
            "format": LEGACY_FORMAT,
            "format_version": PACKAGE_VERSION,
            "source_filename": "OldDistribution.mdb",
            "tables": [{
                "table_name": "Customers",
                "member": "legacy/tables/Customers.csv",
                "columns": ["CustomerID", "Name", "Address", "password"],
                "row_count": 2,
            }],
            "original_file": "legacy/original.mdb",
        }
        with ZipFile(source, "w", ZIP_DEFLATED) as bundle:
            bundle.writestr("manifest.json", json.dumps(manifest))
            bundle.writestr("legacy/tables/Customers.csv",
                'CustomerID,Name,Address,password\r\n1,"Shop, One","Main Road",old-secret\r\n2,Shop Two,North,\r\n')
            bundle.writestr("legacy/original.mdb", b"original-mdb-binary-test")

        result = import_legacy_package(self.db, source)
        self.assertEqual(result["tables"], 1)
        self.assertEqual(result["rows"], 2)
        tables = self.db.list_rows("SELECT id,table_name,row_count,columns_json FROM legacy_tables")
        self.assertEqual(tables[0]["table_name"], "Customers")
        self.assertEqual(tables[0]["row_count"], 2)
        rows = self.db.list_rows("SELECT data_json FROM legacy_rows ORDER BY row_number")
        data = json.loads(rows[0]["data_json"])
        self.assertEqual(data["Name"], "Shop, One")
        self.assertEqual(data["Address"], "Main Road")
        original = self.db.list_rows("SELECT file_name,content FROM legacy_archive_files")[0]
        self.assertEqual(original["file_name"], "OldDistribution.mdb")
        self.assertEqual(original["content"], b"original-mdb-binary-test")

        csv_export = self.root / "legacy-export.zip"
        export_csv_bundle(self.db, csv_export)
        with ZipFile(csv_export) as bundle:
            legacy_csv = [n for n in bundle.namelist() if n.endswith("Customers.csv")][0]
            rows = list(csv.reader(bundle.open(legacy_csv).read().decode("utf-8-sig").splitlines()))
            self.assertEqual(rows[1][-1], "[REDACTED]")

    def test_full_data_package_round_trip_includes_legacy_data(self):
        self.db.save_company(None, "Example Co", 1000)
        legacy = self.root / "legacy.zdsx"
        manifest = {
            "format": LEGACY_FORMAT,
            "format_version": PACKAGE_VERSION,
            "source_filename": "Old.mdb",
            "original_file": "legacy/Original.mdb",
            "tables": [{"table_name": "Companies", "member": "legacy/tables/Companies.csv",
                        "columns": ["Name", "Code"], "row_count": 1}],
        }
        with ZipFile(legacy, "w", ZIP_DEFLATED) as bundle:
            bundle.writestr("manifest.json", json.dumps(manifest))
            bundle.writestr("legacy/Original.mdb", b"legacy-db-binary")
            bundle.writestr("legacy/tables/Companies.csv", "Name,Code\r\nOld Co,1000\r\n")
        import_legacy_package(self.db, legacy)

        source = self.root / "full-backup.zdsx"
        export_data_package(self.db, source)
        restored = Database(self.root / "restored.sqlite3")
        import_data_package(restored, source)
        self.assertEqual(restored.list_rows("SELECT name FROM companies")[0]["name"], "Example Co")
        self.assertTrue(restored.authenticate("admin", "admin"))
        self.assertEqual(restored.list_rows("SELECT file_name,content FROM legacy_archive_files")[0]["content"], b"legacy-db-binary")
        self.assertEqual(restored.list_rows("SELECT data_json FROM legacy_rows")[0]["data_json"], '{"Name":"Old Co","Code":"1000"}')

    def test_csv_export_produces_application_csv_files(self):
        self.db.save_company(None, "CSV Co", 2000)
        target = self.root / "csv.zip"
        counts = export_csv_bundle(self.db, target)
        self.assertIn("application/companies.csv", counts)
        with ZipFile(target) as bundle:
            self.assertIn("application/companies.csv", bundle.namelist())
            self.assertNotIn("application/users.csv", bundle.namelist())


if __name__ == "__main__":
    unittest.main()
