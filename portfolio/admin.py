from django.contrib import admin
from .models import GuestbookEntry, PortfolioDesignVersion, PortfolioPost, PortfolioPostMedia, PortfolioReview, Specialty, StudentProfile, Skill

@admin.register(Specialty)
class SpecialtyAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)

@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ("id", "name")
    search_fields = ("name",)

@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "specialty", "course", "group_name", "is_public", "is_demo")
    list_filter = ("specialty", "course", "is_public", "is_demo")
    search_fields = ("user__username", "user__first_name", "user__last_name")

@admin.register(GuestbookEntry)
class GuestbookEntryAdmin(admin.ModelAdmin):
    list_display = ("author_name", "profile", "is_approved", "created_at")
    list_filter = ("is_approved", "created_at")
    search_fields = ("author_name", "message", "profile__user__username")

class PortfolioPostMediaInline(admin.TabularInline):
    model = PortfolioPostMedia
    extra = 0

@admin.register(PortfolioPost)
class PortfolioPostAdmin(admin.ModelAdmin):
    list_display = ("title", "profile", "category", "tags", "is_published", "created_at")
    list_filter = ("category", "is_published", "created_at")
    search_fields = ("title", "body", "tags", "profile__user__username", "profile__user__first_name", "profile__user__last_name")
    inlines = [PortfolioPostMediaInline]

@admin.register(PortfolioDesignVersion)
class PortfolioDesignVersionAdmin(admin.ModelAdmin):
    list_display = ("profile", "label", "created_at")
    search_fields = ("profile__user__username", "label")
    readonly_fields = ("snapshot", "created_at")

@admin.register(PortfolioReview)
class PortfolioReviewAdmin(admin.ModelAdmin):
    list_display = ("profile", "reviewer_name", "is_read", "created_at")
    list_filter = ("is_read", "created_at")
    search_fields = ("reviewer_name", "comment", "profile__user__username")
