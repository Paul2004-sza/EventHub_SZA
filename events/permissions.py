from rest_framework import permissions


class IsAdminOrReadOnly(permissions.BasePermission):
    """Anyone may read; only staff may write."""

    def has_permission(self, request, view):
        return bool(
            request.method in permissions.SAFE_METHODS
            or (request.user and request.user.is_staff)
        )


class IsOrganizerOrReadOnly(permissions.BasePermission):
    """Anyone may read; only the organizer (or staff) may modify an event."""

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return request.user.is_staff or obj.organizer_id == request.user.id


class IsOrganizerOrStaff(permissions.BasePermission):
    """Restrict an object (e.g. its attendee list) to its organizer or staff."""

    def has_object_permission(self, request, view, obj):
        return request.user.is_staff or obj.organizer_id == request.user.id
