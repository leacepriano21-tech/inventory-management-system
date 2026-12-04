from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db.models import Sum
from django.test import TestCase

from accounts.roles import get_role
from inventory.models import Category, Product, StockMovement, Supplier


class SeedDemoCommandTests(TestCase):
    def seed(self):
        call_command("seed_demo", stdout=StringIO())

    def counts(self):
        return {
            "users": get_user_model().objects.count(),
            "categories": Category.objects.count(),
            "suppliers": Supplier.objects.count(),
            "products": Product.objects.count(),
            "movements": StockMovement.objects.count(),
        }

    def test_seed_creates_demo_users_and_data(self):
        self.seed()

        User = get_user_model()
        self.assertEqual(
            {user.username: get_role(user) for user in User.objects.all()},
            {"admin": "Admin", "manager": "Manager", "staff": "Staff"},
        )
        self.assertTrue(User.objects.get(username="staff").check_password("Staff@12345"))
        self.assertEqual(Category.objects.count(), 6)
        self.assertEqual(Supplier.objects.count(), 5)
        self.assertEqual(Product.objects.count(), 30)
        self.assertGreater(StockMovement.objects.count(), 100)
        self.assertTrue(Product.objects.needs_reorder().exists())

    def test_seeded_balances_match_the_movement_ledger(self):
        self.seed()
        for product in Product.objects.annotate(ledger=Sum("movements__quantity")):
            with self.subTest(sku=product.sku):
                self.assertEqual(product.quantity_on_hand, product.ledger)

    def test_existing_superuser_with_a_demo_username_is_left_alone(self):
        User = get_user_model()
        root = User.objects.create_superuser("admin", "root@company.example", "Real-Root-Pass-2026")

        self.seed()

        root.refresh_from_db()
        self.assertTrue(root.check_password("Real-Root-Pass-2026"))
        self.assertEqual((root.email, root.first_name), ("root@company.example", ""))
        self.assertTrue(root.is_superuser)
        self.assertFalse(root.groups.exists())
        self.assertTrue(User.objects.get(username="manager").check_password("Manager@12345"))
        self.assertTrue(StockMovement.objects.exists())

    def test_running_twice_is_safe(self):
        self.seed()
        first = self.counts()
        self.seed()
        self.assertEqual(self.counts(), first)
