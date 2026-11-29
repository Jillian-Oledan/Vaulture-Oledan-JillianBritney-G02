import json
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from .crypto import encrypt_entry
from .models import VaultEntry

User = get_user_model()
PW, NEW = "Use-A-Demo-Password-1", "Another-Demo-Password-2"

def customer(email, username):
    u = User.objects.create_user(username=username, email=email, password=PW, role=User.CUSTOMER)
    u.set_master_key_material(PW)
    return u

def entry_for(user, title="Bank"):
    blob = encrypt_entry(user.unlock(PW), json.dumps({"username": "u", "password": "p", "url": "", "notes": ""}))
    return VaultEntry.objects.create(user=user, title=title, entry_type="login", encrypted_data=blob)

class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice, cls.bob = customer("alice@t.com", "alice"), customer("bob@t.com", "bob")
        cls.admin = User.objects.create_user(username="boss", email="b@t.com", password=PW, role=User.ADMIN)
        cls.bobs = entry_for(cls.bob, "Bob Bank")

    def login(self, ident="alice@t.com", pw=PW, url=None):
        return self.client.post(url or reverse("login"), {"identifier": ident, "password": pw})

    def entry_data(self, **kw):
        d = {"title": "Gmail", "entry_type": "login", "username": "a", "password": "plain-secret-123", "url": "gmail.com", "notes": ""}
        d.update(kw)
        return d

class AuthTests(Base):
    def reg(self, **kw):
        d = {"first_name": "N", "last_name": "U", "username": "newbie", "email": "New@T.com",
             "master_password": PW, "master_password_confirm": PW}
        d.update(kw)
        return self.client.post(reverse("register"), d)

    def test_valid_registration(self):
        self.assertRedirects(self.reg(), reverse("login"))
        u = User.objects.get(username="newbie")
        self.assertEqual((u.email, u.role), ("new@t.com", User.CUSTOMER))
        self.assertTrue(u.verify_master_key(PW))

    def test_invalid_registration(self):
        for bad in ({"master_password_confirm": "nope"}, {"master_password": "short1", "master_password_confirm": "short1"}, {"email": "alice@t.com"}):
            with self.subTest(bad):
                self.assertEqual(self.reg(**bad).status_code, 200)
                self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_login_required(self):
        for name in ("dashboard", "admin_dashboard", "customer_dashboard", "entry_form", "profile", "profile_edit"):
            with self.subTest(name):
                r = self.client.get(reverse(name))
                self.assertEqual(r.status_code, 302)
                self.assertIn("login", r["Location"])

    def test_master_password_not_kept_in_session(self):
        self.login()
        self.assertIn("dek", self.client.session)
        self.assertNotIn("master_password", self.client.session)

    def test_open_redirect_blocked(self):
        r = self.login(url=reverse("login") + "?next=https://evil.example.com/")
        self.assertEqual(r.status_code, 302)
        self.assertNotIn("evil", r["Location"])

class EntryTests(Base):
    def setUp(self):
        self.login()

    def test_valid_entry_saved_encrypted(self):
        r = self.client.post(reverse("entry_form"), self.entry_data())
        self.assertRedirects(r, reverse("customer_dashboard"))
        e = VaultEntry.objects.get(user=self.alice, title="Gmail")
        self.assertNotIn(b"plain-secret-123", bytes(e.encrypted_data))

    def test_invalid_entry_rejected(self):
        for bad in ({"title": "  "}, {"password": ""}, {"url": "javascript:alert(1)"}, {"entry_type": "hack"}):
            with self.subTest(bad):
                self.assertEqual(self.client.post(reverse("entry_form"), self.entry_data(**bad)).status_code, 200)
        self.assertEqual(VaultEntry.objects.filter(user=self.alice).count(), 0)

    def test_edit_own_entry(self):
        mine = entry_for(self.alice, "Old")
        self.client.post(reverse("entry_form") + f"?edit={mine.pk}", self.entry_data(title="New title"))
        mine.refresh_from_db()
        self.assertEqual(mine.title, "New title")
        self.assertEqual(VaultEntry.objects.filter(user=self.alice).count(), 1)

    def test_cannot_view_or_edit_other_users_entry(self):
        self.assertEqual(self.client.get(reverse("entry_detail", args=[self.bobs.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("entry_form") + f"?edit={self.bobs.pk}").status_code, 404)

    def test_cannot_delete_other_users_entry(self):
        r = self.client.post(reverse("entry_delete"), {"id": self.bobs.pk})
        self.assertEqual(r.status_code, 404)
        self.assertTrue(VaultEntry.objects.filter(pk=self.bobs.pk).exists())

    def test_delete_get_not_allowed_and_bad_ids(self):
        self.assertEqual(self.client.get(reverse("entry_delete")).status_code, 405)
        self.assertEqual(self.client.post(reverse("entry_delete"), {"id": "abc"}).status_code, 404)
        self.assertEqual(self.client.get(reverse("entry_form") + "?edit=abc").status_code, 404)

class RoleAndProfileTests(Base):
    def test_customer_blocked_from_admin_dashboard(self):
        self.login()
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 403)

    def test_admin_blocked_from_vault(self):
        self.login("boss")
        self.assertEqual(self.client.get(reverse("customer_dashboard")).status_code, 403)

    def test_change_master_key_keeps_session_and_entries(self):
        entry_for(self.alice)
        self.login()
        self.client.post(reverse("change_master_key"), {"old_password": PW, "new_password": NEW, "new_password2": NEW})
        r = self.client.get(reverse("customer_dashboard"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.context["entries"]), 1)
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.verify_master_key(NEW))

    def test_wrong_old_password_changes_nothing(self):
        self.login()
        self.client.post(reverse("change_master_key"), {"old_password": "wrong", "new_password": NEW, "new_password2": NEW})
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.verify_master_key(PW))

    def test_profile_form_cannot_change_email(self):
        self.login()
        self.client.post(reverse("profile_edit"), {"first_name": "A", "last_name": "B", "email": "hacker@t.com"})
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.email, "alice@t.com")

    def test_custom_404_page(self):
        r = self.client.get("/no-such-page/")
        self.assertEqual(r.status_code, 404)
        self.assertTemplateUsed(r, "404.html")   