"""
Load demo users and sample data for a small hardware and school-supply store.

All companies, people and numbers are fictional. Safe to run more than once:
users, categories, suppliers and products are matched by their natural keys,
and stock history is generated only when the demo products have none yet.
An existing superuser with a demo username is never modified.
"""
import random
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.roles import ADMIN, MANAGER, STAFF, assign_role
from inventory.models import Category, MovementType, Product, StockMovement, Supplier
from inventory.services import record_movement

# Demo-only credentials, documented in the README. Change them before any real use.
DEMO_USERS = [
    # username, password, first name, last name, role
    ("admin", "Admin@12345", "Andrea", "Santos", ADMIN),
    ("manager", "Manager@12345", "Miguel", "Reyes", MANAGER),
    ("staff", "Staff@12345", "Jasmine", "Dela Cruz", STAFF),
]

CATEGORIES = {
    "PAP": ("Paper & Notebooks", "Bond paper, pad paper and notebooks."),
    "WRT": ("Writing Instruments", "Pens, pencils and markers."),
    "SCH": ("School Supplies", "Everyday classroom and art supplies."),
    "TLS": ("Hand Tools", "Basic tools for home and construction work."),
    "ELE": ("Electrical", "Wiring, lighting and electrical fittings."),
    "CON": ("Construction Materials", "Cement, nails, plywood, pipes and paint."),
}

SUPPLIERS = {
    # key: (name, contact person, phone, email, address)
    "paper": ("Mindanao Paper Trading", "Rosalie Ong", "(085) 555-0101",
              "orders@mindanaopaper.example", "Montilla Blvd., Butuan City"),
    "school": ("Agusan School & Office Supply", "Ramon Villanueva", "(085) 555-0102",
               "sales@agusanschool.example", "J.C. Aquino Ave., Butuan City"),
    "tools": ("Caraga Hardware Distributors", "Liza Mercado", "(085) 555-0103",
              "hello@caragahardware.example", "Langihan Rd., Butuan City"),
    "electrical": ("Northpoint Electrical Supply", "Danilo Cruz", "(085) 555-0104",
                   "support@northpoint.example", "Baan Km. 3, Butuan City"),
    "builders": ("RiverBend Builders Depot", "Carmela Tan", "(085) 555-0105",
                 "depot@riverbend.example", "Libertad, Butuan City"),
}


@dataclass(frozen=True)
class ProductSpec:
    sku: str
    name: str
    supplier: str
    unit: str
    unit_cost: str
    selling_price: str
    reorder_level: int
    opening_stock: int
    daily_demand: float  # average units sold per day
    restock_qty: int = 0  # units received when stock falls to the reorder level (0 = no restock)

    @property
    def category(self) -> str:
        return self.sku.split("-")[0]


PRODUCTS = [
    ProductSpec("PAP-001", "Bond Paper A4 70gsm (500 sheets)", "paper", "ream", "210.00", "255.00", 20, 50, 4, 50),
    ProductSpec("PAP-002", "Bond Paper Long 8.5x13 70gsm (500 sheets)", "paper", "ream", "225.00", "270.00", 20, 60, 4),
    ProductSpec("PAP-003", "Spiral Notebook, 80 leaves", "paper", "pcs", "28.00", "40.00", 30, 100, 6, 100),
    ProductSpec("PAP-004", "Composition Notebook, 80 leaves", "paper", "pcs", "18.00", "25.00", 30, 120, 5),
    ProductSpec("PAP-005", "Intermediate Pad Paper, 80 leaves", "paper", "pack", "22.00", "30.00", 25, 90, 5),
    ProductSpec("WRT-001", "Ballpoint Pen, Black (box of 12)", "school", "box", "72.00", "96.00", 10, 30, 2, 20),
    ProductSpec("WRT-002", "Ballpoint Pen, Blue (box of 12)", "school", "box", "72.00", "96.00", 10, 35, 2),
    ProductSpec("WRT-003", "Pencil No. 2 (box of 12)", "school", "box", "60.00", "84.00", 10, 30, 1),
    ProductSpec("WRT-004", "Permanent Marker, Black", "school", "pcs", "22.00", "32.00", 15, 45, 3, 40),
    ProductSpec("WRT-005", "Whiteboard Marker, Blue", "school", "pcs", "28.00", "40.00", 15, 25, 2),
    ProductSpec("SCH-001", "Crayons, 16 colors", "school", "box", "38.00", "55.00", 15, 50, 2),
    ProductSpec("SCH-002", "Glue Stick 21 g", "school", "pcs", "25.00", "38.00", 20, 70, 3),
    ProductSpec("SCH-003", "Student Scissors 6 in", "school", "pcs", "35.00", "55.00", 10, 30, 1),
    ProductSpec("SCH-004", "Plastic Ruler 12 in", "school", "pcs", "10.00", "18.00", 20, 80, 2),
    ProductSpec("SCH-005", "Long Brown Envelope (pack of 10)", "school", "pack", "30.00", "45.00", 15, 40, 2),
    ProductSpec("TLS-001", "Claw Hammer 16 oz", "tools", "pcs", "185.00", "260.00", 5, 20, 0.5),
    ProductSpec("TLS-002", "Screwdriver Set, 6 pieces", "tools", "set", "160.00", "235.00", 5, 15, 0.5),
    ProductSpec("TLS-003", "Measuring Tape 5 m", "tools", "pcs", "95.00", "145.00", 8, 25, 1),
    ProductSpec("TLS-004", "Combination Pliers 8 in", "tools", "pcs", "140.00", "210.00", 5, 12, 0.6),
    ProductSpec("TLS-005", "Hacksaw Frame with Blade", "tools", "pcs", "175.00", "250.00", 4, 10, 0.3),
    ProductSpec("ELE-001", "LED Bulb 9 W Daylight", "electrical", "pcs", "65.00", "99.00", 20, 70, 4, 60),
    ProductSpec("ELE-002", "Electrical Tape, Black", "electrical", "roll", "18.00", "30.00", 20, 80, 3),
    ProductSpec("ELE-003", "THHN Stranded Wire #14", "electrical", "m", "14.00", "20.00", 100, 300, 25, 300),
    ProductSpec("ELE-004", "Extension Cord, 4 Gang, 3 m", "electrical", "pcs", "210.00", "320.00", 5, 18, 0.8),
    ProductSpec("ELE-005", "Duplex Convenience Outlet", "electrical", "pcs", "55.00", "85.00", 10, 35, 1.5),
    ProductSpec("CON-001", "Portland Cement 40 kg", "builders", "bag", "245.00", "285.00", 30, 120, 8, 100),
    ProductSpec("CON-002", "Common Wire Nails 2 in", "builders", "kg", "75.00", "95.00", 20, 100, 5),
    ProductSpec("CON-003", "Ordinary Plywood 1/4 in, 4x8 ft", "builders", "pcs", "380.00", "460.00", 10, 40, 2),
    ProductSpec("CON-004", "PVC Pipe 1/2 in x 3 m", "builders", "pcs", "85.00", "120.00", 15, 50, 2.5),
    ProductSpec("CON-005", "Latex Paint, White, 4 L", "builders", "gal", "520.00", "650.00", 6, 12, 1),
]

HISTORY_DAYS = 14
CYCLE_COUNT_SKUS = {"PAP-003", "SCH-002", "CON-002"}  # small shrinkage found on a stock count


class Command(BaseCommand):
    help = "Create demo users and sample inventory data (idempotent: safe to run more than once)."

    @transaction.atomic
    def handle(self, *args, **options):
        users = self.seed_users()
        categories = self.seed_categories()
        suppliers = self.seed_suppliers()
        products = self.seed_products(categories, suppliers)

        if StockMovement.objects.filter(product__in=list(products.values())).exists():
            self.stdout.write("Stock movements already present; skipping history.")
        else:
            count = self.seed_movements(products, users)
            self.stdout.write(f"Stock movements: {count} created over {HISTORY_DAYS} days.")

        self.stdout.write(self.style.SUCCESS("Demo data is ready. Sign in with the accounts in README.md."))

    def seed_users(self) -> dict:
        User = get_user_model()
        users = {}
        for username, password, first_name, last_name, role in DEMO_USERS:
            user, created = User.objects.get_or_create(username=username)
            if user.is_superuser:
                # A real account (e.g. from createsuperuser) that happens to use a demo
                # name: never reset it to the published password. It only records history.
                users[role] = user
                self.stdout.write(self.style.WARNING(
                    f"User {username!r} is an existing superuser; left unchanged (no demo password set)."
                ))
                continue
            user.first_name, user.last_name = first_name, last_name
            user.email = f"{username}@example.com"
            user.is_active = True
            user.set_password(password)  # (re)set so the documented demo password always works
            user.save()
            assign_role(user, role)
            users[role] = user
            self.stdout.write(f"User {username!r} ({role}) {'created' if created else 'updated'}.")
        return users

    def seed_categories(self) -> dict:
        categories = {}
        for key, (name, description) in CATEGORIES.items():
            categories[key], _ = Category.objects.update_or_create(
                name=name, defaults={"description": description}
            )
        self.stdout.write(f"Categories: {len(categories)}.")
        return categories

    def seed_suppliers(self) -> dict:
        suppliers = {}
        for key, (name, contact, phone, email, address) in SUPPLIERS.items():
            suppliers[key], _ = Supplier.objects.update_or_create(
                name=name,
                defaults={"contact_person": contact, "phone": phone, "email": email, "address": address},
            )
        self.stdout.write(f"Suppliers: {len(suppliers)}.")
        return suppliers

    def seed_products(self, categories, suppliers) -> dict:
        products = {}
        for spec in PRODUCTS:
            products[spec.sku], _ = Product.objects.update_or_create(
                sku=spec.sku,
                defaults={
                    "name": spec.name,
                    "category": categories[spec.category],
                    "supplier": suppliers[spec.supplier],
                    "unit": spec.unit,
                    "unit_cost": Decimal(spec.unit_cost),
                    "selling_price": Decimal(spec.selling_price),
                    "reorder_level": spec.reorder_level,
                    "is_active": True,
                },
            )
        self.stdout.write(f"Products: {len(products)}.")
        return products

    def seed_movements(self, products, users) -> int:
        """Simulate two weeks of deliveries, sales and a stock count, oldest first."""
        rng = random.Random(2026)  # fixed seed: the same history on every machine
        now = timezone.now()
        first_day = timezone.localdate() - timedelta(days=HISTORY_DAYS)

        def at(day, hour):
            return timezone.make_aware(datetime.combine(day, time(hour, rng.randint(0, 59))))

        events = []  # (timestamp, sku, type, quantity, user, reference, remarks)
        balances = {}
        for spec in PRODUCTS:
            events.append((at(first_day, 7), spec.sku, MovementType.STOCK_IN, spec.opening_stock,
                           users[MANAGER], "OPENING", "Opening inventory count"))
            balances[spec.sku] = spec.opening_stock

        receipt_no = sales_no = 0
        for offset in range(1, HISTORY_DAYS + 1):
            day = first_day + timedelta(days=offset)
            for spec in PRODUCTS:
                balance = balances[spec.sku]
                if spec.restock_qty and balance <= spec.reorder_level:
                    receipt_no += 1
                    events.append((at(day, 8), spec.sku, MovementType.STOCK_IN, spec.restock_qty,
                                   users[MANAGER], f"DR-{receipt_no:05d}", "Supplier delivery"))
                    balance += spec.restock_qty

                if spec.daily_demand < 1:
                    sold = 1 if rng.random() < spec.daily_demand else 0
                else:
                    sold = round(spec.daily_demand * rng.uniform(0.5, 1.5))
                sold = min(sold, balance)
                if sold:
                    sales_no += 1
                    events.append((at(day, rng.randint(9, 17)), spec.sku, MovementType.STOCK_OUT, sold,
                                   users[STAFF], f"SI-{sales_no:05d}", "Counter sales"))
                    balance -= sold

                if offset == HISTORY_DAYS // 2 and spec.sku in CYCLE_COUNT_SKUS and balance > 2:
                    balance -= 2
                    events.append((at(day, 18), spec.sku, MovementType.ADJUSTMENT, balance,
                                   users[MANAGER], f"CC-{day:%Y%m%d}", "Cycle count: 2 damaged units written off"))
                balances[spec.sku] = balance

        created = 0
        for timestamp, sku, movement_type, quantity, user, reference, remarks in sorted(events, key=lambda e: e[0]):
            if timestamp > now:  # later today: has not happened yet
                continue
            movement = record_movement(
                product=products[sku], movement_type=movement_type, quantity=quantity,
                user=user, reference=reference, remarks=remarks,
            )
            # Backdate the entry; balances are already correct because events run in time order.
            StockMovement.objects.filter(pk=movement.pk).update(created_at=timestamp)
            created += 1
        return created
