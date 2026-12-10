from django.contrib import admin

from .models import EventDay


@admin.register(EventDay)
class EventDayAdmin(admin.ModelAdmin):
    list_display = ("event", "day", "views", "buy_clicks")
    list_filter = ("event__city",)
    search_fields = ("event__title",)
    date_hierarchy = "day"
    readonly_fields = ("event", "day", "views", "buy_clicks")
    list_select_related = ("event__city",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
