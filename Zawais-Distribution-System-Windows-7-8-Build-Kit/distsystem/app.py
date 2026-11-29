"""Offline desktop Distribution System. No network access is used."""
from __future__ import annotations

import html
import json
import os
import shutil
import sys
import tempfile
import tkinter as tk
import webbrowser
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any, Dict, List, Optional

from .database import APP_NAME, Database
from .exchange import (
    create_legacy_mdb_package,
    export_csv_bundle,
    export_data_package,
    import_data_package,
    import_legacy_package,
)
from .paths import app_root, data_dir, resource_path

BASE_DIR = app_root()
DATA_DIR = data_dir()
DB_PATH = DATA_DIR / "distribution_system.sqlite3"


def money(value: Any) -> str:
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return "0.00"


def as_float(value: str, label: str) -> float:
    try:
        number = float(value.strip() or "0")
    except ValueError:
        raise ValueError(f"{label} must be a number.")
    return number


def as_int(value: str, label: str) -> int:
    try:
        return int(value.strip())
    except ValueError:
        raise ValueError(f"{label} must be a whole number.")


class LoginDialog(tk.Toplevel):
    def __init__(self, parent: tk.Tk, db: Database):
        super().__init__(parent)
        self.db = db
        self.username: Optional[str] = None
        self.title("Sign in")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        body = ttk.Frame(self, padding=24)
        body.grid(sticky="nsew")
        ttk.Label(body, text="Distribution System", font=("TkDefaultFont", 17, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        ttk.Label(body, text="Sign in to this computer's local database", foreground="#606b78").grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 18))
        ttk.Label(body, text="Username").grid(row=2, column=0, sticky="w", pady=5)
        self.user = ttk.Entry(body, width=28)
        self.user.grid(row=2, column=1, sticky="ew", pady=5)
        self.user.insert(0, "admin")
        ttk.Label(body, text="Password").grid(row=3, column=0, sticky="w", pady=5)
        self.pwd = ttk.Entry(body, width=28, show="•")
        self.pwd.grid(row=3, column=1, sticky="ew", pady=5)
        self.pwd.insert(0, "admin")
        ttk.Label(body, text="First login: admin / admin. Change it after signing in.", foreground="#8a5a24", wraplength=300).grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 14))
        ttk.Button(body, text="Sign in", command=self.login).grid(row=5, column=1, sticky="e")
        self.bind("<Return>", lambda _e: self.login())
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.user.focus_set()
        self.update_idletasks()
        self.geometry(f"+{parent.winfo_rootx()+120}+{parent.winfo_rooty()+100}")

    def login(self):
        user = self.user.get().strip()
        if self.db.authenticate(user, self.pwd.get()):
            self.username = user
            self.destroy()
        else:
            messagebox.showerror("Sign in failed", "Username or password is incorrect.", parent=self)
            self.pwd.focus_set()
            self.pwd.selection_range(0, tk.END)

    def cancel(self):
        self.username = None
        self.destroy()


class BasePage(ttk.Frame):
    def __init__(self, parent, app: "DistributionApp"):
        super().__init__(parent, padding=12)
        self.app = app
        self.db = app.db

    def error(self, exc: Exception):
        messagebox.showerror("Could not complete", str(exc), parent=self)

    def info(self, message: str):
        messagebox.showinfo("Distribution System", message, parent=self)

    def make_tree(self, parent, columns, headings=None, height=10):
        tree = ttk.Treeview(parent, columns=columns, show="headings", height=height, selectmode="browse")
        headings = headings or columns
        for col, heading in zip(columns, headings):
            tree.heading(col, text=heading)
            tree.column(col, width=120, anchor="w")
        y = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        x = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        tree.grid(row=0, column=0, sticky="nsew")
        y.grid(row=0, column=1, sticky="ns")
        x.grid(row=1, column=0, sticky="ew")
        parent.rowconfigure(0, weight=1)
        parent.columnconfigure(0, weight=1)
        return tree

    def set_combo(self, combo: ttk.Combobox, rows, label_fn):
        mapping = {}
        values = []
        for row in rows:
            label = label_fn(row)
            mapping[label] = int(row["id"])
            values.append(label)
        combo["values"] = values
        combo._id_map = mapping
        if values and combo.get() not in values:
            combo.set(values[0])
        elif not values:
            combo.set("")
        return mapping

    @staticmethod
    def combo_id(combo: ttk.Combobox) -> int:
        return int(getattr(combo, "_id_map", {}).get(combo.get(), 0))


class DashboardPage(BasePage):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.columnconfigure(0, weight=1)
        ttk.Label(self, text="Business overview", font=("TkDefaultFont", 18, "bold")).grid(row=0, column=0, sticky="w", pady=(0, 12))
        self.cards = ttk.Frame(self)
        self.cards.grid(row=1, column=0, sticky="ew")
        for col in range(4):
            self.cards.columnconfigure(col, weight=1)
        self.values = {}
        card_defs = [("companies", "Companies"), ("products", "Products"), ("customers", "Customers"), ("suppliers", "Suppliers"),
                     ("sales_today", "Sales today"), ("purchases_today", "Purchases today"), ("warehouse_units", "Warehouse stock (units)")]
        for idx, (key, label) in enumerate(card_defs):
            frame = ttk.LabelFrame(self.cards, text=label, padding=12)
            frame.grid(row=idx // 4, column=idx % 4, sticky="nsew", padx=5, pady=5)
            value = ttk.Label(frame, text="0", font=("TkDefaultFont", 17, "bold"))
            value.pack(anchor="w")
            self.values[key] = value
        ttk.Label(self, text="Quick start", font=("TkDefaultFont", 13, "bold")).grid(row=2, column=0, sticky="w", pady=(18, 6))
        ttk.Label(self, text="1. Add companies and products.  2. Set up routes, salesmen and assignments.\n3. Add customers and suppliers.  4. Enter purchases to receive warehouse stock.\n5. Issue stock to a salesman, then create sales invoices for customers on that route.", justify="left").grid(row=3, column=0, sticky="w")
        ttk.Button(self, text="Refresh overview", command=self.refresh).grid(row=4, column=0, sticky="w", pady=14)
        self.refresh()

    def refresh(self):
        data = self.db.dashboard()
        for key, label in self.values.items():
            label.config(text=money(data[key]) if key in ("sales_today", "purchases_today") else f"{data[key]:,.0f}")


class CompanyPage(BasePage):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.row_id = None
        self.columnconfigure(0, weight=1); self.rowconfigure(1, weight=1)
        form = ttk.LabelFrame(self, text="Company details", padding=10); form.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.name = tk.StringVar(); self.code = tk.StringVar()
        ttk.Label(form, text="Company name").grid(row=0, column=0, sticky="w", padx=4, pady=4)
        ttk.Entry(form, textvariable=self.name, width=32).grid(row=0, column=1, sticky="w", padx=4, pady=4)
        ttk.Label(form, text="Company code (e.g. 1000, 2000)").grid(row=0, column=2, sticky="w", padx=4, pady=4)
        ttk.Entry(form, textvariable=self.code, width=14).grid(row=0, column=3, sticky="w", padx=4, pady=4)
        actions = ttk.Frame(form); actions.grid(row=1, column=0, columnspan=4, sticky="w", pady=6)
        ttk.Button(actions, text="Save / update", command=self.save).pack(side="left", padx=3)
        ttk.Button(actions, text="New", command=self.clear).pack(side="left", padx=3)
        ttk.Button(actions, text="Delete selected", command=self.delete).pack(side="left", padx=3)
        grid = ttk.Frame(self); grid.grid(row=1, column=0, sticky="nsew")
        self.tree = self.make_tree(grid, ("id", "name", "code"), ("ID", "Company", "Code"))
        self.tree.bind("<<TreeviewSelect>>", self.select)
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for r in self.db.list_rows("SELECT id,name,code FROM companies ORDER BY code"):
            self.tree.insert("", "end", values=(r["id"], r["name"], r["code"]))
        self.app.refresh_combos()

    def select(self, _e=None):
        item = self.tree.selection()
        if item:
            vals = self.tree.item(item[0], "values")
            self.row_id = int(vals[0]); self.name.set(vals[1]); self.code.set(vals[2])

    def save(self):
        try:
            if not self.name.get().strip(): raise ValueError("Company name is required.")
            code = as_int(self.code.get(), "Company code")
            self.db.save_company(self.row_id, self.name.get(), code)
            self.clear(); self.refresh()
        except Exception as exc: self.error(exc)

    def clear(self): self.row_id = None; self.name.set(""); self.code.set("")

    def delete(self):
        if self.row_id and messagebox.askyesno("Confirm", "Delete this company? Products linked to it cannot be deleted.", parent=self):
            try: self.db.delete_row("companies", self.row_id); self.clear(); self.refresh()
            except Exception as exc: self.error(exc)


class ProductPage(BasePage):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.row_id = None
        self.columnconfigure(0, weight=1); self.rowconfigure(1, weight=1)
        form = ttk.LabelFrame(self, text="Product details", padding=10); form.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.vars = {k: tk.StringVar(value=v) for k,v in {"code":"", "name":"", "brand":"", "packing":"1", "unit":"pcs", "purchase_rate":"0", "sale_rate":"0"}.items()}
        self.company = ttk.Combobox(form, state="readonly", width=28)
        ttk.Label(form, text="Company").grid(row=0,column=0,sticky="w",padx=4,pady=4); self.company.grid(row=0,column=1,sticky="w",padx=4,pady=4)
        self.company.bind("<<ComboboxSelected>>", self.auto_code)
        labels = [("code","Product code"),("name","Product name"),("brand","Brand"),("packing","Packing (base units per pack)"),("unit","Base unit"),("purchase_rate","Purchase rate per pack"),("sale_rate","Sale rate per pack")]
        positions = [(0,2),(1,0),(1,2),(2,0),(2,2),(3,0),(3,2)]
        for (key,label),(r,c) in zip(labels,positions):
            ttk.Label(form,text=label).grid(row=r,column=c,sticky="w",padx=4,pady=4)
            ttk.Entry(form,textvariable=self.vars[key],width=30).grid(row=r,column=c+1,sticky="w",padx=4,pady=4)
        actions=ttk.Frame(form); actions.grid(row=4,column=0,columnspan=4,sticky="w",pady=6)
        ttk.Button(actions,text="Save / update",command=self.save).pack(side="left",padx=3)
        ttk.Button(actions,text="New",command=self.clear).pack(side="left",padx=3)
        ttk.Button(actions,text="Delete selected",command=self.delete).pack(side="left",padx=3)
        ttk.Label(form,text="Stock is tracked in base units. Invoice quantities are packs/cartons; packing converts packs into stock units.",foreground="#657181").grid(row=5,column=0,columnspan=4,sticky="w",padx=4,pady=(4,0))
        grid=ttk.Frame(self); grid.grid(row=1,column=0,sticky="nsew")
        self.tree=self.make_tree(grid,("id","code","company","name","brand","packing","unit","purchase","sale"),("ID","Code","Company","Product","Brand","Packing","Unit","Purchase rate","Sale rate"))
        self.tree.bind("<<TreeviewSelect>>",self.select)
        self.refresh()

    def refresh(self):
        rows=self.db.list_rows("SELECT id,name,code FROM companies ORDER BY code")
        self.set_combo(self.company,rows,lambda r:f"{r['code']} — {r['name']}")
        self.tree.delete(*self.tree.get_children())
        for r in self.db.list_rows("SELECT p.*,c.name AS company_name FROM products p JOIN companies c ON c.id=p.company_id ORDER BY p.code"):
            self.tree.insert("","end",values=(r["id"],r["code"],r["company_name"],r["name"],r["brand"],r["packing"],r["unit"],money(r["purchase_rate"]),money(r["sale_rate"])))
        self.app.refresh_combos()

    def auto_code(self,_e=None):
        try:
            cid=self.combo_id(self.company)
            if cid and not self.row_id: self.vars["code"].set(str(self.db.next_product_code(cid)))
        except Exception as exc: self.error(exc)

    def select(self,_e=None):
        sel=self.tree.selection()
        if not sel:return
        v=self.tree.item(sel[0],"values"); self.row_id=int(v[0])
        row=self.db.list_rows("SELECT * FROM products WHERE id=?",(self.row_id,))[0]
        for k in self.vars:self.vars[k].set(str(row[k]))
        c=self.db.list_rows("SELECT code,name FROM companies WHERE id=?",(row["company_id"],))[0]
        self.company.set(f"{c['code']} — {c['name']}")

    def save(self):
        try:
            cid=self.combo_id(self.company)
            if not cid: raise ValueError("Add and select a company first.")
            if not self.vars["name"].get().strip(): raise ValueError("Product name is required.")
            self.db.save_product(self.row_id,as_int(self.vars["code"].get(),"Product code"),cid,self.vars["name"].get(),self.vars["brand"].get(),as_int(self.vars["packing"].get(),"Packing"),self.vars["unit"].get(),as_float(self.vars["purchase_rate"].get(),"Purchase rate"),as_float(self.vars["sale_rate"].get(),"Sale rate"))
            self.clear();self.refresh()
        except Exception as exc:self.error(exc)

    def clear(self):
        self.row_id=None
        for k,v in {"code":"","name":"","brand":"","packing":"1","unit":"pcs","purchase_rate":"0","sale_rate":"0"}.items():self.vars[k].set(v)
        self.auto_code()

    def delete(self):
        if self.row_id and messagebox.askyesno("Confirm","Delete this product? Products used in invoices or stock cannot be deleted.",parent=self):
            try:self.db.delete_row("products",self.row_id);self.clear();self.refresh()
            except Exception as exc:self.error(exc)


class MasterPage(BasePage):
    CONFIG = {
      "routes": ("Routes", [("name","Route name","text")], "SELECT id,name FROM routes ORDER BY name", ("id","name"), ("ID","Route name")),
      "salesmen": ("Salesmen", [("name","Salesman name","text"),("phone","Phone","text"),("address","Address","text")], "SELECT id,name,phone,address FROM salesmen ORDER BY name", ("id","name","phone","address"), ("ID","Name","Phone","Address")),
      "customers": ("Customers", [("name","Customer name","text"),("address","Address","text"),("phone","Phone","text"),("route_id","Route","route"),("opening_balance","Opening balance","number")], "SELECT c.id,c.name,c.address,c.phone,r.name AS route,c.opening_balance FROM customers c JOIN routes r ON r.id=c.route_id ORDER BY c.name", ("id","name","address","phone","route","opening_balance"), ("ID","Customer","Address","Phone","Route","Opening balance")),
      "suppliers": ("Suppliers", [("name","Supplier name","text"),("address","Address","text"),("phone","Phone","text"),("opening_balance","Opening balance","number")], "SELECT id,name,address,phone,opening_balance FROM suppliers ORDER BY name", ("id","name","address","phone","opening_balance"), ("ID","Supplier","Address","Phone","Opening balance")),
    }
    def __init__(self,parent,app,table):
        super().__init__(parent,app); self.table=table; self.title,self.fields,self.sql,self.columns,self.headings=self.CONFIG[table]; self.row_id=None;self.vars={};self.controls={}
        self.columnconfigure(0,weight=1);self.rowconfigure(1,weight=1)
        form=ttk.LabelFrame(self,text=f"{self.title} details",padding=10);form.grid(row=0,column=0,sticky="ew",pady=(0,10))
        for idx,(key,label,kind) in enumerate(self.fields):
            r=idx//3;c=(idx%3)*2
            ttk.Label(form,text=label).grid(row=r,column=c,sticky="w",padx=4,pady=4)
            var=tk.StringVar(value="0" if kind=="number" else "")
            self.vars[key]=var
            if kind=="route":
                control=ttk.Combobox(form,textvariable=var,state="readonly",width=26)
                control._id_map={}
            else: control=ttk.Entry(form,textvariable=var,width=29)
            control.grid(row=r,column=c+1,sticky="w",padx=4,pady=4);self.controls[key]=control
        actions=ttk.Frame(form);actions.grid(row=(len(self.fields)+2)//3,column=0,columnspan=6,sticky="w",pady=6)
        ttk.Button(actions,text="Save / update",command=self.save).pack(side="left",padx=3)
        ttk.Button(actions,text="New",command=self.clear).pack(side="left",padx=3)
        ttk.Button(actions,text="Delete selected",command=self.delete).pack(side="left",padx=3)
        grid=ttk.Frame(self);grid.grid(row=1,column=0,sticky="nsew")
        self.tree=self.make_tree(grid,self.columns,self.headings);self.tree.bind("<<TreeviewSelect>>",self.select)
        self.refresh()

    def refresh(self):
        if "route_id" in self.controls:
            routes=self.db.list_rows("SELECT id,name FROM routes ORDER BY name")
            self.set_combo(self.controls["route_id"],routes,lambda r:r["name"])
        self.tree.delete(*self.tree.get_children())
        for row in self.db.list_rows(self.sql):
            vals=[]
            for col in self.columns:
                val=row[col]
                if col=="opening_balance":val=money(val)
                vals.append(val)
            self.tree.insert("","end",values=vals)
        self.app.refresh_combos()

    def select(self,_e=None):
        sel=self.tree.selection()
        if not sel:return
        vals=self.tree.item(sel[0],"values");self.row_id=int(vals[0])
        if self.table=="customers":row=self.db.list_rows("SELECT * FROM customers WHERE id=?",(self.row_id,))[0]
        else:row=self.db.list_rows(f"SELECT * FROM {self.table} WHERE id=?",(self.row_id,))[0]
        for key,var in self.vars.items():
            if key=="route_id":
                route=self.db.list_rows("SELECT name FROM routes WHERE id=?",(row[key],))
                var.set(route[0]["name"] if route else "")
            else:var.set(str(row[key] if row[key] is not None else ""))

    def save(self):
        try:
            values={}
            for key,label,kind in self.fields:
                raw=self.vars[key].get().strip()
                if kind=="number":values[key]=as_float(raw,label)
                elif kind=="route":
                    rid=self.controls[key]._id_map.get(raw,0)
                    if not rid:raise ValueError("Add and select a route first.")
                    values[key]=rid
                else:
                    if key=="name" and not raw:raise ValueError(f"{label} is required.")
                    values[key]=raw
            self.db.save_simple(self.table,self.row_id,values);self.clear();self.refresh()
        except Exception as exc:self.error(exc)

    def clear(self):
        self.row_id=None
        for key,label,kind in self.fields:self.vars[key].set("0" if kind=="number" else "")
        if "route_id" in self.controls and self.controls["route_id"]["values"]:
            self.controls["route_id"].current(0)

    def delete(self):
        if self.row_id and messagebox.askyesno("Confirm",f"Delete selected {self.title.lower()} record? It cannot be deleted if transactions refer to it.",parent=self):
            try:self.db.delete_row(self.table,self.row_id);self.clear();self.refresh()
            except Exception as exc:self.error(exc)


class AssignmentPage(BasePage):
    def __init__(self,parent,app):
        super().__init__(parent,app);self.columnconfigure(0,weight=1);self.rowconfigure(1,weight=1)
        form=ttk.LabelFrame(self,text="Assign a route to a salesman",padding=10);form.grid(row=0,column=0,sticky="ew",pady=(0,10))
        self.salesman=ttk.Combobox(form,state="readonly",width=30);self.route=ttk.Combobox(form,state="readonly",width=30)
        ttk.Label(form,text="Salesman").grid(row=0,column=0,padx=4,pady=4);self.salesman.grid(row=0,column=1,padx=4,pady=4)
        ttk.Label(form,text="Route").grid(row=0,column=2,padx=4,pady=4);self.route.grid(row=0,column=3,padx=4,pady=4)
        ttk.Button(form,text="Assign",command=self.assign).grid(row=0,column=4,padx=8)
        grid=ttk.Frame(self);grid.grid(row=1,column=0,sticky="nsew")
        self.tree=self.make_tree(grid,("salesman_id","salesman","route_id","route"),("Salesman ID","Salesman","Route ID","Route"))
        ttk.Button(self,text="Remove selected assignment",command=self.remove).grid(row=2,column=0,sticky="w",pady=8)
        self.refresh()
    def refresh(self):
        self.set_combo(self.salesman,self.db.list_rows("SELECT id,name FROM salesmen ORDER BY name"),lambda r:r["name"])
        self.set_combo(self.route,self.db.list_rows("SELECT id,name FROM routes ORDER BY name"),lambda r:r["name"])
        self.tree.delete(*self.tree.get_children())
        for r in self.db.list_rows("SELECT sr.salesman_id,s.name AS salesman,sr.route_id,rt.name AS route FROM salesman_routes sr JOIN salesmen s ON s.id=sr.salesman_id JOIN routes rt ON rt.id=sr.route_id ORDER BY s.name,rt.name"):
            self.tree.insert("","end",values=(r["salesman_id"],r["salesman"],r["route_id"],r["route"]))
    def assign(self):
        try:
            if not self.combo_id(self.salesman) or not self.combo_id(self.route):raise ValueError("Add a salesman and route first.")
            self.db.assign_route(self.combo_id(self.salesman),self.combo_id(self.route));self.refresh()
        except Exception as exc:self.error(exc)
    def remove(self):
        sel=self.tree.selection()
        if sel:
            v=self.tree.item(sel[0],"values")
            try:self.db.unassign_route(int(v[0]),int(v[2]));self.refresh()
            except Exception as exc:self.error(exc)


class InvoicePage(BasePage):
    def __init__(self,parent,app,kind):
        super().__init__(parent,app);self.kind=kind;self.items=[];self.title="Purchase invoice" if kind=="purchase" else "Sales invoice"
        self.columnconfigure(0,weight=1);self.rowconfigure(2,weight=1)
        header=ttk.LabelFrame(self,text=f"{self.title} header",padding=10);header.grid(row=0,column=0,sticky="ew",pady=(0,8))
        self.date=tk.StringVar(value=date.today().isoformat());self.party=ttk.Combobox(header,state="readonly",width=30)
        ttk.Label(header,text="Supplier" if kind=="purchase" else "Customer route / salesman selection below").grid(row=0,column=0,sticky="w",padx=4,pady=4)
        self.party.grid(row=0,column=1,sticky="w",padx=4,pady=4)
        ttk.Label(header,text="Invoice date (YYYY-MM-DD)").grid(row=0,column=2,sticky="w",padx=4,pady=4)
        ttk.Entry(header,textvariable=self.date,width=14).grid(row=0,column=3,sticky="w",padx=4,pady=4)
        self.supplier_date=tk.StringVar(value=date.today().isoformat());self.supplier_no=tk.StringVar()
        self.salesman=ttk.Combobox(header,state="readonly",width=23);self.route=ttk.Combobox(header,state="readonly",width=23);self.customer=ttk.Combobox(header,state="readonly",width=30)
        if kind=="purchase":
            ttk.Label(header,text="Supplier invoice date").grid(row=1,column=0,sticky="w",padx=4,pady=4)
            ttk.Entry(header,textvariable=self.supplier_date,width=20).grid(row=1,column=1,sticky="w",padx=4,pady=4)
            ttk.Label(header,text="Supplier invoice no.").grid(row=1,column=2,sticky="w",padx=4,pady=4)
            ttk.Entry(header,textvariable=self.supplier_no,width=23).grid(row=1,column=3,sticky="w",padx=4,pady=4)
        else:
            ttk.Label(header,text="Salesman").grid(row=1,column=0,sticky="w",padx=4,pady=4);self.salesman.grid(row=1,column=1,sticky="w",padx=4,pady=4)
            ttk.Label(header,text="Route").grid(row=1,column=2,sticky="w",padx=4,pady=4);self.route.grid(row=1,column=3,sticky="w",padx=4,pady=4)
            ttk.Label(header,text="Customer").grid(row=2,column=0,sticky="w",padx=4,pady=4);self.customer.grid(row=2,column=1,columnspan=2,sticky="w",padx=4,pady=4)
            self.salesman.bind("<<ComboboxSelected>>",self.filter_routes)
            self.route.bind("<<ComboboxSelected>>",self.filter_customers)
        lines=ttk.LabelFrame(self,text="Invoice items",padding=10);lines.grid(row=1,column=0,sticky="ew",pady=6)
        self.product=ttk.Combobox(lines,state="readonly",width=38);self.product.grid(row=0,column=0,columnspan=2,sticky="w",padx=4,pady=4)
        self.product.bind("<<ComboboxSelected>>",self.product_selected)
        self.qty=tk.StringVar(value="1");self.bonus=tk.StringVar(value="0");self.discount=tk.StringVar(value="0");self.rate=tk.StringVar(value="0")
        for idx,(label,var,width) in enumerate((("Qty (packs/cartons)",self.qty,12),("Bonus packs",self.bonus,10),("Discount",self.discount,12),("Rate per pack",self.rate,12))):
            ttk.Label(lines,text=label).grid(row=1,column=idx*2,sticky="w",padx=4);ttk.Entry(lines,textvariable=var,width=width).grid(row=1,column=idx*2+1,sticky="w",padx=4,pady=4)
        ttk.Button(lines,text="Add item",command=self.add_item).grid(row=1,column=8,padx=8)
        self.line_tree=self.make_tree(ttk.Frame(lines),("product","qty","bonus","discount","rate","amount"),("Product","Qty","Bonus","Discount","Rate","Amount"),height=6)
        line_frame=self.line_tree.master
        line_frame.grid(row=2,column=0,columnspan=9,sticky="nsew",pady=(5,0))
        lines.columnconfigure(0,weight=1)
        bottom=ttk.Frame(self);bottom.grid(row=2,column=0,sticky="ew",pady=8)
        self.total_label=ttk.Label(bottom,text="Invoice total: 0.00",font=("TkDefaultFont",14,"bold"));self.total_label.pack(side="left")
        ttk.Button(bottom,text="Remove selected item",command=self.remove_item).pack(side="left",padx=8)
        ttk.Button(bottom,text="Save invoice",command=self.save).pack(side="right",padx=3)
        ttk.Button(bottom,text="Clear invoice",command=self.clear).pack(side="right",padx=3)
        ttk.Label(self,text="Free bonus packs are included in stock movement but not charged. Sales require sufficient stock issued to the selected salesman.",foreground="#657181").grid(row=3,column=0,sticky="w")
        self.refresh()

    def refresh(self):
        self.set_combo(self.product,self.db.list_rows("SELECT id,code,name FROM products WHERE active=1 ORDER BY code"),lambda r:f"{r['code']} — {r['name']}")
        if self.kind=="purchase":self.set_combo(self.party,self.db.list_rows("SELECT id,name FROM suppliers WHERE active=1 ORDER BY name"),lambda r:r["name"])
        else:
            self.set_combo(self.salesman,self.db.list_rows("SELECT id,name FROM salesmen ORDER BY name"),lambda r:r["name"])
            self.filter_routes()
        self.product_selected()

    def filter_routes(self,_e=None):
        sid=self.combo_id(self.salesman)
        rows=self.db.list_rows("SELECT r.id,r.name FROM routes r JOIN salesman_routes sr ON sr.route_id=r.id WHERE sr.salesman_id=? ORDER BY r.name",(sid,)) if sid else []
        self.set_combo(self.route,rows,lambda r:r["name"])
        self.filter_customers()

    def filter_customers(self,_e=None):
        rid=self.combo_id(self.route)
        rows=self.db.list_rows("SELECT id,name FROM customers WHERE active=1 AND route_id=? ORDER BY name",(rid,)) if rid else []
        self.set_combo(self.customer,rows,lambda r:r["name"])

    def product_selected(self,_e=None):
        pid=self.combo_id(self.product)
        if pid:
            r=self.db.list_rows("SELECT purchase_rate,sale_rate FROM products WHERE id=?",(pid,))[0]
            self.rate.set(str(r["purchase_rate"] if self.kind=="purchase" else r["sale_rate"]))

    def add_item(self):
        try:
            pid=self.combo_id(self.product)
            if not pid:raise ValueError("Add and select a product first.")
            p=self.db.list_rows("SELECT name,packing FROM products WHERE id=?",(pid,))[0]
            qty=as_float(self.qty.get(),"Quantity");bonus=as_float(self.bonus.get(),"Bonus packs");discount=as_float(self.discount.get(),"Discount");rate=as_float(self.rate.get(),"Rate")
            if qty<=0 or bonus<0 or discount<0 or rate<0:raise ValueError("Quantity must be positive; bonus, discount and rate cannot be negative.")
            amount=qty*rate-discount
            if amount<0:raise ValueError("Discount cannot exceed line amount.")
            self.items.append({"product_id":pid,"product":p["name"],"packs":qty,"bonus_packs":bonus,"discount":discount,"rate":rate,"line_total":amount})
            self.refresh_lines()
            self.qty.set("1");self.bonus.set("0");self.discount.set("0")
        except Exception as exc:self.error(exc)

    def refresh_lines(self):
        self.line_tree.delete(*self.line_tree.get_children())
        for idx,i in enumerate(self.items):
            self.line_tree.insert("","end",iid=str(idx),values=(i["product"],i["packs"],i["bonus_packs"],money(i["discount"]),money(i["rate"]),money(i["line_total"])))
        self.total_label.config(text=f"Invoice total: {money(sum(i['line_total'] for i in self.items))}")

    def remove_item(self):
        sel=self.line_tree.selection()
        if sel:
            del self.items[int(sel[0])];self.refresh_lines()

    def clear(self):
        self.items=[];self.refresh_lines();self.date.set(date.today().isoformat())
        if self.kind=="purchase":self.supplier_date.set(date.today().isoformat());self.supplier_no.set("")

    def save(self):
        try:
            try:date.fromisoformat(self.date.get().strip())
            except ValueError:raise ValueError("Invoice date must use YYYY-MM-DD format.")
            if self.kind=="purchase":
                sid=self.combo_id(self.party)
                if not sid:raise ValueError("Add and select a supplier first.")
                inv=self.db.save_purchase(sid,self.date.get().strip(),self.supplier_date.get().strip(),self.supplier_no.get().strip(),self.items)
            else:
                try:date.fromisoformat(self.date.get().strip())
                except ValueError:raise ValueError("Invoice date must use YYYY-MM-DD format.")
                ids=[self.combo_id(x) for x in (self.salesman,self.route,self.customer)]
                if not all(ids):raise ValueError("Select a salesman, an assigned route and a customer.")
                inv=self.db.save_sale(ids[0],ids[1],ids[2],self.date.get().strip(),self.items)
            self.info(f"Invoice {inv} saved successfully.")
            if messagebox.askyesno("Print invoice", "Open a printable local invoice now?", parent=self):
                self.app.print_invoice("purchase" if self.kind=="purchase" else "sale",inv)
            self.clear();self.app.refresh_all()
        except Exception as exc:self.error(exc)


class StockPage(BasePage):
    def __init__(self,parent,app):
        super().__init__(parent,app);self.columnconfigure(0,weight=1);self.rowconfigure(1,weight=1)
        form=ttk.LabelFrame(self,text="Issue stock from warehouse to salesman",padding=10);form.grid(row=0,column=0,sticky="ew",pady=(0,10))
        self.salesman=ttk.Combobox(form,state="readonly",width=28);self.product=ttk.Combobox(form,state="readonly",width=40);self.packs=tk.StringVar(value="1");self.mdate=tk.StringVar(value=date.today().isoformat());self.notes=tk.StringVar()
        for idx,(label,control) in enumerate((("Salesman",self.salesman),("Product",self.product),("Quantity (packs)",ttk.Entry(form,textvariable=self.packs,width=12)),("Date (YYYY-MM-DD)",ttk.Entry(form,textvariable=self.mdate,width=14)),("Notes",ttk.Entry(form,textvariable=self.notes,width=28)))):
            ttk.Label(form,text=label).grid(row=0,column=idx*2,sticky="w",padx=4,pady=4);control.grid(row=0,column=idx*2+1,sticky="w",padx=4,pady=4)
        ttk.Button(form,text="Issue stock",command=self.issue).grid(row=1,column=0,padx=4,pady=6,sticky="w")
        grid=ttk.Frame(self);grid.grid(row=1,column=0,sticky="nsew")
        self.tree=self.make_tree(grid,("code","product","packing","warehouse","salesman"),("Code","Product","Packing","Warehouse units","Salesman units"))
        self.refresh()
    def refresh(self):
        self.set_combo(self.salesman,self.db.list_rows("SELECT id,name FROM salesmen ORDER BY name"),lambda r:r["name"])
        self.salesman.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        self.set_combo(self.product,self.db.list_rows("SELECT id,code,name FROM products WHERE active=1 ORDER BY code"),lambda r:f"{r['code']} — {r['name']}")
        self.tree.delete(*self.tree.get_children())
        for r in self.db.stock_report():
            sid=self.combo_id(self.salesman)
            salesman_units=0
            if sid:
                rows=self.db.stock_report(sid);found=next((x for x in rows if x["code"]==r["code"]),None);salesman_units=found["units"] if found else 0
            self.tree.insert("","end",values=(r["code"],r["name"],r["packing"],f"{r['units']:g}",f"{salesman_units:g}"))
    def issue(self):
        try:
            sid=self.combo_id(self.salesman);pid=self.combo_id(self.product)
            if not sid or not pid:raise ValueError("Select a salesman and product.")
            try:date.fromisoformat(self.mdate.get().strip())
            except ValueError:raise ValueError("Date must use YYYY-MM-DD format.")
            self.db.save_transfer(sid,pid,as_float(self.packs.get(),"Quantity"),self.mdate.get().strip(),self.notes.get())
            self.info("Stock issued to salesman.");self.packs.set("1");self.refresh()
        except Exception as exc:self.error(exc)


class CashPage(BasePage):
    def __init__(self,parent,app):
        super().__init__(parent,app);self.columnconfigure(0,weight=1);self.rowconfigure(1,weight=1)
        form=ttk.LabelFrame(self,text="Customer receipt / supplier payment",padding=10);form.grid(row=0,column=0,sticky="ew",pady=(0,10))
        self.party_type=tk.StringVar(value="customer");self.party=ttk.Combobox(form,state="readonly",width=30);self.amount=tk.StringVar(value="0");self.txn_date=tk.StringVar(value=date.today().isoformat());self.notes=tk.StringVar()
        ttk.Radiobutton(form,text="Customer receipt",variable=self.party_type,value="customer",command=self.refresh_parties).grid(row=0,column=0,sticky="w",padx=4,pady=4)
        ttk.Radiobutton(form,text="Supplier payment",variable=self.party_type,value="supplier",command=self.refresh_parties).grid(row=0,column=1,sticky="w",padx=4,pady=4)
        ttk.Label(form,text="Account").grid(row=1,column=0,sticky="w",padx=4,pady=4);self.party.grid(row=1,column=1,sticky="w",padx=4,pady=4)
        ttk.Label(form,text="Amount").grid(row=1,column=2,sticky="w",padx=4,pady=4);ttk.Entry(form,textvariable=self.amount,width=15).grid(row=1,column=3,sticky="w",padx=4,pady=4)
        ttk.Label(form,text="Date").grid(row=1,column=4,sticky="w",padx=4,pady=4);ttk.Entry(form,textvariable=self.txn_date,width=14).grid(row=1,column=5,sticky="w",padx=4,pady=4)
        ttk.Label(form,text="Notes").grid(row=2,column=0,sticky="w",padx=4,pady=4);ttk.Entry(form,textvariable=self.notes,width=60).grid(row=2,column=1,columnspan=3,sticky="w",padx=4,pady=4)
        ttk.Button(form,text="Save transaction",command=self.save).grid(row=2,column=4,columnspan=2,sticky="e",padx=4)
        grid=ttk.Frame(self);grid.grid(row=1,column=0,sticky="nsew")
        self.tree=self.make_tree(grid,("date","type","party","reference","amount"),("Date","Type","Account","Reference","Amount"))
        self.refresh_parties();self.refresh_history()
    def refresh_parties(self):
        if self.party_type.get()=="customer":rows=self.db.list_rows("SELECT id,name FROM customers WHERE active=1 ORDER BY name")
        else:rows=self.db.list_rows("SELECT id,name FROM suppliers WHERE active=1 ORDER BY name")
        self.set_combo(self.party,rows,lambda r:r["name"])
    def refresh_history(self):
        self.tree.delete(*self.tree.get_children())
        rows=self.db.list_rows("SELECT txn_date,kind,party_type,party_id,reference,amount FROM cash_transactions ORDER BY id DESC LIMIT 200")
        for r in rows:
            table="customers" if r["party_type"]=="customer" else "suppliers"
            name=self.db.list_rows(f"SELECT name FROM {table} WHERE id=?",(r["party_id"],))
            self.tree.insert("","end",values=(r["txn_date"],r["kind"],name[0]["name"] if name else "(deleted)",r["reference"],money(r["amount"])))
    def save(self):
        try:
            pid=self.combo_id(self.party);amount=as_float(self.amount.get(),"Amount")
            if not pid:raise ValueError("Select an account.")
            try:date.fromisoformat(self.txn_date.get().strip())
            except ValueError:raise ValueError("Date must use YYYY-MM-DD format.")
            self.db.record_cash(self.party_type.get(),pid,self.txn_date.get().strip(),amount,self.notes.get())
            self.info("Account transaction saved.");self.amount.set("0");self.notes.set("");self.refresh_history();self.app.refresh_all()
        except Exception as exc:self.error(exc)


class ReportsPage(BasePage):
    def __init__(self,parent,app):
        super().__init__(parent,app);self.columnconfigure(0,weight=1);self.rowconfigure(1,weight=1)
        top=ttk.Frame(self);top.grid(row=0,column=0,sticky="ew",pady=(0,8))
        self.kind=ttk.Combobox(top,state="readonly",width=30,values=("Sales invoices","Purchase invoices","Warehouse stock","Customer balances","Supplier balances","Salesman stock"));self.kind.current(0);self.kind.pack(side="left",padx=4)
        self.salesman=ttk.Combobox(top,state="readonly",width=25);self.salesman.pack(side="left",padx=4)
        ttk.Button(top,text="Refresh report",command=self.refresh).pack(side="left",padx=4)
        ttk.Button(top,text="Print selected invoice",command=self.print_selected).pack(side="left",padx=4)
        grid=ttk.Frame(self);grid.grid(row=1,column=0,sticky="nsew")
        self.tree=self.make_tree(grid,("col1","col2","col3","col4","col5","col6"),("","","","","",""),height=17)
        self.kind.bind("<<ComboboxSelected>>",self.refresh)
        self.salesman.bind("<<ComboboxSelected>>",self.refresh)
        self.refresh()
    def refresh(self,_e=None):
        self.set_combo(self.salesman,self.db.list_rows("SELECT id,name FROM salesmen ORDER BY name"),lambda r:r["name"])
        kind=self.kind.get();rows=[];cols=[]
        if kind=="Sales invoices":rows=self.db.sales_report();cols=["Invoice","Date","Customer","Salesman","Route","Total"]
        elif kind=="Purchase invoices":rows=self.db.purchase_report();cols=["Invoice","Date","Supplier","Supplier invoice no.","Total"]
        elif kind=="Warehouse stock":rows=self.db.stock_report();cols=["Code","Product","Brand","Packing","Stock (base units)","Packs"]
        elif kind=="Salesman stock":
            sid=self.combo_id(self.salesman);rows=self.db.stock_report(sid) if sid else [];cols=["Code","Product","Brand","Packing","Stock (base units)","Packs"]
        elif kind=="Customer balances":rows=self.db.account_report("customer");cols=["ID","Customer","Route","Balance"]
        elif kind=="Supplier balances":rows=self.db.account_report("supplier");cols=["ID","Supplier","Balance"]
        self.tree.delete(*self.tree.get_children())
        for idx,c in enumerate(self.tree["columns"]):
            self.tree.heading(c,text=cols[idx] if idx<len(cols) else "")
            self.tree.column(c,width=150 if idx<3 else 120,anchor="w")
        for r in rows:
            if kind=="Sales invoices":vals=(r["invoice_no"],r["invoice_date"],r["customer"],r["salesman"],r["route"],money(r["total"]))
            elif kind=="Purchase invoices":vals=(r["invoice_no"],r["invoice_date"],r["supplier"],r["supplier_invoice_no"],money(r["total"]),"")
            elif kind in ("Warehouse stock","Salesman stock"):vals=(r["code"],r["name"],r["brand"],r["packing"],f"{r['units']:g}",f"{r['packs']:g}")
            elif kind=="Customer balances":vals=(r["id"],r["name"],r["route"],money(r["balance"]),"","")
            else:vals=(r["id"],r["name"],money(r["balance"]),"","","")
            self.tree.insert("","end",values=vals)
    def print_selected(self):
        if self.kind.get() not in ("Sales invoices","Purchase invoices"):
            messagebox.showinfo("Print invoice","Select the Sales invoices or Purchase invoices report first.",parent=self);return
        sel=self.tree.selection()
        if not sel:return
        inv=self.tree.item(sel[0],"values")[0]
        self.app.print_invoice("sale" if self.kind.get()=="Sales invoices" else "purchase",inv)


class SecurityPage(BasePage):
    def __init__(self,parent,app):
        super().__init__(parent,app)
        form=ttk.LabelFrame(self,text="Change your password",padding=12);form.pack(anchor="nw",fill="x")
        self.old=tk.StringVar();self.new=tk.StringVar();self.confirm=tk.StringVar()
        for idx,(label,var) in enumerate((("Current password",self.old),("New password (at least 8 characters)",self.new),("Confirm new password",self.confirm))):
            ttk.Label(form,text=label).grid(row=idx,column=0,sticky="w",padx=4,pady=6);ttk.Entry(form,textvariable=var,show="•",width=32).grid(row=idx,column=1,sticky="w",padx=4,pady=6)
        ttk.Button(form,text="Change password",command=self.change).grid(row=3,column=1,sticky="e",pady=8)
        ttk.Label(self,text=f"Signed in as: {app.username}\nYour database is stored locally at:\n{DB_PATH}\nUse File → Back up database regularly. The application does not connect to the internet.",justify="left").pack(anchor="w",pady=18)
    def change(self):
        try:
            if self.new.get()!=self.confirm.get():raise ValueError("New password and confirmation do not match.")
            self.db.change_password(self.app.username,self.old.get(),self.new.get());self.old.set("");self.new.set("");self.confirm.set("");self.info("Password changed.")
        except Exception as exc:self.error(exc)


class LegacyDataPage(BasePage):
    """Read-only browser for preserved tables imported from the original Access MDB."""
    def __init__(self, parent, app):
        super().__init__(parent, app)
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(top, text="Imported source database:").pack(side="left", padx=(0, 6))
        self.archive = ttk.Combobox(top, state="readonly", width=48)
        self.archive.pack(side="left", padx=4)
        self.archive.bind("<<ComboboxSelected>>", self.load_tables)
        ttk.Label(top, text="Table:").pack(side="left", padx=(12, 4))
        self.table = ttk.Combobox(top, state="readonly", width=36)
        self.table.pack(side="left", padx=4)
        self.table.bind("<<ComboboxSelected>>", self.load_rows)
        ttk.Button(top, text="Refresh", command=self.refresh).pack(side="left", padx=4)
        ttk.Button(top, text="Export original MDB…", command=self.export_source_database).pack(side="left", padx=4)

        self.info_var = tk.StringVar(value="Import an Access .mdb file from File → Import old Access database.")
        ttk.Label(self, textvariable=self.info_var, foreground="#526273").pack(anchor="w", pady=(0, 6))
        grid = ttk.Frame(self)
        grid.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(grid, columns=("row_number",), show="headings", height=18)
        self.tree.heading("row_number", text="Row")
        self.tree.column("row_number", width=70, anchor="e")
        y = ttk.Scrollbar(grid, orient="vertical", command=self.tree.yview)
        x = ttk.Scrollbar(grid, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        y.grid(row=0, column=1, sticky="ns")
        x.grid(row=1, column=0, sticky="ew")
        grid.rowconfigure(0, weight=1); grid.columnconfigure(0, weight=1)
        self._archive_map = {}; self._table_map = {}
        self.refresh()

    def refresh(self):
        rows = self.db.list_rows("SELECT id,source_filename,imported_at FROM legacy_archives ORDER BY id DESC")
        self._archive_map = {}
        labels = []
        for row in rows:
            label = f"{row['source_filename']}  |  {row['imported_at']}  |  archive #{row['id']}"
            self._archive_map[label] = int(row["id"])
            labels.append(label)
        self.archive["values"] = labels
        if labels and self.archive.get() not in labels:
            self.archive.set(labels[0])
        elif not labels:
            self.archive.set("")
        self.load_tables()

    def load_tables(self, _event=None):
        archive_id = self._archive_map.get(self.archive.get())
        self._table_map = {}
        if not archive_id:
            self.table["values"] = []
            self.table.set("")
            self._show_rows([], [])
            self.info_var.set("No legacy Access archive has been imported yet.")
            return
        rows = self.db.list_rows(
            "SELECT id,table_name,row_count FROM legacy_tables WHERE archive_id=? ORDER BY table_name",
            (archive_id,),
        )
        labels = []
        for row in rows:
            label = f"{row['table_name']}  ({row['row_count']} rows)"
            self._table_map[label] = int(row["id"])
            labels.append(label)
        self.table["values"] = labels
        if labels:
            self.table.set(labels[0])
            self.load_rows()
        else:
            self.table.set("")
            self._show_rows([], [])

    def load_rows(self, _event=None):
        table_id = self._table_map.get(self.table.get())
        if not table_id:
            self._show_rows([], [])
            return
        meta = self.db.list_rows("SELECT table_name,columns_json,row_count FROM legacy_tables WHERE id=?", (table_id,))
        if not meta:
            return
        columns = json.loads(meta[0]["columns_json"] or "[]")
        rows = self.db.list_rows(
            "SELECT row_number,data_json FROM legacy_rows WHERE table_id=? ORDER BY row_number LIMIT 2000",
            (table_id,),
        )
        parsed = [json.loads(row["data_json"]) for row in rows]
        self._show_rows(columns, [(int(row["row_number"]), values) for row, values in zip(rows, parsed)])
        self.info_var.set(
            f"{meta[0]['table_name']}: {meta[0]['row_count']} stored rows. Showing the first {len(rows)} rows. "
            "Legacy records are preserved read-only; export them from File → Export CSV tables."
        )

    def export_source_database(self):
        archive_id = self._archive_map.get(self.archive.get())
        if not archive_id:
            messagebox.showinfo("Export original MDB", "Select an imported legacy archive first.", parent=self)
            return
        files = self.db.list_rows(
            "SELECT file_name,content FROM legacy_archive_files WHERE archive_id=? ORDER BY id LIMIT 1",
            (archive_id,),
        )
        if not files:
            messagebox.showinfo("Export original MDB", "This legacy package did not contain the original Access file. You can still export its CSV tables.", parent=self)
            return
        original_name = Path(files[0]["file_name"]).name
        target = filedialog.asksaveasfilename(parent=self, title="Save the original Access database copy",
            initialfile=original_name, defaultextension=Path(original_name).suffix or ".mdb",
            filetypes=(("Access database", "*.mdb *.accdb"), ("All files", "*.*")))
        if not target:
            return
        try:
            Path(target).write_bytes(files[0]["content"])
            messagebox.showinfo("Export complete", f"Original database copy saved to:\n{target}", parent=self)
        except Exception as exc:
            messagebox.showerror("Export failed", str(exc), parent=self)

    def _show_rows(self, columns, data_rows):
        self.tree.delete(*self.tree.get_children())
        safe_columns = [str(c) for c in columns]
        if not safe_columns:
            safe_columns = ["row_number", "data"]
        self.tree["columns"] = tuple(f"c{i}" for i in range(len(safe_columns)))
        for index, (col_id, name) in enumerate(zip(self.tree["columns"], safe_columns)):
            self.tree.heading(col_id, text=name)
            self.tree.column(col_id, width=150, minwidth=90, stretch=True, anchor="w")
        for row_number, values in data_rows:
            display = []
            for name in safe_columns:
                value = values.get(name, "") if isinstance(values, dict) else ""
                # Do not reveal password-like legacy fields in the on-screen data browser.
                if any(token in name.casefold() for token in ("password", "passwd", "pwd", "secret")):
                    value = "[hidden]" if value else ""
                display.append("" if value is None else str(value))
            self.tree.insert("", "end", values=display)


class DistributionApp(tk.Tk):
    def __init__(self):
        super().__init__()
        DATA_DIR.mkdir(parents=True,exist_ok=True)
        self.db=Database(DB_PATH)
        self.username=None
        self.withdraw()
        login=LoginDialog(self,self.db);self.wait_window(login)
        if not login.username:
            self.destroy();return
        self.username=login.username
        self.title(f"{APP_NAME} — {self.username}")
        self.geometry("1280x820");self.minsize(980,640)
        self.configure(bg="#edf1f5")
        try:
            icon_file = resource_path("distsystem", "assets", "app_icon.png")
            self._icon_image = tk.PhotoImage(file=str(icon_file))
            self.iconphoto(True, self._icon_image)
        except Exception:
            self._icon_image = None
        self._style()
        self._menu()
        header=ttk.Frame(self,padding=(16,10));header.pack(fill="x")
        ttk.Label(header,text="AWAIS × ZAIN",font=("TkDefaultFont",18,"bold")).pack(side="left")
        ttk.Label(header,text="DISTRIBUTION SYSTEM  •  LOCAL & OFFLINE",foreground="#526273").pack(side="right")
        self.notebook=ttk.Notebook(self);self.notebook.pack(fill="both",expand=True,padx=10,pady=(0,10))
        self.pages=[]
        self._add_tab("Overview",DashboardPage)
        self._add_tab("Companies",CompanyPage)
        self._add_tab("Products",ProductPage)
        for table,label in (("routes","Routes"),("salesmen","Salesmen"),("customers","Customers"),("suppliers","Suppliers")):
            page=MasterPage(self.notebook,self,table);self.notebook.add(page,text=label);self.pages.append(page)
        self._add_tab("Route assignments",AssignmentPage)
        purchase=InvoicePage(self.notebook,self,"purchase");self.notebook.add(purchase,text="Purchase invoice");self.pages.append(purchase)
        stock=StockPage(self.notebook,self);self.notebook.add(stock,text="Stock issue");self.pages.append(stock)
        sale=InvoicePage(self.notebook,self,"sale");self.notebook.add(sale,text="Sales invoice");self.pages.append(sale)
        cash=CashPage(self.notebook,self);self.notebook.add(cash,text="Receipts / payments");self.pages.append(cash)
        reports=ReportsPage(self.notebook,self);self.notebook.add(reports,text="Reports");self.pages.append(reports)
        legacy=LegacyDataPage(self.notebook,self);self.notebook.add(legacy,text="Legacy data");self.pages.append(legacy)
        security=SecurityPage(self.notebook,self);self.notebook.add(security,text="Security / backup");self.pages.append(security)
        self.status=tk.StringVar(value="Ready — data is stored on this computer.")
        ttk.Label(self,textvariable=self.status,relief="sunken",anchor="w",padding=(8,4)).pack(fill="x",side="bottom")
        self.deiconify()
        if self.db.authenticate("admin","admin") and self.username.lower()=="admin":
            messagebox.showwarning("Default password active","You are using the initial admin/admin login. Open Security / backup and change the password now.",parent=self)

    def _style(self):
        style=ttk.Style(self)
        try:style.theme_use("clam")
        except tk.TclError:pass
        style.configure("TNotebook.Tab",padding=(12,8),font=("TkDefaultFont",10,"bold"))
        style.configure("Treeview",rowheight=25)
        style.configure("Treeview.Heading",font=("TkDefaultFont",9,"bold"))
        style.configure("TLabelframe.Label",font=("TkDefaultFont",10,"bold"))

    def _menu(self):
        menu=tk.Menu(self);file_menu=tk.Menu(menu,tearoff=False)
        file_menu.add_command(label="Import old Access database (.mdb)…",command=self.import_old_mdb)
        file_menu.add_command(label="Import preserved legacy archive (.zdsx)…",command=self.import_legacy_bundle)
        file_menu.add_separator()
        file_menu.add_command(label="Import full Distribution System package (.zdsx)…",command=self.import_full_package)
        file_menu.add_command(label="Export full data package (.zdsx)…",command=self.export_package)
        file_menu.add_command(label="Export all tables as CSV (.zip)…",command=self.export_csv)
        file_menu.add_separator()
        file_menu.add_command(label="Back up database…",command=self.backup)
        file_menu.add_command(label="Restore database backup…",command=self.restore)
        file_menu.add_separator();file_menu.add_command(label="Exit",command=self.destroy)
        menu.add_cascade(label="File",menu=file_menu)
        help_menu=tk.Menu(menu,tearoff=False)
        help_menu.add_command(label="About",command=lambda:messagebox.showinfo("About",f"{APP_NAME}\nAwais × Zain collaboration\nOffline desktop application\nDatabase: SQLite\nNo internet connection is required.",parent=self))
        menu.add_cascade(label="Help",menu=help_menu);self.config(menu=menu)

    def _add_tab(self,label,cls):
        page=cls(self.notebook,self);self.notebook.add(page,text=label);self.pages.append(page);return page

    def refresh_combos(self):
        # Reload dependent pick-lists in all pages after master data changes.
        for page in list(self.pages):
            if isinstance(page,(InvoicePage,StockPage,CashPage,AssignmentPage)):
                try:page.refresh()
                except Exception:pass

    def refresh_all(self):
        for page in self.pages:
            if hasattr(page,"refresh"):
                try:page.refresh()
                except Exception:pass

    def backup(self):
        path=filedialog.asksaveasfilename(parent=self,title="Back up local database",defaultextension=".sqlite3",filetypes=(("SQLite database","*.sqlite3"),("All files","*.*")),initialfile=f"distribution-backup-{date.today().isoformat()}.sqlite3")
        if not path:return
        try:self.db.backup_to(path);messagebox.showinfo("Backup complete",f"Database backup saved to:\n{path}",parent=self)
        except Exception as exc:messagebox.showerror("Backup failed",str(exc),parent=self)

    def restore(self):
        path=filedialog.askopenfilename(parent=self,title="Choose a database backup",filetypes=(("SQLite database","*.sqlite3 *.db"),("All files","*.*")))
        if not path:return
        if Path(path).resolve()==DB_PATH.resolve():messagebox.showerror("Restore failed","Choose a separate backup file, not the live database.",parent=self);return
        if not messagebox.askyesno("Confirm restore","Restoring replaces the current database with the selected backup. Make a backup first. Continue?",parent=self):return
        try:
            import sqlite3
            DATA_DIR.mkdir(parents=True,exist_ok=True)
            with sqlite3.connect(path) as src, sqlite3.connect(str(DB_PATH)) as dst:src.backup(dst)
            self._refresh_after_database_replace()
            messagebox.showinfo("Restore complete","Database restored and the screens have been refreshed.",parent=self)
        except Exception as exc:messagebox.showerror("Restore failed",str(exc),parent=self)

    def _refresh_after_database_replace(self):
        self.db = Database(DB_PATH)
        for page in self.pages:
            page.db = self.db
        self.refresh_all()

    def import_old_mdb(self):
        path = filedialog.askopenfilename(parent=self, title="Choose the original Access database",
            filetypes=(("Microsoft Access database", "*.mdb *.accdb"), ("All files", "*.*")))
        if not path:
            return
        if not messagebox.askyesno("Import legacy database",
            "The original Access file will be read only. Every table and record will be copied into a read-only Legacy data archive.\n\n"
            "The original file will not be changed, and these records will not be silently mixed into the new sales ledger. Continue?", parent=self):
            return
        try:
            archive_dir = DATA_DIR / "legacy-archives"
            archive_dir.mkdir(parents=True, exist_ok=True)
            stamp = date.today().strftime("%Y%m%d")
            package = archive_dir / f"{Path(path).stem}-{stamp}.zdsx"
            if package.exists():
                package = archive_dir / f"{Path(path).stem}-{stamp}-{len(list(archive_dir.glob('*.zdsx'))) + 1}.zdsx"
            manifest = create_legacy_mdb_package(path, package)
            result = import_legacy_package(self.db, package)
            self.refresh_all()
            messagebox.showinfo("Legacy import complete",
                f"Imported source: {result['source_filename']}\nTables preserved: {result['tables']}\nRecords preserved: {result['rows']}\n\n"
                f"A portable archive was also saved at:\n{package}\n\nOpen the Legacy data tab to browse it."
                , parent=self)
        except Exception as exc:
            messagebox.showerror("Legacy import failed", str(exc), parent=self)

    def import_legacy_bundle(self):
        path = filedialog.askopenfilename(parent=self, title="Choose a legacy Access export package",
            filetypes=(("Legacy data package", "*.zdsx"), ("All files", "*.*")))
        if not path:
            return
        try:
            result = import_legacy_package(self.db, path)
            self.refresh_all()
            messagebox.showinfo("Legacy import complete",
                f"Source: {result['source_filename']}\nTables preserved: {result['tables']}\nRecords preserved: {result['rows']}\n\n"
                "Open the Legacy data tab to browse the original records.", parent=self)
        except Exception as exc:
            messagebox.showerror("Legacy import failed", str(exc), parent=self)

    def export_package(self):
        path = filedialog.asksaveasfilename(parent=self, title="Export full Distribution System data package",
            defaultextension=".zdsx", filetypes=(("Distribution data package", "*.zdsx"),),
            initialfile=f"awais-zain-data-{date.today().isoformat()}.zdsx")
        if not path:
            return
        try:
            export_data_package(self.db, path)
            messagebox.showinfo("Export complete", f"Full data package saved to:\n{path}\n\nIncludes operational data and imported legacy archives.", parent=self)
        except Exception as exc:
            messagebox.showerror("Export failed", str(exc), parent=self)

    def export_csv(self):
        path = filedialog.asksaveasfilename(parent=self, title="Export tables as CSV files",
            defaultextension=".zip", filetypes=(("CSV bundle", "*.zip"),),
            initialfile=f"awais-zain-csv-{date.today().isoformat()}.zip")
        if not path:
            return
        try:
            counts = export_csv_bundle(self.db, path)
            messagebox.showinfo("CSV export complete", f"Exported {len(counts)} CSV tables to:\n{path}\n\n"
                "The users/password table is intentionally excluded from CSV export. Full database packages retain it.", parent=self)
        except Exception as exc:
            messagebox.showerror("CSV export failed", str(exc), parent=self)

    def import_full_package(self):
        path = filedialog.askopenfilename(parent=self, title="Choose a full Distribution System data package",
            filetypes=(("Distribution data package", "*.zdsx"), ("All files", "*.*")))
        if not path:
            return
        if not messagebox.askyesno("Replace current database",
            "This restores a full data package and REPLACES the current local database, including its users and settings.\n\n"
            "A safety backup will be made first. Continue?", parent=self):
            return
        try:
            safety = DATA_DIR / f"before-import-{date.today().isoformat()}-{len(list(DATA_DIR.glob('before-import-*.sqlite3'))) + 1}.sqlite3"
            self.db.backup_to(safety)
            import_data_package(self.db, path)
            self._refresh_after_database_replace()
            messagebox.showinfo("Import complete", f"The full data package was restored.\nSafety backup: {safety}", parent=self)
        except Exception as exc:
            messagebox.showerror("Import failed", str(exc), parent=self)

    def print_invoice(self,kind,invoice_no):
        try:
            head,items=self.db.invoice_detail(kind,invoice_no)
            title="Sales invoice" if kind=="sale" else "Purchase invoice"
            html_items="".join(f"<tr><td>{html.escape(str(r['code']))}</td><td>{html.escape(r['name'])}</td><td>{r['packs']:g}</td><td>{r['bonus_packs']:g}</td><td>{money(r['rate'])}</td><td>{money(r['discount'])}</td><td>{money(r['line_total'])}</td></tr>" for r in items)
            details=f"<p><b>{'Customer' if kind=='sale' else 'Supplier'}:</b> {html.escape(head['party_name'])}<br><b>Address:</b> {html.escape(head['party_address'] or '')}<br>"
            if kind=="sale":details+=f"<b>Salesman:</b> {html.escape(head['salesman_name'])} &nbsp; <b>Route:</b> {html.escape(head['route_name'])}<br>"
            else:details+=f"<b>Supplier invoice:</b> {html.escape(head['supplier_invoice_no'] or '')}<br>"
            details+=f"<b>Date:</b> {html.escape(head['invoice_date'])}</p>"
            doc=f"""<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)} {html.escape(invoice_no)}</title><style>body{{font:14px Arial,sans-serif;margin:32px;color:#222}}h1{{margin-bottom:4px}}.muted{{color:#687487}}table{{width:100%;border-collapse:collapse;margin-top:24px}}th,td{{border:1px solid #bbb;padding:8px;text-align:left}}th{{background:#eef2f6}}.total{{text-align:right;font-size:18px;font-weight:bold;margin-top:20px}}@media print{{button{{display:none}}}}</style></head><body><h1>{html.escape(APP_NAME)}</h1><div class='muted'>{html.escape(title)} · {html.escape(invoice_no)}</div>{details}<table><thead><tr><th>Code</th><th>Product</th><th>Qty packs</th><th>Bonus</th><th>Rate</th><th>Discount</th><th>Amount</th></tr></thead><tbody>{html_items}</tbody></table><div class='total'>Total: {money(head['total'])}</div><p class='muted'>Generated locally by Distribution System.</p><button onclick='window.print()'>Print</button></body></html>"""
            output=DATA_DIR/"printed";output.mkdir(parents=True,exist_ok=True)
            target=output/f"{invoice_no}.html";target.write_text(doc,encoding="utf-8")
            webbrowser.open(target.resolve().as_uri())
        except Exception as exc:messagebox.showerror("Print preview failed",str(exc),parent=self)


def main():
    app=DistributionApp()
    if app.winfo_exists():app.mainloop()

if __name__=="__main__":main()
