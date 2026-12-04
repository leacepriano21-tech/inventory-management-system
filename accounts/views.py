from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.functional import cached_property
from django.views import View
from django.views.generic import CreateView, FormView, ListView, UpdateView

from core.views import FormPageMixin

from .forms import PasswordChangeForm, SetPasswordForm, UserCreateForm, UserUpdateForm
from .permissions import RoleRequiredMixin
from .roles import USER_MANAGERS
from .services import can_manage_account, set_user_active

User = get_user_model()


def get_managed_account(request, pk):
    """The account to edit, reset or (de)activate; 403 if it is a superuser and the requester is not."""
    account = get_object_or_404(User, pk=pk)
    if not can_manage_account(request.user, account):
        raise PermissionDenied("Only a superuser can change a superuser account.")
    return account


class PasswordChangeView(SuccessMessageMixin, FormPageMixin, auth_views.PasswordChangeView):
    """Any signed-in user can change their own password."""

    form_class = PasswordChangeForm
    success_url = reverse_lazy("inventory:dashboard")
    success_message = "Your password was changed."
    page_title = "Change password"
    submit_label = "Change password"
    cancel_url_name = "inventory:dashboard"


class UserListView(RoleRequiredMixin, ListView):
    allowed_roles = USER_MANAGERS
    template_name = "accounts/user_list.html"
    context_object_name = "accounts"
    paginate_by = 20
    queryset = User.objects.prefetch_related("groups").order_by("username")


class UserCreateView(RoleRequiredMixin, SuccessMessageMixin, FormPageMixin, CreateView):
    allowed_roles = USER_MANAGERS
    form_class = UserCreateForm
    context_object_name = "account"  # never shadow the signed-in `user` in templates
    success_url = reverse_lazy("accounts:user_list")
    success_message = "User %(username)s was created."
    page_title = "New user"
    submit_label = "Create user"
    cancel_url_name = "accounts:user_list"


class UserUpdateView(RoleRequiredMixin, SuccessMessageMixin, FormPageMixin, UpdateView):
    allowed_roles = USER_MANAGERS
    model = User
    form_class = UserUpdateForm
    context_object_name = "account"  # never shadow the signed-in `user` in templates
    success_url = reverse_lazy("accounts:user_list")
    page_title = "Edit user"
    cancel_url_name = "accounts:user_list"

    def get_object(self, queryset=None):
        return get_managed_account(self.request, self.kwargs["pk"])

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "acting_user": self.request.user}

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ValidationError as exc:  # the role change would leave no active Admin
            form.add_error("role", exc)
            return self.form_invalid(form)

    def get_success_message(self, cleaned_data):
        return f"User {self.object.username} was updated."


class UserSetPasswordView(RoleRequiredMixin, FormPageMixin, FormView):
    allowed_roles = USER_MANAGERS
    form_class = SetPasswordForm
    page_title = "Set new password"
    submit_label = "Set password"
    cancel_url_name = "accounts:user_list"

    @cached_property
    def account(self):
        return get_managed_account(self.request, self.kwargs["pk"])

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "user": self.account}

    def get_context_data(self, **kwargs):
        return super().get_context_data(object=self.account, **kwargs)

    def form_valid(self, form):
        form.save()
        if self.account.pk == self.request.user.pk:
            update_session_auth_hash(self.request, self.account)  # stay signed in
        messages.success(self.request, f"Password for {self.account.username} was updated.")
        return redirect("accounts:user_list")


class UserToggleActiveView(RoleRequiredMixin, View):
    """POST-only: activate or deactivate an account."""

    allowed_roles = USER_MANAGERS
    http_method_names = ["post"]

    def post(self, request, pk):
        account = get_managed_account(request, pk)
        activate = request.POST.get("active") == "true"
        try:
            set_user_active(account, active=activate, acting_user=request.user)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            state = "activated" if activate else "deactivated"
            messages.success(request, f"User {account.username} was {state}.")
        return redirect("accounts:user_list")
