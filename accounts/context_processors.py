from .roles import CATALOG_MANAGERS, REPORT_VIEWERS, USER_MANAGERS, get_role


def user_role(request):
    """Expose the current role and what it allows, for navigation and buttons.

    Templates use these only to hide links; every view enforces access itself.
    """
    role = get_role(request.user) if hasattr(request, "user") else None
    return {
        "user_role": role,
        "can_manage_catalog": role in CATALOG_MANAGERS,
        "can_view_reports": role in REPORT_VIEWERS,
        "can_manage_users": role in USER_MANAGERS,
    }
