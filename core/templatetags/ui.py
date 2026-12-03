from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def peso(value):
    """Format a number as Philippine pesos: 1234.5 -> "₱1,234.50"."""
    if value in (None, ""):
        value = 0
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return value
    return f"₱{amount:,.2f}"
