from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from .models import User, UserConfirmation

PHONE = "998901234567"
NEW_PASSWORD = "NewPass12@"


class ForgotPasswordTests(TestCase):
    def setUp(self):
        cache.clear()  # throttle counters live in the cache
        self.client = APIClient()
        self.user = User.objects.create(phone_number=PHONE)
        self.user.set_password("OldPass12@")
        self.user.save()

    def confirm(self, code, phone=PHONE, password=NEW_PASSWORD):
        return self.client.post(
            "/auth/forgot-password/confirm/",
            {"phone_number": phone, "code": code, "password": password},
            format="json",
        )

    def test_forgot_password_returns_no_tokens(self):
        response = self.client.post("/auth/forgot-password/", {"phone_number": PHONE}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("data", response.json())
        self.assertNotIn("access", response.content.decode())
        self.assertEqual(self.user.confirmations.count(), 1)

    def test_unknown_number_gets_same_answer(self):
        known = self.client.post("/auth/forgot-password/", {"phone_number": PHONE}, format="json")
        unknown = self.client.post("/auth/forgot-password/", {"phone_number": "998900000000"}, format="json")
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(known.json(), unknown.json())
        self.assertFalse(User.objects.filter(phone_number="998900000000").exists())

    def test_wrong_code_does_not_change_password(self):
        UserConfirmation.objects.create(user=self.user, code="1234")
        response = self.confirm("9999")
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("OldPass12@"))

    def test_correct_code_resets_password_and_returns_tokens(self):
        UserConfirmation.objects.create(user=self.user, code="1234")
        response = self.confirm("1234")
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.json()["data"])
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))

    def test_code_cannot_be_used_twice(self):
        UserConfirmation.objects.create(user=self.user, code="1234")
        self.assertEqual(self.confirm("1234").status_code, 200)
        self.assertEqual(self.confirm("1234", password="Another12@").status_code, 400)

    def test_expired_code_is_rejected(self):
        UserConfirmation.objects.create(user=self.user, code="1234")
        UserConfirmation.objects.filter(user=self.user).update(expiration_time="2000-01-01T00:00:00Z")
        self.assertEqual(self.confirm("1234").status_code, 400)

    def test_weak_new_password_is_rejected(self):
        UserConfirmation.objects.create(user=self.user, code="1234")
        self.assertEqual(self.confirm("1234", password="weakpassword").status_code, 400)

    def test_confirm_is_rate_limited(self):
        statuses = [self.confirm("0000").status_code for _ in range(6)]
        self.assertEqual(statuses[-1], 429)
