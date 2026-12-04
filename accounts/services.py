from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from .roles import ADMIN, assign_role


def can_manage_account(acting_user, account) -> bool:
    """Only superusers may edit, reset or deactivate a superuser account."""
    return acting_user.is_superuser or not account.is_superuser


@transaction.atomic
def set_user_active(user, *, active: bool, acting_user) -> None:
    """Activate or deactivate an account. Admins cannot deactivate themselves or the last active Admin."""
    if not active and user.pk == acting_user.pk:
        raise ValidationError("You cannot deactivate your own account.", code="self_deactivation")
    if not active:
        _keep_an_active_admin(user)
    user.is_active = active
    user.save(update_fields=["is_active"])


@transaction.atomic
def set_user_role(user, role: str) -> None:
    """Give the user `role`. The last active Admin cannot be moved to another role."""
    if role != ADMIN:
        _keep_an_active_admin(user)
    assign_role(user, role)


def _keep_an_active_admin(user) -> None:
    """Refuse to take `user` out of the active Admins when nobody else would be left.

    Admins cannot demote or deactivate themselves, but two Admins could demote each
    other at the same moment. Locking the Admin group row serialises those changes,
    so the second one sees the first and is refused. (On SQLite the IMMEDIATE
    transaction mode already runs write transactions one at a time.)
    Active superusers count as Admins.
    """
    Group.objects.select_for_update().get(name=ADMIN)
    active_admins = get_user_model().objects.filter(Q(is_superuser=True) | Q(groups__name=ADMIN), is_active=True)
    if active_admins.filter(pk=user.pk).exists() and not active_admins.exclude(pk=user.pk).exists():
        raise ValidationError("At least one active Admin is required.", code="last_admin")
