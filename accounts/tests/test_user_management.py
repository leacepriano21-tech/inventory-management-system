from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.roles import ADMIN, MANAGER, STAFF, get_role
from core.testing import make_user

User = get_user_model()


class UserManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("boss", role=ADMIN)
        cls.clerk = make_user("clerk", role=STAFF)

    def setUp(self):
        self.client.force_login(self.admin)

    def set_active(self, user, active):
        return self.client.post(
            reverse("accounts:user_set_active", args=[user.pk]),
            {"active": "true" if active else "false"},
            follow=True,
        )

    def test_admin_creates_user_with_role(self):
        response = self.client.post(
            reverse("accounts:user_create"),
            {
                "username": "newhire",
                "first_name": "Nina",
                "last_name": "Garcia",
                "email": "nina@example.com",
                "role": MANAGER,
                "password1": "Brand-New-Pass-2026",
                "password2": "Brand-New-Pass-2026",
            },
        )

        self.assertRedirects(response, reverse("accounts:user_list"))
        user = User.objects.get(username="newhire")
        self.assertEqual(get_role(user), MANAGER)
        self.assertTrue(user.check_password("Brand-New-Pass-2026"))

    def test_weak_password_is_rejected(self):
        response = self.client.post(
            reverse("accounts:user_create"),
            {"username": "weak", "role": STAFF, "password1": "123", "password2": "123"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="weak").exists())

    def test_admin_changes_another_users_role(self):
        self.client.post(
            reverse("accounts:user_update", args=[self.clerk.pk]),
            {"first_name": "Cleo", "last_name": "Ramos", "email": "", "role": MANAGER},
        )
        self.clerk.refresh_from_db()
        self.assertEqual(get_role(self.clerk), MANAGER)
        self.assertEqual(self.clerk.groups.count(), 1)

    def test_admin_cannot_change_own_role(self):
        response = self.client.post(
            reverse("accounts:user_update", args=[self.admin.pk]),
            {"first_name": "", "last_name": "", "email": "", "role": STAFF},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("role", response.context["form"].errors)
        self.assertEqual(get_role(User.objects.get(pk=self.admin.pk)), ADMIN)

    def test_admin_deactivates_and_reactivates_user(self):
        self.set_active(self.clerk, False)
        self.clerk.refresh_from_db()
        self.assertFalse(self.clerk.is_active)

        self.set_active(self.clerk, True)
        self.clerk.refresh_from_db()
        self.assertTrue(self.clerk.is_active)

    def test_admin_cannot_deactivate_self(self):
        response = self.set_active(self.admin, False)

        self.assertRedirects(response, reverse("accounts:user_list"))
        self.assertContains(response, "You cannot deactivate your own account.")
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_deactivated_user_is_signed_out_on_next_request(self):
        self.client.force_login(self.clerk)
        self.clerk.is_active = False
        self.clerk.save()

        response = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(response.status_code, 302)

    def test_admin_sets_new_password(self):
        response = self.client.post(
            reverse("accounts:user_set_password", args=[self.clerk.pk]),
            {"new_password1": "Reset-By-Admin-99", "new_password2": "Reset-By-Admin-99"},
        )
        self.assertRedirects(response, reverse("accounts:user_list"))
        self.clerk.refresh_from_db()
        self.assertTrue(self.clerk.check_password("Reset-By-Admin-99"))

    def test_user_list_shows_roles(self):
        response = self.client.get(reverse("accounts:user_list"))
        self.assertContains(response, "clerk")
        self.assertContains(response, ">Staff<")


class UserManagementForbiddenTests(TestCase):
    """Managers and staff cannot reach user management, even with hand-made requests."""

    @classmethod
    def setUpTestData(cls):
        cls.target = make_user("target", role=STAFF)

    def test_manager_and_staff_are_forbidden(self):
        for role in (MANAGER, STAFF):
            with self.subTest(role=role):
                self.client.force_login(make_user(f"user-{role}", role=role))
                requests = [
                    self.client.get(reverse("accounts:user_list")),
                    self.client.post(reverse("accounts:user_create"), {"username": "x", "role": ADMIN}),
                    self.client.post(reverse("accounts:user_update", args=[self.target.pk]), {"role": ADMIN}),
                    self.client.post(reverse("accounts:user_set_active", args=[self.target.pk]), {"active": "false"}),
                    self.client.post(
                        reverse("accounts:user_set_password", args=[self.target.pk]),
                        {"new_password1": "Hijack-Pass-123", "new_password2": "Hijack-Pass-123"},
                    ),
                ]
                self.assertEqual([r.status_code for r in requests], [403] * len(requests))

        self.target.refresh_from_db()
        self.assertTrue(self.target.is_active)
        self.assertEqual(get_role(self.target), STAFF)
        self.assertFalse(self.target.check_password("Hijack-Pass-123"))
        self.assertFalse(User.objects.filter(username="x").exists())
