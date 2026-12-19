import django_filters as filters
from django.db.models import F

from .models import Event


class EventFilter(filters.FilterSet):
    """
    Query-string filters for ``GET /events/``.

    Example: ``?category=webdev&max_price=50&starts_after=2026-01-01&available=true``
    """

    category = filters.CharFilter(field_name="category__slug", lookup_expr="iexact")
    organizer = filters.NumberFilter(field_name="organizer_id")
    min_price = filters.NumberFilter(field_name="price", lookup_expr="gte")
    max_price = filters.NumberFilter(field_name="price", lookup_expr="lte")
    is_free = filters.BooleanFilter(method="filter_is_free")
    starts_after = filters.IsoDateTimeFilter(field_name="start_time", lookup_expr="gte")
    starts_before = filters.IsoDateTimeFilter(field_name="start_time", lookup_expr="lte")
    available = filters.BooleanFilter(method="filter_available", help_text="Only events with free seats")

    class Meta:
        model = Event
        fields = ["category", "organizer", "is_active"]

    def filter_is_free(self, queryset, name, value):
        return queryset.filter(price=0) if value else queryset.exclude(price=0)

    def filter_available(self, queryset, name, value):
        # ``attendee_count`` is annotated by the viewset queryset.
        if value:
            return queryset.filter(attendee_count__lt=F("max_capacity"))
        return queryset.filter(attendee_count__gte=F("max_capacity"))
