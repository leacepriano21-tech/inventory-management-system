# Inventory Management System

[![CI](https://github.com/leacepriano21-tech/inventory-management-system/actions/workflows/ci.yml/badge.svg)](https://github.com/leacepriano21-tech/inventory-management-system/actions/workflows/ci.yml)

A role-based web application for tracking products, suppliers and stock levels, built with Python and Django.

## About

This project manages the day-to-day inventory of a small retail store: a product catalogue, suppliers, every unit that comes in or goes out, and the reports a manager needs to decide what to reorder. It has a complete login flow, three user roles enforced on the server, a dashboard with a stock-movement chart, and CSV exports. The sample data models a small hardware and school-supply store in the Philippines (amounts in Philippine pesos); all companies, people and figures in it are fictional.

This repository is a clean 2026 rebuild of an earlier project of mine.

## Features

- **Authentication**: sign in and sign out, redirect back to the page you asked for (`?next=`), password change for every user. Deactivated accounts cannot sign in, and an open session ends on the next request.
- **Three roles**: Admin, Manager and Staff, stored as Django groups. Every view checks the role on the server; hidden links are only a convenience. Anonymous visitors are sent to the login page and signed-in users without access get a custom 403 page.
- **Dashboard** (role-aware): active products, units in stock, stock value at cost, low-stock count, a low-stock table, recent movements and a Chart.js bar chart of units in and out over the last 7 days.
- **Products**: search by name or SKU, filter by category and stock status (in stock, low, out), pagination, create, edit and delete. Quantity on hand is read-only in the form; it changes only through stock movements.
- **Categories and suppliers**: full CRUD. Records still in use are protected from deletion with a clear message.
- **Stock movements**: Stock In, Stock Out and Adjustment (enter the counted quantity; the difference is recorded). The user and time are captured automatically. Overselling and quantities above 1,000,000 units per movement are rejected with a form error. History page with filters for product, type and date range.
- **Reports** (Admin and Manager): inventory valuation by category, low-stock report and movements for a date range (paginated on screen), each exportable to CSV. The CSV files are UTF-8 with a byte order mark, so Excel shows names such as "Piña" correctly, and text that a spreadsheet would run as a formula (starting with `=`, `+`, `-`, `@`, tab or carriage return) is prefixed with an apostrophe. An invalid date range shows an error instead of another range.
- **User management** (Admin): list users with role and status, create users with a role, change roles, activate or deactivate accounts and set new passwords. Admins cannot deactivate themselves or change their own role, only superusers can edit, reset or deactivate a superuser account, and the last active Admin cannot be demoted or deactivated (even by two Admins acting at the same moment).
- **Demo data**: `python manage.py seed_demo` creates the demo users, 6 categories, 5 suppliers, 30 products and about two weeks of stock history. It is safe to run more than once, and it never changes an existing superuser that uses a demo username.

## Roles and permissions

| Capability | Admin | Manager | Staff |
|---|:---:|:---:|:---:|
| Dashboard | Yes | Yes | Yes (without stock value) |
| View products and stock levels | Yes | Yes | Yes (without unit cost) |
| Record stock in, stock out and adjustments | Yes | Yes | Yes |
| View stock movement history | Yes | Yes | Yes |
| Create, edit and delete products | Yes | Yes | No |
| Manage categories and suppliers | Yes | Yes | No |
| Reports and CSV export | Yes | Yes | No |
| User management | Yes | No | No |
| Change own password | Yes | Yes | Yes |

Superusers are treated as Admins, and only another superuser can change their account in the app. The Django admin site at `/admin/` is kept for superuser maintenance only; the application itself does not depend on it.

## Tech stack

- **Python** 3.10 or newer (developed and tested with Python 3.13)
- **Django** 5.2 (LTS): class-based views, forms, ORM, auth and groups, messages, the built-in test runner
- **SQLite**, Django's default database
- **WhiteNoise** 6 to serve static files in production
- **Bootstrap** 5.3 and Bootstrap Icons, plus a small custom stylesheet
- **Chart.js** 4 for the dashboard chart, fed through Django's `json_script` filter

Front-end libraries load from the jsDelivr CDN at pinned versions, so there is no Node.js build step. The only Python dependencies are Django and WhiteNoise, pinned in `requirements.txt`.

## Getting started

You need Python 3.10+ installed. Clone the repository and open a terminal in the project folder:

```bash
git clone https://github.com/leacepriano21-tech/inventory-management-system.git
cd inventory-management-system
```

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:DJANGO_DEBUG = "True"
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

If PowerShell refuses to run `Activate.ps1`, skip activation and call the virtual environment's Python directly, for example `.\.venv\Scripts\python manage.py runserver`.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export DJANGO_DEBUG=True
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Then open **http://127.0.0.1:8000** and sign in with one of the demo accounts below.

`DJANGO_DEBUG=True` switches on development mode for the current terminal only; set it again when you open a new one. Without it the project runs in production mode and stops with "Set DJANGO_SECRET_KEY, or set DJANGO_DEBUG=True for local development."

### Configuration

Settings are read from environment variables, and [`.env.example`](.env.example) documents each one. The defaults are safe for production; only `DJANGO_DEBUG=True` relaxes them for local development.

| Variable | Purpose | Default |
|---|---|---|
| `DJANGO_DEBUG` | Debug mode, for local development only | `False` |
| `DJANGO_SECRET_KEY` | Cryptographic signing key | Required unless `DJANGO_DEBUG` is `True` (then an insecure placeholder) |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names | `127.0.0.1,localhost` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated origins allowed to submit forms, e.g. `https://inventory.example.com` | None |
| `DJANGO_SECURE_PROXY_SSL_HEADER` | `True` behind a proxy that terminates TLS and sets `X-Forwarded-Proto` | `False` |
| `DJANGO_SECURE_SSL_REDIRECT` | Redirect HTTP to HTTPS | `True` unless debugging |
| `DJANGO_SECURE_COOKIES` | Send session and CSRF cookies over HTTPS only | `True` unless debugging |
| `DJANGO_SECURE_HSTS_SECONDS` | HSTS max-age | `31536000` (one year) unless debugging |
| `DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS` | Apply HSTS to subdomains | `True` |
| `DJANGO_SECURE_HSTS_PRELOAD` | Ask to join the browsers' HSTS preload list | `False` |
| `DJANGO_LOG_LEVEL` | Console log level | `INFO` |

### Running in production

1. Set `DJANGO_SECRET_KEY` (at least 50 random characters) and `DJANGO_ALLOWED_HOSTS`. Behind a reverse proxy or platform load balancer that terminates TLS, also set `DJANGO_SECURE_PROXY_SSL_HEADER=True`, and add `DJANGO_CSRF_TRUSTED_ORIGINS` if the public address differs from the host Django sees.
2. Run `python manage.py migrate` and `python manage.py collectstatic --noinput`. WhiteNoise then serves the static files with compression and long cache lifetimes.
3. Run `python manage.py check --deploy`. With the defaults it reports a single warning, `security.W021`, because HSTS preloading is opt-in: it is hard to undo, so set `DJANGO_SECURE_HSTS_PRELOAD=True` only when the domain should be on the preload list.
4. Serve `config.wsgi:application` with a WSGI server such as Gunicorn or Waitress. Logs, including the traceback of every server error, go to the console.

SQLite suits a single server with a handful of simultaneous users; for more, point `DATABASES` at PostgreSQL.

## Demo accounts

Created by `python manage.py seed_demo`. **These credentials are for local demos only. Change or remove them before any real use.** Running the command again resets them to these values, except that an existing superuser with one of these usernames (for example an `admin` made with `createsuperuser`) is left unchanged.

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `Admin@12345` |
| Manager | `manager` | `Manager@12345` |
| Staff | `staff` | `Staff@12345` |

To use the Django admin site, create a superuser with `python manage.py createsuperuser`.

## Running the tests

With `DJANGO_DEBUG=True` set as in [Getting started](#getting-started):

```bash
python manage.py test
```

GitHub Actions runs `manage.py check`, a missing-migrations check and the full test suite with `DJANGO_DEBUG=True` on Python 3.10, 3.12, 3.13 and 3.14 for every push to `main` and every pull request ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

The suite uses Django's test runner and an in-memory test database. It covers:

- **Stock rules**: stock in, stock out and adjustments; negative stock, zero or negative quantities and quantities above 1,000,000 are rejected; the product is re-read with `select_for_update()`, and on SQLite every movement starts with `BEGIN IMMEDIATE`; a stale product object cannot oversell; a failure rolls the whole movement back; the database constraint rejects a negative balance.
- **Authentication**: sign-in, safe `?next=` redirects, inactive accounts, sign-out only by POST (a GET is refused), password change.
- **Role access matrix**: Admin, Manager and Staff against every key URL (200 or 403), anonymous users redirected to login, direct POSTs from Staff refused.
- **User management**: creating users with a role, changing roles, an Admin cannot deactivate themselves or change their own role, only superusers can change superusers (including their role), two Admins demoting or deactivating each other keep one active Admin, deactivated users are signed out, Managers and Staff are refused.
- **Reports**: CSV content type, byte order mark, formula escaping, header rows and values, date-range filtering and defaults, invalid ranges, pagination.
- **Forms and views**: product validation (unique SKU, prices, read-only quantity), search, filters, pagination with a stable order, form errors on overselling and oversized quantities, dashboard figures, unit cost and stock value hidden from Staff.
- **Demo data**: `seed_demo` is idempotent, every seeded balance matches its movement ledger, and an existing superuser is never changed.

## Project structure

```text
inventory-management-system/
├── config/                  # Project settings and root URLconf
├── core/                    # Shared helpers: Bootstrap form mixin, generic view mixins, ₱ filter, test builders
├── accounts/                # Authentication, roles and user management
│   ├── migrations/          # 0001 creates the Admin, Manager and Staff groups
│   ├── roles.py             # Role names, who-can-do-what, role lookup
│   ├── permissions.py       # RoleRequiredMixin (server-side access control)
│   ├── services.py          # Account rules (no self-deactivation, superuser protection, one active Admin)
│   ├── forms.py, views.py, urls.py
│   └── tests/
├── inventory/               # Catalogue, stock, dashboard and reports
│   ├── models.py            # Category, Supplier, Product, StockMovement
│   ├── services.py          # record_movement(): the only way stock changes
│   ├── selectors.py         # Read queries for lists, dashboard and reports
│   ├── forms.py
│   ├── views/               # dashboard, catalog, movements, reports
│   ├── management/commands/seed_demo.py
│   └── tests/
├── templates/               # Layout, auth pages, 403 page and app templates
├── static/                  # app.css and dashboard.js
├── manage.py
├── requirements.txt
└── .env.example
```

## Data model

```mermaid
erDiagram
    Category ||--o{ Product : groups
    Supplier |o--o{ Product : supplies
    Product ||--o{ StockMovement : "has history"
    User ||--o{ StockMovement : records
```

| Model | Key fields | Rules |
|---|---|---|
| `Category` | name, description | Unique name. Cannot be deleted while it has products. |
| `Supplier` | name, contact person, phone, email, address | Unique name. Deleting one leaves its products without a supplier. |
| `Product` | SKU, name, category, supplier, unit, unit cost, selling price, reorder level, quantity on hand, active flag, timestamps | Unique uppercase SKU; `CHECK` constraints keep quantity and prices non-negative; indexed by name and by category plus active flag. |
| `StockMovement` | product, type (IN, OUT, ADJ), signed quantity, balance after, reference, remarks, recorded by, created at | Append-only ledger. `CHECK` constraints keep the balance non-negative and the sign consistent with the type. Indexed by product and date. |

Roles are standard Django `auth.Group` records; each user belongs to exactly one.

## How stock integrity is enforced

Quantity on hand changes in exactly one place, `inventory.services.record_movement()`, which runs inside `transaction.atomic()` and re-reads the product with `select_for_update()`. It validates the business rules (positive quantities of at most 1,000,000 units, no overselling, adjustments that actually change something) and writes the new balance together with a ledger entry, so a product's movement history always adds up to its current stock. Database `CHECK` constraints back this up, and the product form and Django admin treat the quantity as read-only.

Concurrent movements always start from the latest balance. On PostgreSQL or MySQL, `select_for_update()` locks the product row. SQLite has no row locks and ignores it, so the SQLite connection uses `"transaction_mode": "IMMEDIATE"`: each movement takes the database write lock as its transaction begins, and a concurrent movement waits for it (up to SQLite's 5-second busy timeout) instead of failing with "database is locked" partway through.

## License

Released under the [MIT License](LICENSE).

## Author

**Lea Fee A. Cepriano — Software Developer**

LinkedIn: [linkedin.com/in/leafeecepriano](https://www.linkedin.com/in/leafeecepriano/)
