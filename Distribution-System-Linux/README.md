# Distribution System — Local Desktop Edition

**Version:** 1.0.0  
**Data storage:** local SQLite database  
**Network use:** none; the application does not make network requests or require an internet connection at runtime.

This is a new application with a new, empty database. It does not read, import, or modify the previous Access/MDB database.

## Included workflows

The first release implements the principal workflows described in the supplied *Distribution System - Help* manual:

- Company setup, with company codes such as 1000, 2000, 3000.
- Product setup by company, with automatically suggested product codes, brand, packing, unit, purchase rate and sale rate.
- Route setup, salesman setup, and salesman-to-route assignments.
- Customer setup, including address, phone, assigned route and opening balance.
- Supplier setup, including address, phone and opening balance.
- Purchase invoices with invoice date, supplier invoice date/number, products, pack quantity, bonus packs, discount and rate. Saving a purchase adds stock to the warehouse and updates the supplier account.
- Sales invoices for a salesman, assigned route and customer on that route. Invoice lines include quantity, bonus, discount and rate. Saving a sale reduces the selected salesman's stock, updates the customer's account, and can open a printable local invoice.
- Sales and purchase invoice lists, warehouse stock, salesman stock, customer balances and supplier balances.
- Customer receipts and supplier payments (an additional basic account-settlement workflow).
- Local database backup and restore.

## Stock and account rules used in this release

The old help manual explains that **packing** is the number of base pieces in a carton/pack. This application therefore stores stock in base units and asks for quantities in packs/cartons on invoices. For stock movement, `(quantity packs + bonus packs) × product packing` is added or removed. Bonus packs are free of charge but are included in stock movement.

The supplied manual mentions a salesman-stock report but does not describe how stock is allocated to a salesman. This release adds an explicit **Stock issue** step: purchase stock first enters warehouse stock, the operator issues packs to a salesman, and sales invoices consume that salesman's stock. This is a clearly visible workflow assumption and should be checked against the company's actual practice before live use.

Customer balance = opening balance + sales invoices − receipts.  
Supplier payable balance = opening balance + purchase invoices − payments.

Discount is entered as a monetary amount per invoice line. Rates are per pack. Amounts are stored as decimal numbers; no currency symbol is hard-coded.

## First login

- **Username:** `admin`
- **Password:** `admin`

Change this password immediately using **Security / backup**. Passwords are stored as salted PBKDF2 hashes, not plain text. The local SQLite file itself is not encrypted, so protect the computer account and keep backups somewhere secure.

## Start the application

Use the launcher included for your operating system. The application requires Python with its Tk/Tcl GUI component and SQLite support. It uses Python's standard library only; no Python packages need to be installed with pip.

The data file is created automatically on first launch at:

`data/distribution_system.sqlite3`

Run/extract the project from a folder where the current user can write files. Do not install it in a protected system folder unless write permissions have been configured.

## Backup and restore

Use **File → Back up database…** to make a consistent SQLite backup. Use **File → Restore database backup…** to restore one. Restart the application after restoring. Also keep a second copy of important backups on a different physical drive.

## Printing

When saving an invoice, choose to open the printable invoice. It creates a local HTML file under `data/printed/` and opens that file in the computer's default browser. The invoice can be printed with the browser's Print command. No website is contacted.

## Important scope limits

This is the first usable local release based on the four-page help document, not a verified one-for-one clone of every screen in the old program. The manual does not specify the complete rules for returns, expiry/batch tracking, taxes, expenses, barcode scanning, cash closing, salesman settlements, permissions, or all historic reports; those features are not represented as complete here. There is no multi-computer/network mode. Use sample records first and verify totals and stock procedures before entering real operational transactions.

The help manual's images and descriptions cover company/product setup, routes/salesmen/customers/suppliers, purchase invoices, sales invoices, invoice listing and salesman stock. The additional stock-issue and receipts/payments workflows are documented above because they make the new local stock/account model usable.

## Test the source

From this folder:

```bash
python -m unittest discover -v
```

The database tests cover initial login/password change, purchase, stock issue, sale, insufficient-stock protection, account balances, invoice retrieval and database backup.


## Linux setup (Ubuntu, Debian, Kali, Fedora, Arch and similar)

Requirements: Python 3.8 or newer, Tk/Tcl for that Python installation, and SQLite support (normally included with Python). No `pip` packages are required.

Install the system Tk package if it is missing:

```bash
# Ubuntu / Debian / Kali
sudo apt install python3 python3-tk

# Fedora
sudo dnf install python3 python3-tkinter

# Arch Linux
sudo pacman -S python tk
```

Then open a terminal in the extracted folder and run:

```bash
chmod +x Start-Distribution-System-Linux.sh
./Start-Distribution-System-Linux.sh
```

This is a source-based Linux package, not a single AppImage or distro-specific binary. It uses the system Python/Tk libraries, which keeps it portable across common distributions but means the relevant Tk package must be present.
