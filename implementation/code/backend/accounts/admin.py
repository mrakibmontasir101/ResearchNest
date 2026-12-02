from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AuditEvent, StudentProfile, User, UserRole


class RoleInline(admin.TabularInline):
    model = UserRole
    fk_name = 'user'
    extra = 0


@admin.register(User)
class ResearchNestUserAdmin(UserAdmin):
    list_display = ('email', 'full_name', 'email_verified', 'is_active', 'is_superuser', 'date_joined')
    search_fields = ('email', 'full_name')
    fieldsets = UserAdmin.fieldsets + (('ResearchNest', {'fields': ('full_name', 'email_verified', 'notification_settings')}),)
    inlines = [RoleInline]


admin.site.register(StudentProfile)


@admin.register(AuditEvent)
class AuditAdmin(admin.ModelAdmin):
    list_display = ('event', 'actor', 'created_at')
    readonly_fields = ('actor', 'event', 'metadata', 'created_at')
