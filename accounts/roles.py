"""
Application roles.

Each role is a Django auth Group created by migration 0001_create_role_groups.
A user holds exactly one role; superusers are always treated as Admin.

Note: the "Staff" role is unrelated to Django's `is_staff` flag, which only
controls access to the /admin/ site.
"""
from django.contrib.auth.models import Group

ADMIN = "Admin"
MANAGER = "Manager"
STAFF = "Staff"

ALL_ROLES = (ADMIN, MANAGER, STAFF)  # highest privilege first
ROLE_CHOICES = [(role, role) for role in ALL_ROLES]

# Who may do what. Views declare one of these as `allowed_roles`.
EVERYONE = ALL_ROLES
CATALOG_MANAGERS = (ADMIN, MANAGER)  # products, categories, suppliers
REPORT_VIEWERS = (ADMIN, MANAGER)  # reports and CSV exports
USER_MANAGERS = (ADMIN,)  # user management


def assigned_role(user) -> str | None:
    """The role an account is assigned, whether or not it is currently active."""
    if user.is_superuser:
        return ADMIN
    if not hasattr(user, "_role_cache"):  # one query per user object, not per check
        group_names = {group.name for group in user.groups.all()}
        user._role_cache = next((role for role in ALL_ROLES if role in group_names), None)
    return user._role_cache


def get_role(user) -> str | None:
    """The role used for access checks: None for anonymous, inactive or unassigned users."""
    if not user.is_authenticated or not user.is_active:
        return None
    return assigned_role(user)


def has_role(user, *roles: str) -> bool:
    role = get_role(user)
    return role is not None and role in roles


def assign_role(user, role: str) -> None:
    """Make `role` the user's only role group."""
    if role not in ALL_ROLES:
        raise ValueError(f"Unknown role: {role!r}")
    user.groups.remove(*Group.objects.filter(name__in=ALL_ROLES))
    user.groups.add(Group.objects.get(name=role))
    if hasattr(user, "_role_cache"):
        del user._role_cache
