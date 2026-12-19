"""
Custom QuerySet / manager for :class:`events.models.Event`.

Keeping the business queries here (instead of scattering them across views)
makes them reusable, unit-testable and gives one place to tune performance.
"""
from decimal import Decimal

from django.db import models
from django.db.models import Count, F, Q

WEBDEV_SLUG = "webdev"
BUDGET_PRICE_LIMIT = Decimal("50.00")


class EventQuerySet(models.QuerySet):
    # ---- Task 3.1: resolve the N+1 problem --------------------------------
    def active(self):
        return self.filter(is_active=True)

    def with_related(self):
        """
        Join category and organizer in the *same* SQL statement.

        ``category`` and ``organizer`` are forward ForeignKeys, so
        ``select_related`` (a JOIN) replaces one extra query per row with none.
        """
        return self.select_related("category", "organizer")

    def with_attendee_count(self):
        """
        Annotate ``attendee_count`` with a single aggregate query.

        ``distinct=True`` keeps the count correct when this is combined with
        other joins, and avoids ``event.registrations.count()`` per row.
        """
        if "attendee_count" in self.query.annotations:  # idempotent
            return self
        return self.annotate(attendee_count=Count("registrations", distinct=True))

    def catalog(self):
        """Active events + category + organizer + attendee count: 1 query."""
        return self.active().with_related().with_attendee_count()

    # ---- Task 3.2: Q objects ---------------------------------------------
    def budget_or_webdev(self):
        """price < $50.00 **OR** category slug is ``webdev``."""
        return self.filter(
            Q(price__lt=BUDGET_PRICE_LIMIT) | Q(category__slug=WEBDEV_SLUG)
        )

    # ---- Task 3.3: F expressions -----------------------------------------
    def over_capacity(self):
        """Events whose registered attendees exceed ``max_capacity``."""
        return self.with_attendee_count().filter(attendee_count__gt=F("max_capacity"))

    def with_available_seats(self):
        """Annotate remaining seats computed in the database (F expression)."""
        return self.with_attendee_count().annotate(
            seats_left=F("max_capacity") - F("attendee_count")
        )
