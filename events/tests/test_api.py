"""Task 4: REST API behaviour and HTTP status codes."""
from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from events.models import Category, Event, Registration

from .helpers import make_category, make_event, make_user, register


class BaseAPITest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("admin@example.com", is_staff=True, is_superuser=True)
        cls.org = make_user("org@example.com")
        cls.other = make_user("other@example.com")
        cls.webdev = make_category("Web Dev", slug="webdev")
        cls.cloud = make_category("Cloud")
        cls.event = make_event(cls.org, cls.webdev, title="Django Day", price=Decimal("20.00"))

    def payload(self, **overrides):
        start = timezone.now() + timedelta(days=10)
        data = {
            "title": "New Event",
            "description": "Hello",
            "category_id": self.cloud.id,
            "location": "Online",
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(hours=2)).isoformat(),
            "price": "75.50",
            "max_capacity": 25,
        }
        data.update(overrides)
        return data


class EventReadTests(BaseAPITest):
    list_url = reverse("v1:event-list")

    def test_list_is_public_and_paginated(self):
        res = self.client.get(self.list_url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["count"], 1)
        item = res.data["results"][0]
        self.assertEqual(item["category"]["slug"], "webdev")
        self.assertEqual(item["organizer"]["full_name"], "Org")
        self.assertNotIn("email", item["organizer"])  # no PII leak
        self.assertEqual(item["attendee_count"], 0)

    def test_list_query_count_is_constant(self):
        """The N+1 fix at API level: 2 queries (count + page) however many events."""
        for i in range(15):
            make_event(self.org, self.cloud, title=f"E{i}")
        with self.assertNumQueries(2):
            res = self.client.get(self.list_url, {"page_size": 20})
        self.assertEqual(res.data["count"], 16)

    def test_inactive_hidden_from_public_but_visible_to_owner(self):
        hidden = make_event(self.org, self.cloud, title="Hidden", is_active=False)
        self.assertEqual(self.client.get(self.list_url).data["count"], 1)
        self.assertEqual(self.client.get(reverse("v1:event-detail", args=[hidden.id])).status_code, 404)
        self.client.force_authenticate(self.org)
        self.assertEqual(self.client.get(self.list_url).data["count"], 2)
        self.assertEqual(self.client.get(reverse("v1:event-detail", args=[hidden.id])).status_code, 200)

    def test_retrieve_200_and_404(self):
        self.assertEqual(self.client.get(reverse("v1:event-detail", args=[self.event.id])).status_code, 200)
        res = self.client.get(reverse("v1:event-detail", args=[99999]))
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.data["status_code"], 404)
        self.assertIn("error", res.data)

    def test_filters_search_ordering(self):
        make_event(self.org, self.cloud, title="Kubernetes Lab", price=Decimal("0.00"))
        get = lambda **q: self.client.get(self.list_url, q).data["results"]  # noqa: E731
        self.assertEqual([e["title"] for e in get(category="webdev")], ["Django Day"])
        self.assertEqual([e["title"] for e in get(is_free="true")], ["Kubernetes Lab"])
        self.assertEqual([e["title"] for e in get(max_price="10")], ["Kubernetes Lab"])
        self.assertEqual([e["title"] for e in get(search="kubernetes")], ["Kubernetes Lab"])
        self.assertEqual([e["title"] for e in get(ordering="-price")][0], "Django Day")

    def test_available_filter(self):
        full = make_event(self.org, self.cloud, title="Full", max_capacity=1)
        register(self.other, full)
        titles = [e["title"] for e in self.client.get(self.list_url, {"available": "true"}).data["results"]]
        self.assertNotIn("Full", titles)
        titles = [e["title"] for e in self.client.get(self.list_url, {"available": "false"}).data["results"]]
        self.assertEqual(titles, ["Full"])

    def test_budget_or_webdev_endpoint(self):
        make_event(self.org, self.cloud, title="Cheap", price=Decimal("10"))
        make_event(self.org, self.cloud, title="Expensive", price=Decimal("500"))
        res = self.client.get(reverse("v1:event-budget-or-webdev"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual({e["title"] for e in res.data["results"]}, {"Django Day", "Cheap"})


class EventWriteTests(BaseAPITest):
    list_url = reverse("v1:event-list")

    def test_create_requires_auth(self):
        self.assertEqual(self.client.post(self.list_url, self.payload(), format="json").status_code, 401)

    def test_create_201_sets_organizer_from_token(self):
        self.client.force_authenticate(self.other)
        res = self.client.post(self.list_url, self.payload(organizer=self.org.id), format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["organizer"]["id"], self.other.id)  # client cannot spoof organizer
        self.assertEqual(res.data["attendee_count"], 0)
        self.assertEqual(Event.objects.get(pk=res.data["id"]).organizer, self.other)

    def test_create_400_validation_errors(self):
        self.client.force_authenticate(self.org)
        start = timezone.now() + timedelta(days=1)
        cases = {
            "end_time": self.payload(start_time=start.isoformat(), end_time=(start - timedelta(hours=1)).isoformat()),
            "price": self.payload(price="-5"),
            "max_capacity": self.payload(max_capacity=0),
            "category_id": self.payload(category_id=9999),
            "title": self.payload(title=""),
        }
        for field, data in cases.items():
            with self.subTest(field=field):
                res = self.client.post(self.list_url, data, format="json")
                self.assertEqual(res.status_code, 400)
                self.assertIn(field, res.data["details"])

    def test_put_and_patch_by_owner(self):
        self.client.force_authenticate(self.org)
        url = reverse("v1:event-detail", args=[self.event.id])
        res = self.client.put(url, self.payload(title="Replaced"), format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["title"], "Replaced")
        res = self.client.patch(url, {"price": "9.99"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["price"], "9.99")

    def test_patch_400_when_capacity_below_attendees(self):
        register(self.other, self.event)
        register(make_user("z@example.com"), self.event)
        self.client.force_authenticate(self.org)
        res = self.client.patch(reverse("v1:event-detail", args=[self.event.id]), {"max_capacity": 1}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("max_capacity", res.data["details"])

    def test_non_owner_cannot_modify_or_delete(self):
        self.client.force_authenticate(self.other)
        url = reverse("v1:event-detail", args=[self.event.id])
        self.assertEqual(self.client.patch(url, {"title": "x"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)

    def test_delete_204_then_404(self):
        self.client.force_authenticate(self.org)
        url = reverse("v1:event-detail", args=[self.event.id])
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_staff_can_edit_any_event(self):
        self.client.force_authenticate(self.admin)
        res = self.client.patch(reverse("v1:event-detail", args=[self.event.id]), {"title": "By admin"}, format="json")
        self.assertEqual(res.status_code, 200)


class RegistrationTests(BaseAPITest):
    def url(self, name, event=None):
        return reverse(f"v1:event-{name}", args=[(event or self.event).id])

    def test_register_requires_auth(self):
        self.assertEqual(self.client.post(self.url("register")).status_code, 401)

    def test_register_201_duplicate_400_unregister_204(self):
        self.client.force_authenticate(self.other)
        res = self.client.post(self.url("register"))
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["event"]["title"], "Django Day")
        self.assertEqual(self.client.post(self.url("register")).status_code, 400)
        self.assertEqual(self.client.get(reverse("v1:event-my-registrations")).data["count"], 1)
        self.assertEqual(self.client.delete(self.url("unregister")).status_code, 204)
        self.assertEqual(self.client.delete(self.url("unregister")).status_code, 404)

    def test_full_event_rejected_with_400(self):
        tiny = make_event(self.org, self.cloud, title="Tiny", max_capacity=1)
        register(self.org, tiny)
        self.client.force_authenticate(self.other)
        res = self.client.post(self.url("register", tiny))
        self.assertEqual(res.status_code, 400)
        self.assertEqual(Registration.objects.filter(event=tiny).count(), 1)

    def test_register_unknown_event_404(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(reverse("v1:event-register", args=[9999])).status_code, 404)

    def test_attendees_only_for_organizer_or_staff(self):
        register(self.other, self.event)
        url = self.url("attendees")
        self.assertEqual(self.client.get(url).status_code, 401)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_authenticate(self.org)
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["results"][0]["email"], "other@example.com")

    def test_attendees_list_query_count_constant(self):
        for i in range(8):
            register(make_user(f"p{i}@example.com"), self.event)
        self.client.force_authenticate(self.org)
        # 1 auth bypassed (force_authenticate) -> event lookup + count + page (select_related user)
        with self.assertNumQueries(3):
            self.assertEqual(self.client.get(self.url("attendees")).status_code, 200)

    def test_over_capacity_endpoint_is_staff_only(self):
        full = make_event(self.org, self.cloud, title="Over", max_capacity=1)
        register(self.other, full)
        register(self.org, full)
        url = reverse("v1:event-over-capacity")
        self.assertEqual(self.client.get(url).status_code, 401)
        self.client.force_authenticate(self.org)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_authenticate(self.admin)
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual([e["title"] for e in res.data["results"]], ["Over"])


class CategoryTests(BaseAPITest):
    def test_public_read_staff_write(self):
        self.assertEqual(self.client.get(reverse("v1:category-list")).status_code, 200)
        self.assertEqual(self.client.post(reverse("v1:category-list"), {"name": "AI"}).status_code, 401)
        self.client.force_authenticate(self.org)
        self.assertEqual(self.client.post(reverse("v1:category-list"), {"name": "AI"}).status_code, 403)
        self.client.force_authenticate(self.admin)
        res = self.client.post(reverse("v1:category-list"), {"name": "AI & ML"})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["slug"], "ai-ml")
        self.assertEqual(self.client.post(reverse("v1:category-list"), {"name": "AI & ML"}).status_code, 400)

    def test_delete_category_in_use_returns_409(self):
        self.client.force_authenticate(self.admin)
        res = self.client.delete(reverse("v1:category-detail", args=["webdev"]))
        self.assertEqual(res.status_code, 409)
        self.assertEqual(Category.objects.filter(slug="webdev").count(), 1)

    def test_delete_unused_category_204(self):
        self.client.force_authenticate(self.admin)
        unused = make_category("Unused")
        self.assertEqual(self.client.delete(reverse("v1:category-detail", args=[unused.slug])).status_code, 204)


class MiscTests(APITestCase):
    def test_health(self):
        res = self.client.get(reverse("v1:health"))
        self.assertEqual((res.status_code, res.data), (200, {"status": "ok"}))

    def test_schema_and_docs_render(self):
        self.assertEqual(self.client.get(reverse("schema")).status_code, 200)
        self.assertEqual(self.client.get(reverse("swagger-ui")).status_code, 200)
