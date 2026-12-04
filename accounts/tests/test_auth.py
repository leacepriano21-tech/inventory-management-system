from django.test import TestCase
from django.urls import reverse

from accounts.roles import STAFF
from core.testing import make_user

PASSWORD = "Sturdy-Test-Pass-42"


class LoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user("clerk", role=STAFF, password=PASSWORD)

    def login(self, username="clerk", password=PASSWORD, **extra):
        return self.client.post(reverse("accounts:login"), {"username": username, "password": password, **extra})

    def test_login_page_renders(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "registration/login.html")

    def test_valid_login_goes_to_dashboard(self):
        self.assertRedirects(self.login(), reverse("inventory:dashboard"))

    def test_login_honours_next(self):
        products_url = reverse("inventory:product_list")
        self.assertRedirects(self.login(next=products_url), products_url)

    def test_login_ignores_next_pointing_to_another_site(self):
        response = self.login(next="https://example.com/steal")
        self.assertRedirects(response, reverse("inventory:dashboard"))

    def test_wrong_password_is_rejected(self):
        response = self.login(password="wrong")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)

    def test_inactive_user_cannot_log_in(self):
        self.user.is_active = False
        self.user.save()

        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)

    def test_signed_in_user_visiting_login_is_redirected(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse("accounts:login")), reverse("inventory:dashboard"))

    def test_logout_requires_post_and_ends_session(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertEqual(self.client.get(reverse("inventory:dashboard")).status_code, 200)  # still signed in

        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("accounts:login"))
        dashboard = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(dashboard.status_code, 302)


class PasswordChangeTests(TestCase):
    def test_user_can_change_own_password(self):
        user = make_user("clerk", role=STAFF, password=PASSWORD)
        self.client.force_login(user)

        response = self.client.post(
            reverse("accounts:password_change"),
            {"old_password": PASSWORD, "new_password1": "Another-Strong-Pass-7", "new_password2": "Another-Strong-Pass-7"},
        )

        self.assertRedirects(response, reverse("inventory:dashboard"))
        user.refresh_from_db()
        self.assertTrue(user.check_password("Another-Strong-Pass-7"))
        # The session stays valid after the change.
        self.assertEqual(self.client.get(reverse("inventory:dashboard")).status_code, 200)

    def test_wrong_old_password_is_rejected(self):
        user = make_user("clerk", role=STAFF, password=PASSWORD)
        self.client.force_login(user)
        response = self.client.post(
            reverse("accounts:password_change"),
            {"old_password": "nope", "new_password1": "Another-Strong-Pass-7", "new_password2": "Another-Strong-Pass-7"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("old_password", response.context["form"].errors)
