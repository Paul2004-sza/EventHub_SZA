"""Task 2: email based custom user + auth endpoints."""
from django.contrib.auth import authenticate, get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

User = get_user_model()


class UserModelTests(TestCase):
    def test_no_username_field_email_is_identifier(self):
        self.assertEqual(User.USERNAME_FIELD, "email")
        self.assertFalse(hasattr(User, "username"))

    def test_create_user_normalizes_email_and_hashes_password(self):
        user = User.objects.create_user("Jane@Example.COM", "S3cretPass!", full_name="Jane")
        self.assertEqual(user.email, "jane@example.com")
        self.assertNotEqual(user.password, "S3cretPass!")
        self.assertTrue(user.check_password("S3cretPass!"))
        self.assertFalse(user.is_staff)

    def test_create_user_requires_email(self):
        with self.assertRaises(ValueError):
            User.objects.create_user("", "x")

    def test_create_superuser(self):
        admin = User.objects.create_superuser("root@example.com", "S3cretPass!", full_name="Root")
        self.assertTrue(admin.is_staff and admin.is_superuser)
        with self.assertRaises(ValueError):
            User.objects.create_superuser("r2@example.com", "x", is_staff=False)

    def test_email_unique(self):
        User.objects.create_user("a@example.com", "x", full_name="A")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("a@example.com", "x", full_name="A2")

    def test_authenticate_with_email_case_insensitive(self):
        User.objects.create_user("a@example.com", "S3cretPass!", full_name="A")
        self.assertIsNotNone(authenticate(username="A@Example.com", password="S3cretPass!"))
        self.assertIsNone(authenticate(username="a@example.com", password="wrong"))


class AuthAPITests(APITestCase):
    register_url = reverse("v1:accounts:register")
    login_url = reverse("v1:accounts:login")
    me_url = reverse("v1:accounts:me")

    def body(self, **overrides):
        data = {
            "email": "new@example.com",
            "full_name": "New User",
            "password": "Str0ngPassw0rd!",
            "password_confirm": "Str0ngPassw0rd!",
        }
        data.update(overrides)
        return data

    def test_register_201_hides_password(self):
        res = self.client.post(self.register_url, self.body(), format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertNotIn("password", res.data)
        self.assertTrue(User.objects.filter(email="new@example.com").exists())

    def test_register_400_cases(self):
        User.objects.create_user("new@example.com", "x", full_name="Existing")
        cases = {
            "email": self.body(),  # duplicate
            "password_confirm": self.body(email="b@example.com", password_confirm="nope"),
            "password": self.body(email="c@example.com", password="123", password_confirm="123"),
        }
        for field, data in cases.items():
            with self.subTest(field=field):
                res = self.client.post(self.register_url, data, format="json")
                self.assertEqual(res.status_code, 400)
                self.assertIn(field, res.data["details"])

    def test_duplicate_email_is_case_insensitive(self):
        self.client.post(self.register_url, self.body(), format="json")
        res = self.client.post(self.register_url, self.body(email="NEW@example.com"), format="json")
        self.assertEqual(res.status_code, 400)

    def test_login_with_email_returns_jwt_pair(self):
        self.client.post(self.register_url, self.body(), format="json")
        res = self.client.post(self.login_url, {"email": "new@example.com", "password": "Str0ngPassw0rd!"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertIn("access", res.data)
        self.assertIn("refresh", res.data)

    def test_login_wrong_password_401(self):
        self.client.post(self.register_url, self.body(), format="json")
        res = self.client.post(self.login_url, {"email": "new@example.com", "password": "bad"}, format="json")
        self.assertEqual(res.status_code, 401)

    def test_me_requires_token_and_returns_profile(self):
        self.assertEqual(self.client.get(self.me_url).status_code, 401)
        self.client.post(self.register_url, self.body(), format="json")
        token = self.client.post(
            self.login_url, {"email": "new@example.com", "password": "Str0ngPassw0rd!"}, format="json"
        ).data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        res = self.client.get(self.me_url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["email"], "new@example.com")
        res = self.client.patch(self.me_url, {"full_name": "Renamed", "email": "hack@example.com"}, format="json")
        self.assertEqual(res.data["full_name"], "Renamed")
        self.assertEqual(res.data["email"], "new@example.com")  # email is read-only
