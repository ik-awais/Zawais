"""SQLite persistence and business rules for the offline Distribution System."""
from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

APP_NAME = "Awais × Zain Distribution System"

SCHEMA = r"""
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    password_salt TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    code INTEGER NOT NULL UNIQUE CHECK(code >= 0),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code INTEGER NOT NULL UNIQUE,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    name TEXT NOT NULL,
    brand TEXT NOT NULL DEFAULT '',
    packing INTEGER NOT NULL DEFAULT 1 CHECK(packing >= 1),
    unit TEXT NOT NULL DEFAULT 'pcs',
    purchase_rate REAL NOT NULL DEFAULT 0 CHECK(purchase_rate >= 0),
    sale_rate REAL NOT NULL DEFAULT 0 CHECK(sale_rate >= 0),
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_products_name ON products(name);
CREATE TABLE IF NOT EXISTS routes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS salesmen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    phone TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS salesman_routes (
    salesman_id INTEGER NOT NULL REFERENCES salesmen(id) ON DELETE CASCADE,
    route_id INTEGER NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
    PRIMARY KEY(salesman_id, route_id)
);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    address TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    route_id INTEGER NOT NULL REFERENCES routes(id) ON DELETE RESTRICT,
    opening_balance REAL NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_customers_route ON customers(route_id);
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    address TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    opening_balance REAL NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchase_invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no TEXT NOT NULL UNIQUE,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE RESTRICT,
    invoice_date TEXT NOT NULL,
    supplier_invoice_date TEXT NOT NULL DEFAULT '',
    supplier_invoice_no TEXT NOT NULL DEFAULT '',
    total REAL NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchase_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL REFERENCES purchase_invoices(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    packs REAL NOT NULL,
    bonus_packs REAL NOT NULL DEFAULT 0,
    discount REAL NOT NULL DEFAULT 0,
    rate REAL NOT NULL,
    line_total REAL NOT NULL,
    units_added REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sales_invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no TEXT NOT NULL UNIQUE,
    salesman_id INTEGER NOT NULL REFERENCES salesmen(id) ON DELETE RESTRICT,
    route_id INTEGER NOT NULL REFERENCES routes(id) ON DELETE RESTRICT,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    invoice_date TEXT NOT NULL,
    total REAL NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sales_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL REFERENCES sales_invoices(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    packs REAL NOT NULL,
    bonus_packs REAL NOT NULL DEFAULT 0,
    discount REAL NOT NULL DEFAULT 0,
    rate REAL NOT NULL,
    line_total REAL NOT NULL,
    units_sold REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    salesman_id INTEGER REFERENCES salesmen(id) ON DELETE RESTRICT,
    movement_type TEXT NOT NULL,
    quantity_units REAL NOT NULL,
    reference TEXT NOT NULL DEFAULT '',
    movement_date TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_stock_product ON stock_movements(product_id, salesman_id);
CREATE TABLE IF NOT EXISTS customer_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    txn_date TEXT NOT NULL,
    kind TEXT NOT NULL,
    reference TEXT NOT NULL DEFAULT '',
    debit REAL NOT NULL DEFAULT 0,
    credit REAL NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supplier_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE RESTRICT,
    txn_date TEXT NOT NULL,
    kind TEXT NOT NULL,
    reference TEXT NOT NULL DEFAULT '',
    debit REAL NOT NULL DEFAULT 0,
    credit REAL NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cash_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    txn_date TEXT NOT NULL,
    party_type TEXT NOT NULL CHECK(party_type IN ('customer','supplier')),
    party_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    amount REAL NOT NULL CHECK(amount > 0),
    reference TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
-- Read-only copy of source MDB tables. The original Access records are preserved
-- exactly as exported text values; they are not silently merged into live ledgers.
CREATE TABLE IF NOT EXISTS legacy_archives (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_filename TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS legacy_tables (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    archive_id INTEGER NOT NULL REFERENCES legacy_archives(id) ON DELETE CASCADE,
    table_name TEXT NOT NULL,
    row_count INTEGER NOT NULL DEFAULT 0,
    columns_json TEXT NOT NULL DEFAULT '[]',
    UNIQUE(archive_id, table_name)
);
CREATE TABLE IF NOT EXISTS legacy_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_id INTEGER NOT NULL REFERENCES legacy_tables(id) ON DELETE CASCADE,
    row_number INTEGER NOT NULL,
    data_json TEXT NOT NULL,
    UNIQUE(table_id, row_number)
);
CREATE TABLE IF NOT EXISTS legacy_archive_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    archive_id INTEGER NOT NULL REFERENCES legacy_archives(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL,
    content BLOB NOT NULL,
    UNIQUE(archive_id, file_name)
);
CREATE INDEX IF NOT EXISTS idx_legacy_rows_table ON legacy_rows(table_id, row_number);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _password_parts(password: str, salt: Optional[bytes] = None) -> Tuple[str, str]:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 180_000)
    return digest.hex(), salt.hex()


class Database:
    def __init__(self, path: os.PathLike[str] | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript(SCHEMA)
            count = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if not count:
                hashed, salt = _password_parts("admin")
                con.execute(
                    "INSERT INTO users(username,password_hash,password_salt,created_at) VALUES(?,?,?,?)",
                    ("admin", hashed, salt, _now()),
                )

    @contextmanager
    def connect(self):
        con = sqlite3.connect(str(self.path), timeout=20)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA journal_mode = WAL")
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def authenticate(self, username: str, password: str) -> bool:
        with self.connect() as con:
            row = con.execute("SELECT password_hash,password_salt FROM users WHERE username=? COLLATE NOCASE", (username.strip(),)).fetchone()
        if not row:
            return False
        hashed, _ = _password_parts(password, bytes.fromhex(row["password_salt"]))
        return secrets.compare_digest(hashed, row["password_hash"])

    def change_password(self, username: str, old_password: str, new_password: str) -> None:
        if not self.authenticate(username, old_password):
            raise ValueError("Current password is incorrect.")
        if len(new_password) < 8:
            raise ValueError("New password must contain at least 8 characters.")
        hashed, salt = _password_parts(new_password)
        with self.connect() as con:
            con.execute("UPDATE users SET password_hash=?,password_salt=? WHERE username=?", (hashed, salt, username))

    def list_rows(self, sql: str, params: Sequence[Any] = ()) -> List[sqlite3.Row]:
        with self.connect() as con:
            return list(con.execute(sql, params).fetchall())

    def save_company(self, row_id: Optional[int], name: str, code: int) -> None:
        with self.connect() as con:
            if row_id:
                con.execute("UPDATE companies SET name=?,code=? WHERE id=?", (name.strip(), code, row_id))
            else:
                con.execute("INSERT INTO companies(name,code,created_at) VALUES(?,?,?)", (name.strip(), code, _now()))

    def next_product_code(self, company_id: int) -> int:
        with self.connect() as con:
            company = con.execute("SELECT code FROM companies WHERE id=?", (company_id,)).fetchone()
            if not company:
                raise ValueError("Select a valid company first.")
            maximum = con.execute("SELECT MAX(code) FROM products WHERE company_id=?", (company_id,)).fetchone()[0]
            return int(maximum if maximum is not None else company["code"]) + 1

    def save_product(self, row_id: Optional[int], code: int, company_id: int, name: str, brand: str,
                     packing: int, unit: str, purchase_rate: float, sale_rate: float) -> None:
        if packing < 1:
            raise ValueError("Packing must be at least 1.")
        with self.connect() as con:
            if row_id:
                con.execute("UPDATE products SET code=?,company_id=?,name=?,brand=?,packing=?,unit=?,purchase_rate=?,sale_rate=? WHERE id=?",
                             (code, company_id, name.strip(), brand.strip(), packing, unit.strip() or "pcs", purchase_rate, sale_rate, row_id))
            else:
                con.execute("INSERT INTO products(code,company_id,name,brand,packing,unit,purchase_rate,sale_rate,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                             (code, company_id, name.strip(), brand.strip(), packing, unit.strip() or "pcs", purchase_rate, sale_rate, _now()))

    def save_simple(self, table: str, row_id: Optional[int], values: Dict[str, Any]) -> None:
        allowed = {
            "routes": {"name"},
            "salesmen": {"name", "phone", "address"},
            "customers": {"name", "address", "phone", "route_id", "opening_balance"},
            "suppliers": {"name", "address", "phone", "opening_balance"},
        }
        if table not in allowed or set(values) - allowed[table]:
            raise ValueError("Unsupported record type.")
        columns = list(values)
        with self.connect() as con:
            if row_id:
                assignments = ",".join(f"{c}=?" for c in columns)
                con.execute(f"UPDATE {table} SET {assignments} WHERE id=?", [values[c] for c in columns] + [row_id])
            else:
                cols = columns + ["created_at"]
                marks = ",".join("?" for _ in cols)
                con.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({marks})", [values[c] for c in columns] + [_now()])

    def delete_row(self, table: str, row_id: int) -> None:
        if table not in {"companies", "products", "routes", "salesmen", "customers", "suppliers"}:
            raise ValueError("Unsupported record type.")
        with self.connect() as con:
            con.execute(f"DELETE FROM {table} WHERE id=?", (row_id,))

    def assign_route(self, salesman_id: int, route_id: int) -> None:
        with self.connect() as con:
            con.execute("INSERT OR IGNORE INTO salesman_routes(salesman_id,route_id) VALUES(?,?)", (salesman_id, route_id))

    def unassign_route(self, salesman_id: int, route_id: int) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM salesman_routes WHERE salesman_id=? AND route_id=?", (salesman_id, route_id))

    def save_purchase(self, supplier_id: int, invoice_date: str, supplier_invoice_date: str,
                      supplier_invoice_no: str, items: Sequence[Dict[str, Any]], notes: str = "") -> str:
        if not items:
            raise ValueError("Add at least one product to the purchase invoice.")
        inv_no = self._next_invoice_no("purchase")
        total = sum(float(i["packs"]) * float(i["rate"]) - float(i["discount"]) for i in items)
        if total < 0:
            raise ValueError("Invoice total cannot be negative.")
        with self.connect() as con:
            cur = con.execute("INSERT INTO purchase_invoices(invoice_no,supplier_id,invoice_date,supplier_invoice_date,supplier_invoice_no,total,notes,created_at) VALUES(?,?,?,?,?,?,?,?)",
                              (inv_no, supplier_id, invoice_date, supplier_invoice_date, supplier_invoice_no, total, notes, _now()))
            invoice_id = cur.lastrowid
            for item in items:
                product = con.execute("SELECT packing FROM products WHERE id=?", (item["product_id"],)).fetchone()
                if not product:
                    raise ValueError("A selected product no longer exists.")
                packs = float(item["packs"])
                bonus = float(item.get("bonus_packs", 0))
                discount = float(item.get("discount", 0))
                rate = float(item["rate"])
                line_total = packs * rate - discount
                units = (packs + bonus) * int(product["packing"])
                if packs <= 0 or bonus < 0 or discount < 0 or rate < 0 or line_total < 0:
                    raise ValueError("Check purchase quantity, bonus, discount and rate.")
                con.execute("INSERT INTO purchase_items(invoice_id,product_id,packs,bonus_packs,discount,rate,line_total,units_added) VALUES(?,?,?,?,?,?,?,?)",
                             (invoice_id, item["product_id"], packs, bonus, discount, rate, line_total, units))
                con.execute("INSERT INTO stock_movements(product_id,salesman_id,movement_type,quantity_units,reference,movement_date,created_at) VALUES(?,NULL,'PURCHASE',?,?,?,?)",
                             (item["product_id"], units, inv_no, invoice_date, _now()))
            con.execute("INSERT INTO supplier_transactions(supplier_id,txn_date,kind,reference,credit,notes,created_at) VALUES(?,?,?,?,?,?,?)",
                        (supplier_id, invoice_date, "PURCHASE", inv_no, total, notes, _now()))
        return inv_no

    def save_transfer(self, salesman_id: int, product_id: int, packs: float, movement_date: str, notes: str = "") -> None:
        if packs <= 0:
            raise ValueError("Transfer quantity must be greater than zero.")
        with self.connect() as con:
            product = con.execute("SELECT packing FROM products WHERE id=?", (product_id,)).fetchone()
            if not product:
                raise ValueError("Select a valid product.")
            units = packs * int(product["packing"])
            available = self._stock_units(con, product_id, None)
            if units > available:
                raise ValueError(f"Insufficient warehouse stock. Available: {available:g} base units.")
            ref = f"TR-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
            con.execute("INSERT INTO stock_movements(product_id,salesman_id,movement_type,quantity_units,reference,movement_date,notes,created_at) VALUES(?,NULL,'ISSUE',?,?,?,?,?)",
                        (product_id, -units, ref, movement_date, notes, _now()))
            con.execute("INSERT INTO stock_movements(product_id,salesman_id,movement_type,quantity_units,reference,movement_date,notes,created_at) VALUES(?,?,'ISSUE',?,?,?,?,?)",
                        (product_id, salesman_id, units, ref, movement_date, notes, _now()))

    def save_sale(self, salesman_id: int, route_id: int, customer_id: int, invoice_date: str,
                  items: Sequence[Dict[str, Any]], notes: str = "") -> str:
        if not items:
            raise ValueError("Add at least one product to the sales invoice.")
        inv_no = self._next_invoice_no("sale")
        total = sum(float(i["packs"]) * float(i["rate"]) - float(i["discount"]) for i in items)
        if total < 0:
            raise ValueError("Invoice total cannot be negative.")
        with self.connect() as con:
            assignment = con.execute("SELECT 1 FROM salesman_routes WHERE salesman_id=? AND route_id=?", (salesman_id, route_id)).fetchone()
            customer = con.execute("SELECT route_id FROM customers WHERE id=?", (customer_id,)).fetchone()
            if not assignment:
                raise ValueError("This route is not assigned to the selected salesman.")
            if not customer or customer["route_id"] != route_id:
                raise ValueError("The selected customer does not belong to this route.")
            cur = con.execute("INSERT INTO sales_invoices(invoice_no,salesman_id,route_id,customer_id,invoice_date,total,notes,created_at) VALUES(?,?,?,?,?,?,?,?)",
                              (inv_no, salesman_id, route_id, customer_id, invoice_date, total, notes, _now()))
            invoice_id = cur.lastrowid
            for item in items:
                product = con.execute("SELECT packing FROM products WHERE id=?", (item["product_id"],)).fetchone()
                if not product:
                    raise ValueError("A selected product no longer exists.")
                packs = float(item["packs"])
                bonus = float(item.get("bonus_packs", 0))
                discount = float(item.get("discount", 0))
                rate = float(item["rate"])
                line_total = packs * rate - discount
                units = (packs + bonus) * int(product["packing"])
                if packs <= 0 or bonus < 0 or discount < 0 or rate < 0 or line_total < 0:
                    raise ValueError("Check sales quantity, bonus, discount and rate.")
                available = self._stock_units(con, item["product_id"], salesman_id)
                if units > available:
                    name = con.execute("SELECT name FROM products WHERE id=?", (item["product_id"],)).fetchone()[0]
                    raise ValueError(f"Insufficient stock for {name}. Salesman has {available:g} base units available.")
                con.execute("INSERT INTO sales_items(invoice_id,product_id,packs,bonus_packs,discount,rate,line_total,units_sold) VALUES(?,?,?,?,?,?,?,?)",
                             (invoice_id, item["product_id"], packs, bonus, discount, rate, line_total, units))
                con.execute("INSERT INTO stock_movements(product_id,salesman_id,movement_type,quantity_units,reference,movement_date,created_at) VALUES(?,?,'SALE',?,?,?,?)",
                             (item["product_id"], salesman_id, -units, inv_no, invoice_date, _now()))
            con.execute("INSERT INTO customer_transactions(customer_id,txn_date,kind,reference,debit,notes,created_at) VALUES(?,?,?,?,?,?,?)",
                        (customer_id, invoice_date, "SALE", inv_no, total, notes, _now()))
        return inv_no

    def record_cash(self, party_type: str, party_id: int, txn_date: str, amount: float, notes: str = "") -> None:
        if party_type not in {"customer", "supplier"} or amount <= 0:
            raise ValueError("Select a valid account and enter an amount greater than zero.")
        kind = "RECEIPT" if party_type == "customer" else "PAYMENT"
        ref = f"{kind[:2]}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        with self.connect() as con:
            con.execute("INSERT INTO cash_transactions(txn_date,party_type,party_id,kind,amount,reference,notes,created_at) VALUES(?,?,?,?,?,?,?,?)",
                        (txn_date, party_type, party_id, kind, amount, ref, notes, _now()))
            if party_type == "customer":
                con.execute("INSERT INTO customer_transactions(customer_id,txn_date,kind,reference,credit,notes,created_at) VALUES(?,?,?,?,?,?,?)",
                             (party_id, txn_date, kind, ref, amount, notes, _now()))
            else:
                con.execute("INSERT INTO supplier_transactions(supplier_id,txn_date,kind,reference,debit,notes,created_at) VALUES(?,?,?,?,?,?,?)",
                             (party_id, txn_date, kind, ref, amount, notes, _now()))

    def _next_invoice_no(self, kind: str) -> str:
        prefix = "PUR" if kind == "purchase" else "SAL"
        day = date.today().strftime("%Y%m%d")
        with self.connect() as con:
            count = con.execute(f"SELECT COUNT(*) FROM {'purchase_invoices' if kind == 'purchase' else 'sales_invoices'} WHERE invoice_no LIKE ?", (f"{prefix}-{day}-%",)).fetchone()[0]
        return f"{prefix}-{day}-{count + 1:04d}"

    @staticmethod
    def _stock_units(con: sqlite3.Connection, product_id: int, salesman_id: Optional[int]) -> float:
        if salesman_id is None:
            row = con.execute("SELECT COALESCE(SUM(quantity_units),0) FROM stock_movements WHERE product_id=? AND salesman_id IS NULL", (product_id,)).fetchone()
        else:
            row = con.execute("SELECT COALESCE(SUM(quantity_units),0) FROM stock_movements WHERE product_id=? AND salesman_id=?", (product_id, salesman_id)).fetchone()
        return float(row[0])

    def dashboard(self) -> Dict[str, Any]:
        with self.connect() as con:
            def scalar(sql: str) -> float:
                return float(con.execute(sql).fetchone()[0] or 0)
            return {
                "companies": int(scalar("SELECT COUNT(*) FROM companies")),
                "products": int(scalar("SELECT COUNT(*) FROM products WHERE active=1")),
                "customers": int(scalar("SELECT COUNT(*) FROM customers WHERE active=1")),
                "suppliers": int(scalar("SELECT COUNT(*) FROM suppliers WHERE active=1")),
                "sales_today": scalar("SELECT COALESCE(SUM(total),0) FROM sales_invoices WHERE invoice_date=date('now','localtime')"),
                "purchases_today": scalar("SELECT COALESCE(SUM(total),0) FROM purchase_invoices WHERE invoice_date=date('now','localtime')"),
                "warehouse_units": scalar("SELECT COALESCE(SUM(quantity_units),0) FROM stock_movements WHERE salesman_id IS NULL"),
            }

    def stock_report(self, salesman_id: Optional[int] = None) -> List[sqlite3.Row]:
        if salesman_id is None:
            return self.list_rows("""SELECT p.code,p.name,p.brand,p.packing,p.unit,
                COALESCE(SUM(sm.quantity_units),0) AS units,
                CASE WHEN p.packing>0 THEN COALESCE(SUM(sm.quantity_units),0)/p.packing ELSE 0 END AS packs
                FROM products p LEFT JOIN stock_movements sm ON sm.product_id=p.id AND sm.salesman_id IS NULL
                WHERE p.active=1 GROUP BY p.id ORDER BY p.code""")
        return self.list_rows("""SELECT p.code,p.name,p.brand,p.packing,p.unit,
            COALESCE(SUM(sm.quantity_units),0) AS units,
            CASE WHEN p.packing>0 THEN COALESCE(SUM(sm.quantity_units),0)/p.packing ELSE 0 END AS packs
            FROM products p LEFT JOIN stock_movements sm ON sm.product_id=p.id AND sm.salesman_id=?
            WHERE p.active=1 GROUP BY p.id ORDER BY p.code""", (salesman_id,))

    def account_report(self, party_type: str) -> List[sqlite3.Row]:
        if party_type == "customer":
            return self.list_rows("""SELECT c.id,c.name,r.name AS route,
                c.opening_balance + COALESCE(SUM(t.debit-t.credit),0) AS balance
                FROM customers c JOIN routes r ON r.id=c.route_id
                LEFT JOIN customer_transactions t ON t.customer_id=c.id
                WHERE c.active=1 GROUP BY c.id ORDER BY c.name""")
        return self.list_rows("""SELECT s.id,s.name,
            s.opening_balance + COALESCE(SUM(t.credit-t.debit),0) AS balance
            FROM suppliers s LEFT JOIN supplier_transactions t ON t.supplier_id=s.id
            WHERE s.active=1 GROUP BY s.id ORDER BY s.name""")

    def sales_report(self) -> List[sqlite3.Row]:
        return self.list_rows("""SELECT i.invoice_no,i.invoice_date,c.name AS customer,sm.name AS salesman,r.name AS route,i.total
            FROM sales_invoices i JOIN customers c ON c.id=i.customer_id JOIN salesmen sm ON sm.id=i.salesman_id
            JOIN routes r ON r.id=i.route_id ORDER BY i.id DESC""")

    def purchase_report(self) -> List[sqlite3.Row]:
        return self.list_rows("""SELECT i.invoice_no,i.invoice_date,s.name AS supplier,i.supplier_invoice_no,i.total
            FROM purchase_invoices i JOIN suppliers s ON s.id=i.supplier_id ORDER BY i.id DESC""")

    def invoice_detail(self, kind: str, invoice_no: str) -> Tuple[sqlite3.Row, List[sqlite3.Row]]:
        if kind == "sale":
            head = self.list_rows("""SELECT i.*,c.name AS party_name,c.address AS party_address,sm.name AS salesman_name,r.name AS route_name
                FROM sales_invoices i JOIN customers c ON c.id=i.customer_id JOIN salesmen sm ON sm.id=i.salesman_id
                JOIN routes r ON r.id=i.route_id WHERE i.invoice_no=?""", (invoice_no,))
            items = self.list_rows("""SELECT p.code,p.name,p.brand,p.packing,si.packs,si.bonus_packs,si.discount,si.rate,si.line_total,si.units_sold
                FROM sales_items si JOIN products p ON p.id=si.product_id WHERE si.invoice_id=(SELECT id FROM sales_invoices WHERE invoice_no=?)""", (invoice_no,))
        else:
            head = self.list_rows("""SELECT i.*,s.name AS party_name,s.address AS party_address
                FROM purchase_invoices i JOIN suppliers s ON s.id=i.supplier_id WHERE i.invoice_no=?""", (invoice_no,))
            items = self.list_rows("""SELECT p.code,p.name,p.brand,p.packing,pi.packs,pi.bonus_packs,pi.discount,pi.rate,pi.line_total,pi.units_added AS units_sold
                FROM purchase_items pi JOIN products p ON p.id=pi.product_id WHERE pi.invoice_id=(SELECT id FROM purchase_invoices WHERE invoice_no=?)""", (invoice_no,))
        if not head:
            raise ValueError("Invoice not found.")
        return head[0], items

    def backup_to(self, target: os.PathLike[str] | str) -> None:
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(self.path)) as source, sqlite3.connect(str(target)) as dest:
            source.backup(dest)
