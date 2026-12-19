from django.contrib import admin

from .models import Category, Event, Registration


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


class RegistrationInline(admin.TabularInline):
    model = Registration
    extra = 0
    autocomplete_fields = ("user",)


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "organizer", "start_time", "price", "max_capacity", "is_active")
    list_filter = ("is_active", "category")
    search_fields = ("title", "description", "organizer__email")
    list_select_related = ("category", "organizer")  # avoid N+1 in the admin changelist
    date_hierarchy = "start_time"
    inlines = [RegistrationInline]


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ("user", "event", "registered_at")
    list_select_related = ("user", "event")
