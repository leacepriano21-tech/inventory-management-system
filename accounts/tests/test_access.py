"""The role access matrix: every role against every key page, enforced on the server."""
from django.test import TestCase
from django.urls import reverse

from accounts.roles import ADMIN, MANAGER, STAFF
from core.testing import make_product, make_user
from inventory.models import Category, Product, Supplier

# url name -> expected status for (Admin, Manager, Staff)
ACCESS_MATRIX = {
    "inventory:dashboard": (200, 200, 200),
    "inventory:product_list": (200, 200, 200),
    "inventory:product_detail": (200, 200, 200),
    "inventory:product_create": (200, 200, 403),
    "inventory:product_update": (200, 200, 403),
    "inventory:product_delete": (200, 200, 403),
    "inventory:category_list": (200, 200, 403),
    "inventory:category_create": (200, 200, 403),
    "inventory:category_update": (200, 200, 403),
    "inventory:category_delete": (200, 200, 403),
    "inventory:supplier_list": (200, 200, 403),
    "inventory:supplier_create": (200, 200, 403),
    "inventory:supplier_update": (200, 200, 403),
    "inventory:supplier_delete": (200, 200, 403),
    "inventory:movement_list": (200, 200, 200),
    "inventory:movement_create": (200, 200, 200),
    "inventory:report_valuation": (200, 200, 403),
    "inventory:report_low_stock": (200, 200, 403),
    "inventory:report_movements": (200, 200, 403),
    "accounts:user_list": (200, 403, 403),
    "accounts:user_create": (200, 403, 403),
    "accounts:user_update": (200, 403, 403),
    "accounts:user_set_password": (200, 403, 403),
    "accounts:password_change": (200, 200, 200),
}


class RoleAccessMatrixTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.users = {role: make_user(role.lower(), role=role) for role in (ADMIN, MANAGER, STAFF)}
        cls.product = make_product()
        cls.supplier = Supplier.objects.create(name="Test Supplier")
        cls.object_ids = {
            "product": cls.product.pk,
            "category": cls.product.category.pk,
            "supplier": cls.supplier.pk,
            "user": cls.users[STAFF].pk,
        }

    def url_for(self, url_name):
        kind = url_name.split(":")[1].split("_")[0]
        needs_pk = url_name.endswith(("_detail", "_update", "_delete", "_set_password"))
        return reverse(url_name, args=[self.object_ids[kind]] if needs_pk else None)

    def test_each_role_gets_the_expected_status(self):
        for url_name, expected_by_role in ACCESS_MATRIX.items():
            url = self.url_for(url_name)
            for role, expected in zip((ADMIN, MANAGER, STAFF), expected_by_role):
                with self.subTest(url=url_name, role=role):
                    self.client.force_login(self.users[role])
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, expected)
                    if expected == 403:
                        self.assertTemplateUsed(response, "403.html")

    def test_anonymous_users_are_sent_to_login(self):
        login_url = reverse("accounts:login")
        for url_name in ACCESS_MATRIX:
            url = self.url_for(url_name)
            with self.subTest(url=url_name):
                response = self.client.get(url)
                self.assertRedirects(response, f"{login_url}?next={url}", fetch_redirect_response=False)

    def test_user_without_a_role_is_forbidden(self):
        self.client.force_login(make_user("no-role"))
        response = self.client.get(reverse("inventory:dashboard"))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "no role yet", status_code=403)

    def test_staff_cannot_delete_by_posting_directly(self):
        self.client.force_login(self.users[STAFF])
        delete_urls = [
            reverse("inventory:product_delete", args=[self.product.pk]),
            reverse("inventory:category_delete", args=[self.product.category.pk]),
            reverse("inventory:supplier_delete", args=[self.supplier.pk]),
        ]
        for url in delete_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())
        self.assertTrue(Category.objects.filter(pk=self.product.category.pk).exists())
        self.assertTrue(Supplier.objects.filter(pk=self.supplier.pk).exists())

    def test_navigation_only_shows_permitted_sections(self):
        self.client.force_login(self.users[STAFF])
        response = self.client.get(reverse("inventory:dashboard"))
        self.assertNotContains(response, reverse("inventory:report_valuation"))
        self.assertNotContains(response, reverse("accounts:user_list"))

        self.client.force_login(self.users[ADMIN])
        response = self.client.get(reverse("inventory:dashboard"))
        self.assertContains(response, reverse("inventory:report_valuation"))
        self.assertContains(response, reverse("accounts:user_list"))

    def test_superuser_is_treated_as_admin(self):
        superuser = make_user("root", is_superuser=True, is_staff=True)
        self.client.force_login(superuser)
        self.assertEqual(self.client.get(reverse("accounts:user_list")).status_code, 200)
