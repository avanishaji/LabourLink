"""Reference data is the only thing edited in Django's built-in admin."""

from django.contrib import admin

from .models import District, Skill, State


class NoDeleteAdmin(admin.ModelAdmin):
    """Switch an item off with 'is active' instead of deleting it."""

    list_display = ("name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(State, NoDeleteAdmin)
admin.site.register(Skill, NoDeleteAdmin)


@admin.register(District)
class DistrictAdmin(NoDeleteAdmin):
    list_display = ("name", "state", "is_active")
    list_filter = ("state", "is_active")
