"""Populate the database with demo data: ``python manage.py seed_demo_data``."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from events.models import Category, Event, Registration

User = get_user_model()

ADMIN_EMAIL = "admin@eventhub.com"
ADMIN_PASSWORD = "Admin12345!"
ORGANIZER_EMAIL = "organizer@eventhub.com"
ORGANIZER_PASSWORD = "Organizer12345!"


class Command(BaseCommand):
    help = "Create demo users, categories, events and registrations (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        admin, _ = User.objects.get_or_create(
            email=ADMIN_EMAIL,
            defaults={"full_name": "EventHub Admin", "is_staff": True, "is_superuser": True},
        )
        admin.set_password(ADMIN_PASSWORD)
        admin.save()

        organizer, _ = User.objects.get_or_create(
            email=ORGANIZER_EMAIL, defaults={"full_name": "Olivia Organizer"}
        )
        organizer.set_password(ORGANIZER_PASSWORD)
        organizer.save()

        categories = {
            name: Category.objects.get_or_create(name=name, defaults={"description": f"{name} events"})[0]
            for name in ("Web Dev", "Data Science", "Cloud", "Mobile")
        }
        # Category.save() slugifies "Web Dev" -> "web-dev"; the lab needs the slug "webdev".
        webdev = categories["Web Dev"]
        if webdev.slug != "webdev":
            webdev.slug = "webdev"
            webdev.save(update_fields=["slug"])

        now = timezone.now()
        specs = [
            ("Django REST Workshop", "Web Dev", "0.00", 3, 30),
            ("React + API Summit", "Web Dev", "199.00", 3, 3),
            ("Intro to Pandas", "Data Science", "25.00", 3, 3),
            ("Cloud Native Day", "Cloud", "120.00", 3, 2),
            ("Flutter Mobile Bootcamp", "Mobile", "45.00", 3, 100),
            ("Legacy Mainframe Talk", "Cloud", "10.00", 3, 100),
        ]
        users = [
            User.objects.get_or_create(email=f"attendee{i}@eventhub.com", defaults={"full_name": f"Attendee {i}"})[0]
            for i in range(1, 5)
        ]
        for index, (title, cat, price, _, capacity) in enumerate(specs, start=1):
            event, created = Event.objects.get_or_create(
                title=title,
                defaults={
                    "organizer": organizer,
                    "category": categories[cat],
                    "description": f"{title} - demo event.",
                    "location": "Bangkok, Thailand",
                    "start_time": now + timedelta(days=7 * index),
                    "end_time": now + timedelta(days=7 * index, hours=4),
                    "price": Decimal(price),
                    "max_capacity": capacity,
                    "is_active": title != "Legacy Mainframe Talk",
                },
            )
            if created:
                for user in users[: min(capacity, 3)]:
                    Registration.objects.get_or_create(user=user, event=event)

        # Simulate an over-booked event (capacity lowered after sign-ups) for the F() query demo.
        Event.objects.filter(title="Cloud Native Day").update(max_capacity=2)

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write(f"  Admin:     {ADMIN_EMAIL} / {ADMIN_PASSWORD}")
        self.stdout.write(f"  Organizer: {ORGANIZER_EMAIL} / {ORGANIZER_PASSWORD}")
