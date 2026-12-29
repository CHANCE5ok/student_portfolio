from django.contrib import admin
from .models import Achievement


@admin.register(Achievement)
class AchievementAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "student",
        "achievement_type",
        "date_received"
    )

    list_filter = (
        "achievement_type",
        "date_received"
    )

    search_fields = (
        "title",
        "student__user__username",
        "student__user__first_name",
        "student__user__last_name"
    )