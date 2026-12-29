from django.contrib import admin
from .models import Project, ProjectMedia

class ProjectMediaInline(admin.TabularInline):
    model = ProjectMedia
    extra = 0

@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "student", "zin_stamp", "tags", "created_at")
    search_fields = ("title", "tags", "student__user__username", "student__user__first_name", "student__user__last_name")
    inlines = [ProjectMediaInline]
