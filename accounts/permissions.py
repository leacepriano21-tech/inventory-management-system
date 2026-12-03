from django.contrib.auth.mixins import AccessMixin

from .roles import has_role


class RoleRequiredMixin(AccessMixin):
    """
    Allow a view only for users holding one of `allowed_roles`.

    Anonymous users are redirected to the login page (with ?next=); signed-in
    users without a matching role get HTTP 403, rendered by templates/403.html.
    An empty `allowed_roles` denies everyone, so a view is closed by default.
    """

    allowed_roles: tuple[str, ...] = ()

    def dispatch(self, request, *args, **kwargs):
        if not has_role(request.user, *self.allowed_roles):
            # AccessMixin redirects anonymous users and raises PermissionDenied otherwise.
            return self.handle_no_permission()
        return super().dispatch(request, *args, **kwargs)
