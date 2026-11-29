import tempfile
import unittest
from pathlib import Path

from distsystem.database import Database


class DistributionDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "test.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_login_and_password_change(self):
        self.assertTrue(self.db.authenticate("admin", "admin"))
        self.db.change_password("admin", "admin", "newpassword123")
        self.assertFalse(self.db.authenticate("admin", "admin"))
        self.assertTrue(self.db.authenticate("admin", "newpassword123"))

    def test_purchase_transfer_sale_and_accounts(self):
        self.db.save_company(None, "Acme", 1000)
        company_id = self.db.list_rows("SELECT id FROM companies WHERE name='Acme'")[0]["id"]
        code = self.db.next_product_code(company_id)
        self.db.save_product(None, code, company_id, "Soap", "Fresh", 12, "pcs", 50, 70)
        product_id = self.db.list_rows("SELECT id FROM products WHERE code=?", (code,))[0]["id"]

        self.db.save_simple("routes", None, {"name": "Route A"})
        route_id = self.db.list_rows("SELECT id FROM routes WHERE name='Route A'")[0]["id"]
        self.db.save_simple("salesmen", None, {"name": "Ali", "phone": "", "address": ""})
        salesman_id = self.db.list_rows("SELECT id FROM salesmen WHERE name='Ali'")[0]["id"]
        self.db.assign_route(salesman_id, route_id)
        self.db.save_simple("customers", None, {"name": "Shop 1", "address": "", "phone": "", "route_id": route_id, "opening_balance": 100})
        customer_id = self.db.list_rows("SELECT id FROM customers WHERE name='Shop 1'")[0]["id"]
        self.db.save_simple("suppliers", None, {"name": "Supplier 1", "address": "", "phone": "", "opening_balance": 25})
        supplier_id = self.db.list_rows("SELECT id FROM suppliers WHERE name='Supplier 1'")[0]["id"]

        purchase = self.db.save_purchase(supplier_id, "2026-11-28", "2026-11-27", "S-1", [
            {"product_id": product_id, "packs": 10, "bonus_packs": 0, "discount": 0, "rate": 50}
        ])
        self.assertTrue(purchase.startswith("PUR-"))
        self.assertEqual(self.db.stock_report()[0]["units"], 120)
        self.db.save_transfer(salesman_id, product_id, 5, "2026-11-28")
        self.assertEqual(self.db.stock_report()[0]["units"], 60)
        self.assertEqual(self.db.stock_report(salesman_id)[0]["units"], 60)

        sale = self.db.save_sale(salesman_id, route_id, customer_id, "2026-11-28", [
            {"product_id": product_id, "packs": 2, "bonus_packs": 1, "discount": 5, "rate": 70}
        ])
        self.assertTrue(sale.startswith("SAL-"))
        self.assertEqual(self.db.stock_report(salesman_id)[0]["units"], 24)
        self.assertEqual(self.db.account_report("customer")[0]["balance"], 235)
        self.assertEqual(self.db.account_report("supplier")[0]["balance"], 525)
        self.db.record_cash("customer", customer_id, "2026-11-28", 35, "Part payment")
        self.db.record_cash("supplier", supplier_id, "2026-11-28", 125, "Supplier payment")
        self.assertEqual(self.db.account_report("customer")[0]["balance"], 200)
        self.assertEqual(self.db.account_report("supplier")[0]["balance"], 400)
        self.assertEqual(len(self.db.sales_report()), 1)
        self.assertEqual(len(self.db.purchase_report()), 1)
        head, lines = self.db.invoice_detail("sale", sale)
        self.assertEqual(head["total"], 135)
        self.assertEqual(len(lines), 1)

    def test_backup_creates_readable_copy(self):
        self.db.save_company(None, "Backup Co", 7000)
        backup = Path(self.tmp.name) / "backup.sqlite3"
        self.db.backup_to(backup)
        restored = Database(backup)
        self.assertEqual(restored.list_rows("SELECT name FROM companies")[0]["name"], "Backup Co")

    def test_sale_rejects_insufficient_salesman_stock(self):
        self.db.save_company(None, "Acme", 1000)
        cid = self.db.list_rows("SELECT id FROM companies")[0]["id"]
        self.db.save_product(None, 1001, cid, "Item", "", 1, "pcs", 1, 2)
        pid = self.db.list_rows("SELECT id FROM products")[0]["id"]
        self.db.save_simple("routes", None, {"name": "R"})
        rid = self.db.list_rows("SELECT id FROM routes")[0]["id"]
        self.db.save_simple("salesmen", None, {"name": "S", "phone": "", "address": ""})
        sid = self.db.list_rows("SELECT id FROM salesmen")[0]["id"]
        self.db.assign_route(sid, rid)
        self.db.save_simple("customers", None, {"name": "C", "address": "", "phone": "", "route_id": rid, "opening_balance": 0})
        cust = self.db.list_rows("SELECT id FROM customers")[0]["id"]
        with self.assertRaisesRegex(ValueError, "Insufficient stock"):
            self.db.save_sale(sid, rid, cust, "2026-11-28", [{"product_id": pid, "packs": 1, "rate": 2, "discount": 0}])


if __name__ == "__main__":
    unittest.main()
