from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone

from events.models import Category, Event, Registration

User = get_user_model()


def make_user(email="user@example.com", password="StrongPass123!", **kwargs):
    kwargs.setdefault("full_name", email.split("@")[0].title())
    return User.objects.create_user(email=email, password=password, **kwargs)


def make_category(name="Web Dev", slug=None):
    return Category.objects.create(name=name, slug=slug or "")


def make_event(organizer, category, **overrides):
    start = timezone.now() + timedelta(days=5)
    data = {
        "title": "Sample Event",
        "description": "desc",
        "organizer": organizer,
        "category": category,
        "location": "Bangkok",
        "start_time": start,
        "end_time": start + timedelta(hours=3),
        "price": Decimal("100.00"),
        "max_capacity": 10,
    }
    data.update(overrides)
    return Event.objects.create(**data)


def register(user, event):
    return Registration.objects.create(user=user, event=event)
