from django import forms
from django.contrib.auth import forms as auth_forms
from django.contrib.auth import get_user_model
from django.db import transaction

from core.forms import BootstrapFormMixin

from .roles import ROLE_CHOICES, assign_role, assigned_role
from .services import set_user_role

User = get_user_model()


class LoginForm(BootstrapFormMixin, auth_forms.AuthenticationForm):
    pass


class PasswordChangeForm(BootstrapFormMixin, auth_forms.PasswordChangeForm):
    pass


class SetPasswordForm(BootstrapFormMixin, auth_forms.SetPasswordForm):
    """Used by an Admin to set a new password for another user."""


class UserCreateForm(BootstrapFormMixin, auth_forms.UserCreationForm):
    role = forms.ChoiceField(choices=ROLE_CHOICES)

    field_order = ["username", "first_name", "last_name", "email", "role", "password1", "password2"]

    class Meta(auth_forms.UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email")

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            assign_role(user, self.cleaned_data["role"])
        return user


class UserUpdateForm(BootstrapFormMixin, forms.ModelForm):
    role = forms.ChoiceField(choices=ROLE_CHOICES)

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")

    def __init__(self, *args, acting_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.acting_user = acting_user
        role = self.fields["role"]
        role.initial = assigned_role(self.instance)
        if self.instance.is_superuser:
            role.disabled = True  # submitted values are ignored
            role.help_text = "Superusers always have the Admin role."

    def clean_role(self):
        role = self.cleaned_data["role"]
        editing_self = self.acting_user is not None and self.acting_user.pk == self.instance.pk
        if editing_self and role != assigned_role(self.instance):
            raise forms.ValidationError("You cannot change your own role.")
        return role

    @transaction.atomic
    def save(self, commit=True):
        """Save the account and its role. Raises ValidationError if that would leave no active Admin."""
        user = super().save(commit=commit)
        if commit and not self.fields["role"].disabled:
            set_user_role(user, self.cleaned_data["role"])
        return user
