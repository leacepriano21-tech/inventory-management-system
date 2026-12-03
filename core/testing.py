"""Small builders shared by the test suites of every app."""
from decimal import Decimal

from django.contrib.auth import get_user_model

from accounts.roles import assign_role
from inventory.models import Category, Product


def make_user(username, role=None, password=None, **extra):
    """Create a user, optionally with a role. Without a password the account can only be force-logged-in."""
    user = get_user_model().objects.create_user(username=username, password=password, **extra)
    if role:
        assign_role(user, role)
    return user


def make_product(sku="TST-001", name="Test Product", quantity=0, **extra):
    """Create a product. `quantity` is written directly, which only test setup should ever do."""
    category = extra.pop("category", None) or Category.objects.get_or_create(name="Test Category")[0]
    defaults = {
        "unit_cost": Decimal("10.00"),
        "selling_price": Decimal("15.00"),
        "reorder_level": 5,
    }
    defaults.update(extra)
    return Product.objects.create(
        sku=sku, name=name, category=category, quantity_on_hand=quantity, **defaults
    )
