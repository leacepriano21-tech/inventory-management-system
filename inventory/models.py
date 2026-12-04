from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Category(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Supplier(TimeStampedModel):
    name = models.CharField(max_length=150, unique=True)
    contact_person = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class StockStatus(models.TextChoices):
    IN_STOCK = "in", "In stock"
    LOW = "low", "Low stock"
    OUT = "out", "Out of stock"


class ProductQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def in_stock(self):
        return self.filter(quantity_on_hand__gt=F("reorder_level"))

    def low_stock(self):
        return self.filter(quantity_on_hand__gt=0, quantity_on_hand__lte=F("reorder_level"))

    def out_of_stock(self):
        return self.filter(quantity_on_hand=0)

    def needs_reorder(self):
        """Low or out of stock: at or below the reorder level."""
        return self.filter(quantity_on_hand__lte=F("reorder_level"))

    def with_status(self, status: str):
        if status == StockStatus.IN_STOCK:
            return self.in_stock()
        if status == StockStatus.LOW:
            return self.low_stock()
        if status == StockStatus.OUT:
            return self.out_of_stock()
        raise ValueError(f"Unknown stock status: {status!r}")


sku_validator = RegexValidator(
    r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$",
    "Use uppercase letters and digits, optionally separated by single dashes (e.g. PAP-001).",
)


class Product(TimeStampedModel):
    class Unit(models.TextChoices):
        PIECE = "pcs", "Piece"
        BOX = "box", "Box"
        PACK = "pack", "Pack"
        REAM = "ream", "Ream"
        SET = "set", "Set"
        ROLL = "roll", "Roll"
        BAG = "bag", "Bag"
        KILOGRAM = "kg", "Kilogram"
        METER = "m", "Meter"
        GALLON = "gal", "Gallon"

    sku = models.CharField("SKU", max_length=32, unique=True, validators=[sku_validator])
    name = models.CharField(max_length=150)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    supplier = models.ForeignKey(
        Supplier, on_delete=models.SET_NULL, null=True, blank=True, related_name="products"
    )
    unit = models.CharField(max_length=10, choices=Unit.choices, default=Unit.PIECE)
    unit_cost = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )
    selling_price = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )
    reorder_level = models.PositiveIntegerField(
        default=10, help_text="Stock at or below this level is flagged as low."
    )
    quantity_on_hand = models.IntegerField(
        default=0, help_text="Changes only through stock movements."
    )
    is_active = models.BooleanField("active", default=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ["name", "pk"]  # names are not unique; the pk keeps pagination stable
        indexes = [
            models.Index(fields=["name"]),
            models.Index(fields=["category", "is_active"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity_on_hand__gte=0), name="product_quantity_non_negative"
            ),
            models.CheckConstraint(
                condition=Q(unit_cost__gte=0) & Q(selling_price__gte=0),
                name="product_prices_non_negative",
            ),
        ]

    def __str__(self):
        return f"{self.sku} · {self.name}"

    def get_absolute_url(self):
        return reverse("inventory:product_detail", args=[self.pk])

    @property
    def stock_value(self) -> Decimal:
        return self.quantity_on_hand * self.unit_cost

    @property
    def stock_status(self) -> str:
        if self.quantity_on_hand == 0:
            return StockStatus.OUT
        if self.quantity_on_hand <= self.reorder_level:
            return StockStatus.LOW
        return StockStatus.IN_STOCK


class MovementType(models.TextChoices):
    STOCK_IN = "IN", "Stock in"
    STOCK_OUT = "OUT", "Stock out"
    ADJUSTMENT = "ADJ", "Adjustment"


# The largest quantity one movement may record (units received, issued or counted).
# Keeps totals far from the database's 64-bit integer limit.
MAX_MOVEMENT_QUANTITY = 1_000_000


class StockMovement(models.Model):
    """
    An append-only ledger entry. `quantity` is the signed change applied to stock
    (positive adds, negative removes), so a product's history always sums to its
    quantity on hand. Create these only through inventory.services.record_movement.
    """

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="movements")
    movement_type = models.CharField("type", max_length=3, choices=MovementType.choices)
    quantity = models.IntegerField(help_text="Signed change in stock.")
    balance_after = models.IntegerField(help_text="Quantity on hand after this movement.")
    reference = models.CharField(
        max_length=60, blank=True, help_text="Delivery receipt, invoice or count sheet number."
    )
    remarks = models.CharField(max_length=255, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="stock_movements"
    )
    created_at = models.DateTimeField(default=timezone.now, editable=False, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["product", "-created_at"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(balance_after__gte=0), name="movement_balance_non_negative"
            ),
            models.CheckConstraint(
                condition=(
                    Q(movement_type="IN", quantity__gt=0)
                    | Q(movement_type="OUT", quantity__lt=0)
                    | (Q(movement_type="ADJ") & ~Q(quantity=0))
                ),
                name="movement_quantity_matches_type",
            ),
        ]

    def __str__(self):
        return f"{self.get_movement_type_display()} {self.quantity:+d} · {self.product.sku}"
