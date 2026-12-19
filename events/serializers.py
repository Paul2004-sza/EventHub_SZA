from decimal import Decimal

from rest_framework import serializers

from accounts.serializers import UserSummarySerializer

from .models import Category, Event, Registration


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "slug", "description")
        read_only_fields = ("id",)
        extra_kwargs = {"slug": {"required": False}}  # generated from name when omitted


class EventSerializer(serializers.ModelSerializer):
    """
    Read: nested ``category`` / ``organizer`` objects (no extra queries when the
    view uses ``Event.objects.catalog()``).
    Write: send ``category_id``; the organizer is always the logged-in user.
    """

    category = CategorySerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(
        source="category",
        queryset=Category.objects.all(),
        write_only=True,
    )
    organizer = UserSummarySerializer(read_only=True)
    price = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=Decimal("0.00"), default=Decimal("0.00")
    )
    attendee_count = serializers.SerializerMethodField()
    seats_left = serializers.SerializerMethodField()
    is_full = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = (
            "id",
            "title",
            "description",
            "category",
            "category_id",
            "organizer",
            "location",
            "start_time",
            "end_time",
            "price",
            "max_capacity",
            "is_active",
            "attendee_count",
            "seats_left",
            "is_full",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "organizer", "created_at", "updated_at")

    # -- computed fields ----------------------------------------------------
    def _count(self, obj) -> int:
        # Annotated by the queryset; fall back for freshly created instances.
        count = getattr(obj, "attendee_count", None)
        return obj.registrations.count() if count is None else count

    def get_attendee_count(self, obj) -> int:
        return self._count(obj)

    def get_seats_left(self, obj) -> int:
        return max(obj.max_capacity - self._count(obj), 0)

    def get_is_full(self, obj) -> bool:
        return self._count(obj) >= obj.max_capacity

    # -- validation ---------------------------------------------------------
    def validate(self, attrs):
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start and end and end <= start:
            raise serializers.ValidationError({"end_time": "end_time must be after start_time."})

        capacity = attrs.get("max_capacity")
        if capacity is not None and self.instance is not None:
            current = self._count(self.instance)
            if capacity < current:
                raise serializers.ValidationError(
                    {"max_capacity": f"Cannot be lower than the {current} attendee(s) already registered."}
                )
        return attrs


class AttendeeSerializer(serializers.ModelSerializer):
    user = UserSummarySerializer(read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = Registration
        fields = ("id", "user", "email", "registered_at")
        read_only_fields = fields


class EventSummarySerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Event
        fields = ("id", "title", "category", "start_time", "end_time", "price", "location")
        read_only_fields = fields


class RegistrationSerializer(serializers.ModelSerializer):
    event = EventSummarySerializer(read_only=True)

    class Meta:
        model = Registration
        fields = ("id", "event", "registered_at")
        read_only_fields = fields
