from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.roles import ADMIN, MANAGER, STAFF, assigned_role, get_role
from accounts.services import set_user_active, set_user_role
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


class SuperuserProtectionTests(TestCase):
    """Only superusers may edit, reset or deactivate a superuser account."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("boss", role=ADMIN)
        cls.root = make_user("root", password="Root-Pass-2026", is_superuser=True, is_staff=True)

    def test_app_admin_cannot_change_a_superuser(self):
        self.client.force_login(self.admin)
        update_url = reverse("accounts:user_update", args=[self.root.pk])
        password_url = reverse("accounts:user_set_password", args=[self.root.pk])
        responses = [
            self.client.get(update_url),
            self.client.post(update_url, {"first_name": "Hacked", "last_name": "", "email": "", "role": STAFF}),
            self.client.get(password_url),
            self.client.post(password_url, {"new_password1": "Hijack-Pass-123", "new_password2": "Hijack-Pass-123"}),
            self.client.post(reverse("accounts:user_set_active", args=[self.root.pk]), {"active": "false"}),
        ]

        self.assertEqual([r.status_code for r in responses], [403] * len(responses))
        self.root.refresh_from_db()
        self.assertTrue(self.root.check_password("Root-Pass-2026"))
        self.assertTrue(self.root.is_active)
        self.assertEqual(self.root.first_name, "")
        self.assertFalse(self.root.groups.exists())

    def test_user_list_offers_an_app_admin_no_actions_on_a_superuser(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("accounts:user_list"))
        self.assertContains(response, "root")
        self.assertNotContains(response, reverse("accounts:user_set_password", args=[self.root.pk]))
        self.assertNotContains(response, reverse("accounts:user_set_active", args=[self.root.pk]))

    def test_superuser_can_manage_another_superuser(self):
        self.client.force_login(make_user("root2", is_superuser=True, is_staff=True))
        response = self.client.post(
            reverse("accounts:user_set_password", args=[self.root.pk]),
            {"new_password1": "Rotated-Pass-2026", "new_password2": "Rotated-Pass-2026"},
        )
        self.assertRedirects(response, reverse("accounts:user_list"))
        self.root.refresh_from_db()
        self.assertTrue(self.root.check_password("Rotated-Pass-2026"))

    def test_superuser_role_cannot_be_changed_in_the_app(self):
        self.client.force_login(make_user("root2", is_superuser=True, is_staff=True))
        url = reverse("accounts:user_update", args=[self.root.pk])
        self.assertTrue(self.client.get(url).context["form"].fields["role"].disabled)

        response = self.client.post(url, {"first_name": "Rita", "last_name": "", "email": "", "role": STAFF})

        self.assertRedirects(response, reverse("accounts:user_list"))
        self.root.refresh_from_db()
        self.assertEqual(self.root.first_name, "Rita")
        self.assertFalse(self.root.groups.exists())  # not silently moved to the Staff group
        self.assertEqual(assigned_role(self.root), ADMIN)


class LastActiveAdminTests(TestCase):
    """Two Admins acting at the same moment cannot leave the app without an active Admin.

    Each request passes its role check before the other one's change is saved, so the
    services are called here in the order such a race would run them.
    """

    @classmethod
    def setUpTestData(cls):
        cls.ana = make_user("ana", role=ADMIN)
        cls.ben = make_user("ben", role=ADMIN)

    def test_admins_demoting_each_other_keep_one_admin(self):
        set_user_role(self.ben, MANAGER)  # Ana demotes Ben...
        with self.assertRaises(ValidationError):  # ...while Ben's request demotes Ana.
            set_user_role(User.objects.get(pk=self.ana.pk), MANAGER)
        self.assertEqual(get_role(User.objects.get(pk=self.ana.pk)), ADMIN)

    def test_admins_deactivating_each_other_keep_one_admin(self):
        set_user_active(self.ben, active=False, acting_user=self.ana)
        with self.assertRaises(ValidationError):
            set_user_active(self.ana, active=False, acting_user=self.ben)
        self.ana.refresh_from_db()
        self.assertTrue(self.ana.is_active)

    def test_an_active_superuser_counts_as_an_admin(self):
        make_user("root", is_superuser=True)
        set_user_role(self.ben, MANAGER)
        set_user_role(self.ana, MANAGER)
        self.assertEqual(get_role(User.objects.get(pk=self.ana.pk)), MANAGER)

    def test_update_view_reports_the_refusal_on_the_role_field(self):
        self.client.force_login(self.ana)
        refusal = ValidationError("At least one active Admin is required.")
        with mock.patch("accounts.forms.set_user_role", side_effect=refusal):
            response = self.client.post(
                reverse("accounts:user_update", args=[self.ben.pk]),
                {"first_name": "Benito", "last_name": "", "email": "", "role": MANAGER},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("At least one active Admin is required.", response.context["form"].errors["role"])
        self.ben.refresh_from_db()
        self.assertEqual(self.ben.first_name, "")  # the whole edit is rolled back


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
