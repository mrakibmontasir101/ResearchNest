from django.contrib import admin

from .models import Lab, LabMembership, Paper, ProfessorProfile, SavedProfessor, University


@admin.register(University)
class UniversityAdmin(admin.ModelAdmin):
    list_display = ('name', 'country', 'website', 'openalex_id')
    search_fields = ('name',)


@admin.register(ProfessorProfile)
class ProfessorAdmin(admin.ModelAdmin):
    list_display = ('name', 'university', 'recruiting_state', 'source', 'claimed_by')
    search_fields = ('name',)
    list_filter = ('recruiting_state', 'source')
    autocomplete_fields = ('university',)


@admin.register(Paper)
class PaperAdmin(admin.ModelAdmin):
    list_display = ('title', 'publication_date', 'citation_count')
    search_fields = ('title',)
    filter_horizontal = ('professors',)


class MembershipInline(admin.TabularInline):
    model = LabMembership
    extra = 0


@admin.register(Lab)
class LabAdmin(admin.ModelAdmin):
    list_display = ('name', 'university', 'recruiting_state')
    search_fields = ('name',)
    autocomplete_fields = ('university', 'professors')
    inlines = [MembershipInline]


admin.site.register(SavedProfessor)
