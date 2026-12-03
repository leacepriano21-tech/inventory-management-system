from django import template

from accounts.roles import assigned_role

register = template.Library()


@register.filter
def role_name(user):
    """{{ account|role_name }} -> "Manager", or "" when the account has no role."""
    return assigned_role(user) or ""
