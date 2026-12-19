from django.db import connection, transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, authentication_classes, permission_classes
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response

from .filters import EventFilter
from .models import Category, Event, Registration
from .permissions import IsAdminOrReadOnly, IsOrganizerOrReadOnly, IsOrganizerOrStaff
from .serializers import (
    AttendeeSerializer,
    CategorySerializer,
    EventSerializer,
    RegistrationSerializer,
)


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with the current state of the resource."
    default_code = "conflict"


@extend_schema(responses={200: OpenApiResponse(description="Service and database are up")})
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health_check(request):
    """Liveness probe used by load balancers / uptime monitors."""
    connection.ensure_connection()
    return Response({"status": "ok"})


class CategoryViewSet(viewsets.ModelViewSet):
    """
    Event categories. Anyone can read; only staff can create/update/delete.
    Categories are addressed by slug, e.g. ``/categories/webdev/``.
    """

    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsAdminOrReadOnly]
    lookup_field = "slug"
    search_fields = ["name", "description"]
    ordering_fields = ["name"]

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise Conflict("Cannot delete a category that still has events.")


@extend_schema_view(
    list=extend_schema(description="List active events (paginated, filterable, searchable)."),
    retrieve=extend_schema(description="Retrieve one event with category and organizer details."),
    create=extend_schema(description="Create an event. The organizer is the authenticated user."),
)
class EventViewSet(viewsets.ModelViewSet):
    """
    Full CRUD for events.

    * Anonymous users: read-only access to *active* events.
    * Authenticated users: create events; edit/delete only their own.
    * Staff: manage everything, including inactive events.
    """

    serializer_class = EventSerializer
    permission_classes = [IsAuthenticatedOrReadOnly, IsOrganizerOrReadOnly]
    filterset_class = EventFilter
    search_fields = ["title", "description", "location", "category__name"]
    ordering_fields = ["start_time", "price", "created_at", "title", "attendee_count"]
    ordering = ["start_time", "id"]

    def get_queryset(self):
        """
        Task 3: one SQL statement for category + organizer + attendee count
        (no N+1), restricted to what the current user may see.
        """
        # Explicit order_by: Meta.ordering is ignored on aggregate (GROUP BY) queries.
        queryset = Event.objects.with_related().with_attendee_count().order_by("start_time", "id")
        user = self.request.user
        if user.is_authenticated and user.is_staff:
            return queryset
        if user.is_authenticated:
            return queryset.filter(Q(is_active=True) | Q(organizer=user))
        return queryset.active()

    def perform_create(self, serializer):
        serializer.save(organizer=self.request.user)

    # ----- Task 3 query endpoints -------------------------------------------
    @extend_schema(description="Events with price < $50.00 OR category slug 'webdev' (Q objects).")
    @action(detail=False, methods=["get"], url_path="budget-or-webdev")
    def budget_or_webdev(self, request):
        queryset = self.filter_queryset(self.get_queryset().budget_or_webdev())
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @extend_schema(description="Staff only. Events where attendees exceed max_capacity (F expression).")
    @action(detail=False, methods=["get"], url_path="over-capacity", permission_classes=[IsAdminUser])
    def over_capacity(self, request):
        queryset = self.get_queryset().over_capacity()
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    # ----- Registration endpoints ------------------------------------------
    @extend_schema(request=None, responses={201: RegistrationSerializer})
    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def register(self, request, pk=None):
        """Register the current user for this event."""
        event = self.get_object()
        with transaction.atomic():
            # Lock the row so two concurrent requests cannot oversell the last seat.
            locked = Event.objects.select_for_update().get(pk=event.pk)
            if not locked.is_active:
                raise ValidationError({"detail": "This event is not open for registration."})
            if Registration.objects.filter(event=locked, user=request.user).exists():
                raise ValidationError({"detail": "You are already registered for this event."})
            if Registration.objects.filter(event=locked).count() >= locked.max_capacity:
                raise ValidationError({"detail": "This event is fully booked."})
            registration = Registration.objects.create(event=locked, user=request.user)
        return Response(RegistrationSerializer(registration).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["delete"], permission_classes=[IsAuthenticated])
    def unregister(self, request, pk=None):
        """Cancel the current user's registration."""
        event = self.get_object()
        deleted, _ = Registration.objects.filter(event=event, user=request.user).delete()
        if not deleted:
            raise NotFound("You are not registered for this event.")
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses=AttendeeSerializer(many=True))
    @action(detail=True, methods=["get"], permission_classes=[IsAuthenticated, IsOrganizerOrStaff])
    def attendees(self, request, pk=None):
        """Attendee list (organizer / staff only). ``select_related`` avoids N+1."""
        event = self.get_object()
        registrations = Registration.objects.filter(event=event).select_related("user")
        page = self.paginate_queryset(registrations)
        return self.get_paginated_response(AttendeeSerializer(page, many=True).data)

    @extend_schema(responses=RegistrationSerializer(many=True))
    @action(detail=False, methods=["get"], url_path="my-registrations", permission_classes=[IsAuthenticated])
    def my_registrations(self, request):
        """Events the current user has registered for."""
        registrations = Registration.objects.filter(user=request.user).select_related("event__category")
        page = self.paginate_queryset(registrations)
        return self.get_paginated_response(RegistrationSerializer(page, many=True).data)
