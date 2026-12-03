from django.contrib import messages
from django.db.models import ProtectedError
from django.shortcuts import redirect
from django.urls import reverse


class FormPageMixin:
    """Render a create/edit form with the shared templates/generic_form.html page."""

    template_name = "generic_form.html"
    page_title = ""
    submit_label = "Save"
    cancel_url_name = ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            page_title=self.page_title,
            submit_label=self.submit_label,
            cancel_url=reverse(self.cancel_url_name),
        )
        return context


class ProtectedDeleteMixin:
    """Confirm-then-delete that reports a ProtectedError as a message instead of a 500."""

    template_name = "confirm_delete.html"
    protected_message = "{object} is still referenced by other records and cannot be deleted."

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["cancel_url"] = self.get_success_url()
        return context

    def form_valid(self, form):
        label = str(self.object)
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, self.protected_message.format(object=label))
            return redirect(self.get_success_url())
        messages.success(self.request, f"{label} was deleted.")
        return response
