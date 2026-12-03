from django.core.exceptions import ValidationError


def set_user_active(user, *, active: bool, acting_user) -> None:
    """Activate or deactivate an account. Admins cannot deactivate themselves."""
    if not active and user.pk == acting_user.pk:
        raise ValidationError("You cannot deactivate your own account.", code="self_deactivation")
    user.is_active = active
    user.save(update_fields=["is_active"])
