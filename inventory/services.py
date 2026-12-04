"""
Write-side business rules for stock.

`record_movement` is the only code path that changes Product.quantity_on_hand.
Views, the seed command and tests all go through it.
"""
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import MAX_MOVEMENT_QUANTITY, MovementType, Product, StockMovement


class StockError(ValidationError):
    """A stock movement was rejected because it would break an inventory rule.

    Raised with a {field: message} dict so a form can show it next to the field.
    """


@transaction.atomic
def record_movement(
    *, product, movement_type, quantity, user, reference="", remarks=""
) -> StockMovement:
    """
    Apply one stock movement and return the saved StockMovement.

    - STOCK_IN / STOCK_OUT: `quantity` is the number of units received / issued (> 0).
      A stock out may not take the balance below zero.
    - ADJUSTMENT: `quantity` is the physically counted quantity (>= 0); the
      difference from the current balance is what gets recorded.
    - `quantity` may not exceed MAX_MOVEMENT_QUANTITY.

    Concurrency: the product row is re-read with SELECT ... FOR UPDATE inside the
    transaction, so on databases with row locks (PostgreSQL, MySQL) concurrent
    movements on the same product are serialised and each one starts from the
    latest committed balance (no lost updates). SQLite ignores FOR UPDATE; there
    the IMMEDIATE transaction mode (config/settings.py) takes the database write
    lock at the start of the transaction, so movements run one at a time.
    """
    if isinstance(quantity, bool) or not isinstance(quantity, int):
        raise StockError({"quantity": "Quantity must be a whole number."})
    if quantity > MAX_MOVEMENT_QUANTITY:
        raise StockError({"quantity": f"Quantity cannot be more than {MAX_MOVEMENT_QUANTITY:,}."})

    locked = Product.objects.select_for_update().get(pk=product.pk)
    if not locked.is_active:
        raise StockError(
            {"product": f"{locked.name} is inactive. Reactivate it before recording movements."}
        )

    current = locked.quantity_on_hand
    if movement_type == MovementType.STOCK_IN:
        change = _require_positive(quantity)
    elif movement_type == MovementType.STOCK_OUT:
        change = -_require_positive(quantity)
        if quantity > current:
            raise StockError(
                {"quantity": f"Not enough stock: only {current} {locked.unit} of {locked.name} on hand."}
            )
    elif movement_type == MovementType.ADJUSTMENT:
        if quantity < 0:
            raise StockError({"quantity": "Counted quantity cannot be negative."})
        change = quantity - current
        if change == 0:
            raise StockError(
                {"quantity": f"The counted quantity matches the current stock ({current}); nothing to adjust."}
            )
    else:
        raise StockError({"movement_type": f"Unknown movement type: {movement_type!r}."})

    locked.quantity_on_hand = current + change
    locked.save(update_fields=["quantity_on_hand", "updated_at"])
    return StockMovement.objects.create(
        product=locked,
        movement_type=movement_type,
        quantity=change,
        balance_after=locked.quantity_on_hand,
        reference=reference,
        remarks=remarks,
        recorded_by=user,
    )


def _require_positive(quantity: int) -> int:
    if quantity <= 0:
        raise StockError({"quantity": "Quantity must be greater than zero."})
    return quantity
